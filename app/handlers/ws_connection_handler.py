"""WebSocket connection handler – manages the lifecycle of chat connections."""

import base64
import json

import structlog
from fastapi import WebSocket, WebSocketDisconnect

from app.agent_repo.team_controls import sanitize_settings
from app.config import DEFAULT_AGENT_ID
from app.handlers import notifier
from app.handlers.origin import same_origin
from app.handlers.agent_team_handler import AgentTeamHandler
from app.handlers.session_handler import session_handler
from app.telemetry import chat_request_span

logger = structlog.get_logger(__name__)


class WebSocketConnectionHandler:
    """Manages active WebSocket connections and their message loops.

    A single instance is created at module level and shared by the
    WebSocket router.  Each incoming connection is tracked in
    ``_active_connections`` for potential future broadcasting.
    """

    def __init__(self) -> None:
        self._active_connections: dict[str, WebSocket] = {}

    async def handle(self, ws: WebSocket) -> None:
        """Handle the full lifecycle of a WebSocket chat connection.

        Protocol (JSON messages):
          Client → Server:  {"action": "open_session", "agent_id": "...", "session_id": "..."|null}
                            (null / unknown id = new session; old sessions are kept → tabs)
          Client → Server:  {"action": "select_agent", "agent_id": "..."}  (its latest session)
          Client → Server:  {"action": "new_session"}                      (new session, same agent)
          Client → Server:  {"action": "message", "message": "...", "files": [...],
                             "team_settings": {...}}            (settings optional)
          Client → Server:  {"action": "confirm", "id": "...", "confirmed": true|false,
                             "team_settings": {...}}            (answer an approval)
          Client → Server:  {"message": "user text"}          (legacy shorthand)
          Server → Client:  {"type": "agent_ready", "agent_id": "...", "session_id": "...",
                             "new": bool, "title": "...", "history": [...]}
          Server → Client:  {"type": "partial|final", "author": "...", "content": "..."}
          Server → Client:  {"type": "activity", "author": "...", "content": "..."}
          Server → Client:  {"type": "confirm", "id": "...", "author": "...", "content": "hint"}
          Server → Client:  {"type": "team", "agent": "...", "call_id": "...", "state": "...", ...}
                            {"type": "plan", "steps": [...]}  {"type": "board", "author": "...", "note": "..."}
                            (live team overview, see event_presenter)
          Server → Client:  {"type": "inspect", "event": {...}}   (raw event for the Inspector,
                            see inspector.inspect_event)
          Server → Client:  {"type": "okf_curator", "action": "suggested|added|updated", "id": "...",
                             "title": "...", "from": "...", "agent": "...", "session_id": "..."}
                            (knowledge curator, after a request – see okf_curator.py)
          Server → Client:  {"type": "done"}
          Server → Client:  {"type": "error", "author": "system", "content": "..."}

        The client opens a session right after connecting (its active tab, or a new
        session of the default agent).
        """
        if not same_origin(ws.headers.get("origin"), ws.headers.get("host")):
            # Another website in the user's browser must not drive the agents (WebSocket hijacking).
            logger.warning("WebSocket from a foreign origin refused", origin=ws.headers.get("origin"))
            await ws.close(code=1008)
            return
        await ws.accept()
        connection_id = str(id(ws))
        self._active_connections[connection_id] = ws

        # Each connection gets its own handler; the session service is shared, so
        # sessions persist across reconnections (and restarts with a persistent backend).
        handler = AgentTeamHandler(session_handler)
        logger.info("WebSocket connected", connection_id=connection_id)
        # Background notifications (knowledge curator) reach every open tab.
        notifier.subscribe(connection_id, ws.send_json)

        try:
            while True:
                raw = await ws.receive_text()
                try:
                    data = json.loads(raw)
                except (json.JSONDecodeError, AttributeError):
                    data = {"message": raw.strip()}
                if not isinstance(data, dict):  # e.g. "42" or "true" – plain text, not a command
                    data = {"message": raw.strip()}
                try:
                    await self._dispatch(ws, handler, data, connection_id)
                except WebSocketDisconnect:
                    raise
                except Exception as e:
                    # One bad message must not close the connection – report it and go on.
                    logger.error("WebSocket message failed", connection_id=connection_id, error=str(e))
                    await ws.send_json({"type": "error", "author": "system", "content": f"Request failed: {e}"})
                    await ws.send_json({"type": "done"})

        except WebSocketDisconnect:
            logger.info("WebSocket disconnected", connection_id=connection_id)
        except Exception as e:
            logger.error("WebSocket error", connection_id=connection_id, error=str(e))
            try:
                await ws.send_json({"type": "error", "author": "system", "content": str(e)})
            except Exception:
                pass
        finally:
            self._active_connections.pop(connection_id, None)
            notifier.unsubscribe(connection_id)

    async def _dispatch(self, ws: WebSocket, handler: AgentTeamHandler, data: dict, connection_id: str) -> None:
        action = data.get("action", "message")
        if action == "open_session":          # open a session (a tab)
            await self._handle_open_session(ws, handler, data, connection_id)
        elif action == "select_agent":        # agent switching
            await self._handle_select_agent(ws, handler, data, connection_id)
        elif action == "new_session":
            await self._handle_new_session(ws, handler, connection_id)
        elif action == "confirm":             # approval answer (Approve / Reject)
            await self._handle_confirm(ws, handler, data, connection_id)
        else:                                 # chat message
            await self._handle_message(ws, handler, data, connection_id)

    async def _send_ready(self, ws: WebSocket, handler: AgentTeamHandler, session, is_new: bool) -> None:
        await ws.send_json({
            "type": "agent_ready",
            "agent_id": handler.agent_id,
            "session_id": handler.session_id,
            "new": is_new,
            "title": handler.session_title,
            "history": [] if is_new else handler.session_history(session),
        })

    async def _handle_open_session(
        self, ws: WebSocket, handler: AgentTeamHandler, data: dict, connection_id: str
    ) -> None:
        agent_id = str(data.get("agent_id") or DEFAULT_AGENT_ID).strip()
        session_id = data.get("session_id") or None
        try:
            session, is_new = await handler.open_session(agent_id, session_id)
            await self._send_ready(ws, handler, session, is_new)
            logger.info("Session opened", connection_id=connection_id, agent_id=agent_id, new=is_new)
        except ValueError as e:
            await ws.send_json({"type": "error", "author": "system", "content": str(e)})

    async def _handle_select_agent(
        self,
        ws: WebSocket,
        handler: AgentTeamHandler,
        data: dict,
        connection_id: str,
    ) -> None:
        agent_id = str(data.get("agent_id") or "").strip()
        if not agent_id:
            await ws.send_json({"type": "error", "author": "system", "content": "No agent_id provided."})
            return
        try:
            session, is_new = await handler.open_latest_session(agent_id)
            await self._send_ready(ws, handler, session, is_new)
            logger.info("Agent switched", connection_id=connection_id, agent_id=agent_id)
        except ValueError as e:
            await ws.send_json({"type": "error", "author": "system", "content": str(e)})

    async def _handle_new_session(
        self,
        ws: WebSocket,
        handler: AgentTeamHandler,
        connection_id: str,
    ) -> None:
        session, is_new = await handler.open_session(handler.agent_id or DEFAULT_AGENT_ID, None)
        await self._send_ready(ws, handler, session, is_new)
        logger.info("New session created", connection_id=connection_id, session_id=session.id)

    async def _handle_message(
        self,
        ws: WebSocket,
        handler: AgentTeamHandler,
        data: dict,
        connection_id: str,
    ) -> None:
        user_message = str(data.get("message") or "").strip()
        raw_files = data.get("files") or []
        if not isinstance(raw_files, list):
            raw_files = []

        if not handler.session_id:
            # No session opened yet (e.g. an old client): start one with the default agent.
            await handler.open_session(DEFAULT_AGENT_ID, None)

        if not user_message and not raw_files:
            await ws.send_json({"type": "error", "author": "system", "content": "Empty message."})
            return

        # Decode base64 file data into bytes for the handler
        file_parts: list[dict] = []
        for f in raw_files:
            if not isinstance(f, dict):
                continue
            try:
                file_parts.append({
                    "name": f.get("name", "file"),
                    "mime": f.get("mime", "application/octet-stream"),
                    "data": base64.b64decode(f["data"]),
                })
            except Exception:
                logger.warning("Skipping malformed file attachment", name=f.get("name"))

        logger.info(
            "User message received",
            connection_id=connection_id,
            message=user_message,
            file_count=len(file_parts),
        )

        # Stream agent events back over the WebSocket – one trace per request.
        with chat_request_span(f"chat {handler.agent_id}", self._span_attributes(handler, files=len(file_parts))):
            async for event_data in handler.stream_agent_response(
                user_message, files=file_parts, state_delta=self._team_settings(data)
            ):
                await ws.send_json(event_data)

        # Signal that the full response stream is complete
        await ws.send_json({"type": "done"})


    async def _handle_confirm(
        self,
        ws: WebSocket,
        handler: AgentTeamHandler,
        data: dict,
        connection_id: str,
    ) -> None:
        confirmation_id = str(data.get("id", "")).strip()
        if not confirmation_id:
            await ws.send_json({"type": "error", "author": "system", "content": "No confirmation id."})
            return
        confirmed = bool(data.get("confirmed"))
        logger.info("User answered approval", connection_id=connection_id, confirmed=confirmed)
        attributes = self._span_attributes(handler, confirmed=confirmed)
        with chat_request_span(f"chat {handler.agent_id} (approval)", attributes):
            async for event_data in handler.stream_confirmation(
                confirmation_id, confirmed, state_delta=self._team_settings(data)
            ):
                await ws.send_json(event_data)
        await ws.send_json({"type": "done"})

    @staticmethod
    def _span_attributes(handler: AgentTeamHandler, **extra) -> dict:
        """What a chat request's trace is about (shown in Cloud Trace)."""
        return {
            "app.agent_id": handler.agent_id,
            "gen_ai.conversation.id": handler.session_id,
            "app.adk_app": handler.app_name,
            **{f"app.{k}": v for k, v in extra.items()},
        }

    @staticmethod
    def _team_settings(data: dict) -> dict | None:
        """Validated team control settings from the client, as a session-state delta."""
        raw = data.get("team_settings")
        return sanitize_settings(raw) if isinstance(raw, dict) else None


# Singleton instance used by the WebSocket router.
ws_connection_handler = WebSocketConnectionHandler()
