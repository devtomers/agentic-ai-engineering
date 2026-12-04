"""Session handler – owns the ADK session service.

Every conversation is its own ADK session, addressed by ``(app_name, session_id)``.
Sessions are never replaced: switching the agent or starting a new conversation
keeps the old sessions, so the UI can show them as tabs and go back to them.

Backends (``SESSION_BACKEND``):
  - ``VERTEX``    VertexAiSessionService – Agent Runtime, persistent (default on Cloud Run)
  - ``SQLITE``    SqliteSessionService – a local file, persistent (default locally)
  - ``IN_MEMORY`` InMemorySessionService – lost on restart
"""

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

    @property
    def service(self) -> BaseSessionService:
        """The underlying ADK session service (required by ``Runner``)."""
        return self._service

    async def create_session(self, app_name: str) -> Session:
        session = await self._service.create_session(app_name=app_name, user_id=config.USER_ID)
        logger.info("Created new session", app_name=app_name, session_id=session.id)
        return session

    async def get_session(self, app_name: str, session_id: str) -> Session | None:
        try:
            return await self._service.get_session(
                app_name=app_name, user_id=config.USER_ID, session_id=session_id
            )
        except Exception:
            logger.warning("Session lookup failed", app_name=app_name, session_id=session_id, exc_info=True)
            return None

    async def list_sessions(self, app_name: str) -> list[Session]:
        """All sessions of *app_name*, newest first (events are usually not included)."""
        try:
            response = await self._service.list_sessions(app_name=app_name, user_id=config.USER_ID)
        except Exception:
            logger.warning("Listing sessions failed", app_name=app_name, exc_info=True)
            return []
        return sorted(response.sessions, key=lambda s: s.last_update_time or 0, reverse=True)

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


# Singleton – shared by all connections for the whole application lifetime.
session_handler = SessionHandler()
