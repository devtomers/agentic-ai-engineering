"""Handler for agent team management and orchestration."""

import asyncio
import contextlib
import weakref
from collections.abc import AsyncGenerator

import structlog
from google.adk.apps.app import App
from google.adk.runners import Runner
from google.adk.sessions import Session
from google.genai.types import Content, FunctionResponse, Part

from app import config
from app.agent_repo import get_agent
from app.context.artifacts.artifact_service_handler import artifact_service_handler
from app.context.memory.memory_bank_handler import memory_bank_handler
from app.agent_repo.team_controls import new_request_state
from app.handlers.agent_team_app import create_agent_app
from app.handlers.event_presenter import CONFIRMATION_CALL, present_event
from app.handlers.file_parts import file_to_part
from app.handlers.inspector import inspect_event
from app.handlers.progress_plugin import progress_queue
from app.handlers.session_handler import APP_KEY, SessionHandler

logger = structlog.get_logger(__name__)


def build_runner(agent_app: App, session_handler: SessionHandler) -> Runner:
    """Create an ADK Runner wired to the shared session, artifact and memory services."""
    runner_kwargs = dict(
        app=agent_app,
        session_service=session_handler.service,
        artifact_service=artifact_service_handler.service,
    )
    if memory_bank_handler.service is not None:
        runner_kwargs["memory_service"] = memory_bank_handler.service
    return Runner(**runner_kwargs)


# Weak values: a lock disappears once no run holds or waits for it (no growth forever).
_SESSION_LOCKS: weakref.WeakValueDictionary[tuple[str, str], asyncio.Lock] = weakref.WeakValueDictionary()


def session_lock(app_name: str | None, session_id: str) -> asyncio.Lock:
    """One lock per conversation, shared by all connections (WebSocket and MCP) of this server."""
    key = (app_name or "", session_id)
    lock = _SESSION_LOCKS.get(key)
    if lock is None:
        lock = _SESSION_LOCKS[key] = asyncio.Lock()
    return lock


# Older sessions started with a hidden prompt that let the LLM introduce the agent.
# Today the intro is a fixed text shown by the browser (agent_repo/intros.py); these
# prompts are still hidden when such an old session is replayed.
_HIDDEN_PROMPTS = {"Hello! Please introduce yourself briefly.", "Hello!"}
TITLE_KEY = "session_title"


class AgentTeamHandler:
    """One per WebSocket connection: the agent and session the user is currently in.

    Switching the agent or opening another session never deletes anything – the old
    sessions stay in the session service and can be opened again (the UI's tabs).
    """

    def __init__(self, session_handler: SessionHandler) -> None:
        self._session_handler = session_handler
        self.session_id: str | None = None
        self.session_title: str = ""
        self.session_tagged: bool = False
        self.runner: Runner | None = None
        self.agent_id: str | None = None
        self.app_name: str | None = None

    async def open_session(self, agent_id: str, session_id: str | None = None) -> tuple[Session, bool]:
        """Make *agent_id* / *session_id* the active conversation.

        ``session_id=None`` starts a new session. An unknown or deleted session id
        also starts a new one. Returns ``(session, is_new)``.
        """
        try:
            agent = get_agent(agent_id)
        except KeyError:
            logger.error("Unknown agent requested", agent_id=agent_id)
            raise ValueError(f"Unknown agent: {agent_id}")

        agent_app = create_agent_app(agent)
        session = None
        if session_id:
            session = await self._session_handler.get_session(agent_app.name, session_id)
        is_new = session is None
        if is_new:
            session = await self._session_handler.create_session(agent_app.name)

        self.agent_id = agent_id
        self.app_name = agent_app.name
        self.session_id = session.id
        self.session_title = str(session.state.get(TITLE_KEY) or "")
        self.session_tagged = APP_KEY in session.state
        self.runner = build_runner(agent_app, self._session_handler)
        logger.info("Opened session", agent_id=agent_id, session_id=session.id, new=is_new)
        return session, is_new

    async def open_latest_session(self, agent_id: str) -> tuple[Session, bool]:
        """Open the most recent session of *agent_id*, or a new one."""
        try:
            agent_app = create_agent_app(get_agent(agent_id))
        except KeyError:
            raise ValueError(f"Unknown agent: {agent_id}") from None
        session, _ = await self._session_handler.latest_or_new(agent_app.name)
        return await self.open_session(agent_id, session.id)

    @staticmethod
    def session_history(session: Session) -> list[dict]:
        """Replay a stored session as UI messages, so a reopened tab shows its conversation.

        Uses the same ``present_event`` as the live stream, plus ``user`` messages.
        Approval cards get ``answered``: True / False, "skipped" (the user sent a new
        message instead of answering) or None (still open – can be answered now).
        """
        messages: list[dict] = []
        answers: dict[str, bool] = {}
        for event in session.events:
            if event.author != "user":
                messages.extend(m for m in present_event(event) if m["type"] != "partial")
                continue
            for response in event.get_function_responses():
                if response.name == CONFIRMATION_CALL and response.id:
                    answers[response.id] = bool((response.response or {}).get("confirmed"))
            parts = event.content.parts if event.content and event.content.parts else []
            text = "\n".join(p.text for p in parts if p.text).strip()
            files = sum(1 for p in parts if p.inline_data)
            if text in _HIDDEN_PROMPTS or (not text and not files):
                continue
            if files:
                text = ("📎 " + str(files) + " file(s)\n\n" + text).strip()
            messages.append({"type": "user", "content": text})
        newer_user_message = False
        for message in reversed(messages):
            if message["type"] == "user":
                newer_user_message = True
            elif message["type"] == "confirm":
                answer = answers.get(message["id"])
                message["answered"] = answer if answer is not None else ("skipped" if newer_user_message else None)
        return messages

    @staticmethod
    def _build_user_content(
        text: str,
        files: list[dict] | None = None,
    ) -> Content:
        """Build a ``Content`` message from text and optional file attachments.

        Each file dict is expected to have:
          - ``name`` (str): filename
          - ``mime`` (str): MIME type
          - ``data`` (bytes): raw file bytes

        See ``app.handlers.file_parts.file_to_part`` for how each file type
        is converted (text inlined, .docx extracted, PDF/images as inline_data).
        """
        parts: list[Part] = [
            file_to_part(
                f.get("name", "file"),
                f.get("mime", "application/octet-stream"),
                f["data"],
            )
            for f in files or []
        ]

        if text:
            parts.append(Part(text=text))

        if not parts:
            parts.append(Part(text=""))

        return Content(parts=parts, role="user")

    async def _log_session(self) -> None:
        """Fetch the current session and log it in a structured way."""
        try:
            session = await self._session_handler.service.get_session(
                app_name=self.app_name,
                user_id=config.USER_ID,
                session_id=self.session_id,
            )
            if session is None:
                return
            logger.info(
                "Session state after turn",
                session_id=session.id,
                app_name=session.app_name,
                user_id=session.user_id,
                event_count=len(session.events),
                state_keys=list(session.state.keys()),
                state=session.state,
                last_update_time=session.last_update_time,
            )
        except Exception:
            logger.warning("Failed to log session state", exc_info=True)

    async def get_agent_response(self, user_query: str, *, files: list[dict] | None = None) -> str:
        """Send a user query and return the final agent response text."""
        if not self.runner or not self.session_id:
            raise RuntimeError("Agent team runner has not been created yet.")

        user_message = self._build_user_content(user_query, files)

        try:
            final_response_text = ""
            for event in self.runner.run(
                user_id=config.USER_ID,
                session_id=self.session_id,
                new_message=user_message,
            ):
                if event.is_final_response() and event.content and event.content.parts:
                    final_response_text = "".join(
                        part.text for part in event.content.parts if part.text
                    )

            logger.info(
                "Received response from agent team",
                response_length=len(final_response_text),
            )
            await self._log_session()
            return final_response_text

        except Exception as e:
            logger.error(
                "Failed to get response from agent team",
                error=str(e),
            )
            raise

    async def stream_agent_response(
        self,
        user_query: str,
        *,
        files: list[dict] | None = None,
        state_delta: dict | None = None,
    ) -> AsyncGenerator[dict]:
        """Stream UI messages for a user message (see ``event_presenter`` for the types).

        Args:
            user_query: The user's text message.
            files: Optional list of dicts with keys ``name``, ``mime``, ``data`` (bytes).
            state_delta: Optional session-state updates applied with this message
                (e.g. the team control settings from the UI).
        """
        user_message = self._build_user_content(user_query, files)
        # A new request: fresh per-request limits (an Approve/Reject continues the old one).
        state_delta = {**(state_delta or {}), **new_request_state()}
        if user_query and user_query not in _HIDDEN_PROMPTS and not self.session_title:
            # The first real message names the session (shown on its tab).
            self.session_title = user_query.strip()[:60]
            state_delta = {**(state_delta or {}), TITLE_KEY: self.session_title}
        if not self.session_tagged:
            # Sessions from before app tagging get their tag with the next message.
            state_delta = {**(state_delta or {}), APP_KEY: self.app_name}
            self.session_tagged = True
        async for message in self._stream(user_message, state_delta):
            yield message

    async def stream_confirmation(
        self,
        confirmation_id: str,
        confirmed: bool,
        *,
        state_delta: dict | None = None,
    ) -> AsyncGenerator[dict]:
        """Answer a pending tool confirmation (Approve / Reject) and stream the resumed run."""
        answer = Content(
            role="user",
            parts=[
                Part(
                    function_response=FunctionResponse(
                        id=confirmation_id,
                        name=CONFIRMATION_CALL,
                        response={"confirmed": confirmed},
                    )
                )
            ],
        )
        async for message in self._stream(answer, state_delta):
            yield message

    async def _stream(
        self, content: Content, state_delta: dict | None
    ) -> AsyncGenerator[dict]:
        if not self.runner or not self.session_id:
            raise RuntimeError("Agent team runner has not been created yet.")

        # One run per conversation at a time: two windows on the same session would
        # otherwise write conflicting events (the session store rejects the second).
        lock = session_lock(self.app_name, self.session_id)
        if lock.locked():
            yield {"type": "activity", "author": "system",
                   "content": "⏳ This conversation is busy in another window – waiting until it is done…"}
        async with lock:
            try:
                async for item in self._run_with_progress(content, state_delta):
                    if isinstance(item, dict):  # an agent started (ProgressPlugin)
                        yield item
                        continue
                    event = item
                    for message in present_event(event):
                        yield message
                    if not event.partial:
                        # Raw view of the event for the Inspector (Events / Timeline tabs).
                        yield {"type": "inspect", "event": inspect_event(event)}

            except Exception as e:
                logger.error("Streaming error", error=str(e), error_type=type(e).__name__)
                text = str(e)
                if type(e).__name__ == "StaleSessionError" or "stale session" in text:
                    text = ("This conversation was changed in another window at the same time. "
                            "Reopen the tab (or reload the page) to see the current state, then send again.")
                yield {"type": "error", "author": "system", "content": text}
                return

        await self._log_session()

    async def _run_with_progress(self, content: Content, state_delta: dict | None) -> AsyncGenerator:
        """ADK events of the run, merged with the ProgressPlugin's "agent started" messages.

        The run is pumped in its own task into one queue, so a start message can be
        sent while no event arrives – e.g. a web search inside a model call.
        """
        queue: asyncio.Queue = asyncio.Queue()
        done = object()
        token = progress_queue.set(queue)  # copied into the pump task and ADK's sub-tasks

        async def pump() -> None:
            try:
                async for event in self.runner.run_async(
                    user_id=config.USER_ID,
                    session_id=self.session_id,
                    new_message=content,
                    state_delta=state_delta,
                ):
                    await queue.put(event)
            except BaseException as e:  # handed to the consumer
                await queue.put(e)
            finally:
                await queue.put(done)

        task = asyncio.create_task(pump())
        progress_queue.reset(token)
        try:
            while (item := await queue.get()) is not done:
                if isinstance(item, BaseException):
                    raise item
                yield item
        finally:
            if not task.done():
                task.cancel()
                with contextlib.suppress(BaseException):
                    await task
    