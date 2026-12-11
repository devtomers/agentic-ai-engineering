"""Session handler – owns the ADK session service.

Every conversation is its own ADK session, addressed by ``(app_name, session_id)``.
Sessions are never replaced: switching the agent or starting a new conversation
keeps the old sessions, so the UI can show them as tabs and go back to them.

Backends (``SESSION_BACKEND``):
  - ``VERTEX``    VertexAiSessionService – Agent Runtime, persistent (default on Cloud Run)
  - ``SQLITE``    SqliteSessionService – a local file, persistent (default locally)
  - ``IN_MEMORY`` InMemorySessionService – lost on restart

Agent Runtime keeps the sessions of *all* apps in one reasoning engine, and its
``list_sessions`` ignores ``app_name`` – every conversation would be listed once
per agent. So each session is tagged with its app (state key ``session_app``) and
the shared list is filtered by that tag.
"""

import asyncio
from pathlib import Path

import structlog
from google.adk.sessions import (
    BaseSessionService,
    InMemorySessionService,
    Session,
    VertexAiSessionService,
)
from google.adk.sessions.sqlite_session_service import SqliteSessionService

from app import config
from app.context.agent_engine import get_agent_engine_id

logger = structlog.get_logger(__name__)

# State key holding the app a session belongs to (set when the session is created).
APP_KEY = "session_app"


def _create_session_service() -> BaseSessionService:
    backend = config.SESSION_BACKEND
    if backend == "SQLITE":
        try:
            path = Path(config.SESSION_DB_PATH)
            path.parent.mkdir(parents=True, exist_ok=True)
            logger.info("Using SqliteSessionService", path=str(path.resolve()))
            return SqliteSessionService(str(path))
        except Exception:
            logger.warning("SqliteSessionService unavailable – falling back to InMemory", exc_info=True)
            return InMemorySessionService()

    if backend == "VERTEX":
        try:
            agent_engine_id = get_agent_engine_id()
            svc = VertexAiSessionService(
                project=config.GOOGLE_CLOUD_PROJECT,
                location=config.MEMORY_BANK_LOCATION,
                agent_engine_id=agent_engine_id,
            )
            logger.info("Using VertexAiSessionService", agent_engine_id=agent_engine_id)
            return svc
        except Exception:
            logger.warning("VertexAiSessionService unavailable – falling back to InMemory", exc_info=True)
            return InMemorySessionService()

    logger.info("Using InMemorySessionService (sessions are lost on restart)")
    return InMemorySessionService()


class SessionHandler:
    """Creates, finds, lists and deletes the browser user's sessions.

    A single instance is created at application startup and shared across all
    connections, so sessions survive WebSocket reconnects (and, with a persistent
    backend, restarts).
    """

    def __init__(self) -> None:
        self._service = _create_session_service()
        self._legacy: dict[str, str | None] = {}  # session id -> app, for untagged sessions

    @property
    def service(self) -> BaseSessionService:
        """The underlying ADK session service (required by ``Runner``)."""
        return self._service

    @property
    def _shared(self) -> bool:
        """True if all apps share one session store whose list ignores ``app_name``."""
        return isinstance(self._service, VertexAiSessionService)

    async def create_session(self, app_name: str) -> Session:
        session = await self._service.create_session(
            app_name=app_name, user_id=config.USER_ID, state={APP_KEY: app_name}
        )
        logger.info("Created new session", app_name=app_name, session_id=session.id)
        return session

    async def get_session(self, app_name: str, session_id: str) -> Session | None:
        try:
            session = await self._service.get_session(
                app_name=app_name, user_id=config.USER_ID, session_id=session_id
            )
        except Exception:
            logger.warning("Session lookup failed", app_name=app_name, session_id=session_id, exc_info=True)
            return None
        if session is not None and self._shared and self._app_of(session) not in (app_name, None):
            return None  # another agent's conversation
        return session

    async def list_sessions(self, app_name: str) -> list[Session]:
        """All sessions of *app_name*, newest first (events are usually not included)."""
        if self._shared:
            return [s for app, s in await self.list_all_sessions() if app == app_name]
        try:
            response = await self._service.list_sessions(app_name=app_name, user_id=config.USER_ID)
        except Exception:
            logger.warning("Listing sessions failed", app_name=app_name, exc_info=True)
            return []
        return sorted(response.sessions, key=lambda s: s.last_update_time or 0, reverse=True)

    async def list_all_sessions(self, app_names: list[str] | None = None) -> list[tuple[str, Session]]:
        """``(app_name, session)`` for every conversation of the browser user, newest first.

        On Agent Runtime this is one call for all apps; otherwise one per name in
        *app_names*. Sessions whose app cannot be determined are left out.
        """
        if not self._shared:
            pairs = [(app, s) for app in app_names or [] for s in await self.list_sessions(app)]
        else:
            try:
                response = await self._service.list_sessions(app_name="shared", user_id=config.USER_ID)
            except Exception:
                logger.warning("Listing sessions failed", exc_info=True)
                return []
            untagged = [s for s in response.sessions if self._app_of(s) is None]
            limit = asyncio.Semaphore(8)  # not hundreds of parallel requests for an old store

            async def resolve(s: Session) -> None:
                async with limit:
                    await self._resolve_legacy(s)

            await asyncio.gather(*(resolve(s) for s in untagged if s.id not in self._legacy))
            pairs = [(app, s) for s in response.sessions if (app := self._app_of(s))]
        return sorted(pairs, key=lambda p: p[1].last_update_time or 0, reverse=True)

    def _app_of(self, session: Session) -> str | None:
        """The app a session belongs to: its tag, or (old untagged sessions) what its events tell."""
        return (session.state or {}).get(APP_KEY) or self._legacy.get(session.id)

    async def _resolve_legacy(self, session: Session) -> None:
        """Find the app of a session created before tagging, from the authors of its events.

        A session without agent events stays unresolved (and is not listed).
        """
        try:
            full = await self._service.get_session(
                app_name=session.app_name, user_id=config.USER_ID, session_id=session.id
            )
        except Exception:
            return  # not cached – try again with the next listing
        authors = {e.author for e in (full.events if full else []) if e.author != "user"}
        trees = _agent_names_by_app()
        # The app whose root agent spoke, else the only app all speakers belong to.
        apps = {app for app in trees if app.removesuffix("_app") in authors}
        if len(apps) != 1:
            apps = {app for app, names in trees.items() if authors and authors <= names}
        self._legacy[session.id] = apps.pop() if len(apps) == 1 else None

    async def latest_or_new(self, app_name: str) -> tuple[Session, bool]:
        """Return the most recent session of *app_name*, or a new one. The bool says "new"."""
        sessions = await self.list_sessions(app_name)
        if sessions:
            session = await self.get_session(app_name, sessions[0].id)
            if session is not None:
                return session, False
        return await self.create_session(app_name), True

    async def delete_session(self, app_name: str, session_id: str) -> None:
        await self._service.delete_session(app_name=app_name, user_id=config.USER_ID, session_id=session_id)
        logger.info("Deleted session", app_name=app_name, session_id=session_id)


def _agent_names_by_app() -> dict[str, set[str]]:
    """App name -> names of all agents in its tree (authors of its events)."""
    from app.agent_repo.agent_registry import get_agent, list_agents  # avoid import cycle

    def names(agent) -> set[str]:
        found = {agent.name}
        for sub in getattr(agent, "sub_agents", None) or []:
            found |= names(sub)
        for tool in getattr(agent, "tools", None) or []:
            if getattr(tool, "agent", None) is not None:
                found |= names(tool.agent)
        return found

    result: dict[str, set[str]] = {}
    for entry in list_agents():
        agent = get_agent(entry["id"])
        result[f"{agent.name}_app"] = names(agent)
    return result


# Singleton – shared by all connections for the whole application lifetime.
session_handler = SessionHandler()
