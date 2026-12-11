"""Run agents on behalf of MCP clients.

MCP conversations are kept separate from the browser chat:

- They use their own user scope (``config.MCP_USER_ID``), so sessions, artifacts
  and memory never mix with the chat UI.
- Each conversation is an ADK session. Its ``session.id`` is handed to the client
  as ``conversation_id``; passing it back continues the conversation.
"""

import structlog
from google.adk.apps.app import App
from google.genai.types import Content
from mcp.server.mcpserver.exceptions import ToolError

from app import config
from app.agent_repo import get_agent
from app.agent_repo.team_controls import new_request_state, unattended_settings
from app.handlers.agent_team_app import create_agent_app
from app.handlers.agent_team_handler import session_lock, build_runner
from app.handlers.session_handler import APP_KEY, session_handler

logger = structlog.get_logger(__name__)


def _agent_app(agent_id: str) -> App:
    """Return the ADK App of *agent_id*, or raise a ToolError the client can read."""
    try:
        return create_agent_app(get_agent(agent_id))
    except KeyError:
        raise ToolError(f"Unknown agent '{agent_id}'. Call list_agents to see the available agents.")


def app_name_for(agent_id: str) -> str:
    """Return the ADK app name of *agent_id* (raises ToolError if unknown)."""
    return _agent_app(agent_id).name


async def run_agent(agent_id: str, content: Content, conversation_id: str | None) -> tuple[str, str]:
    """Send *content* to *agent_id* and return ``(conversation_id, reply_text)``.

    Starts a new conversation when *conversation_id* is ``None``.
    """
    agent_app = _agent_app(agent_id)

    service = session_handler.service
    if conversation_id:
        try:
            session = await service.get_session(
                app_name=agent_app.name, user_id=config.MCP_USER_ID, session_id=conversation_id
            )
        except Exception:
            session = None
        if session is not None and (session.state or {}).get(APP_KEY, agent_app.name) != agent_app.name:
            session = None  # a conversation of another agent (one shared store on Vertex)
        if session is None:
            raise ToolError(
                f"Unknown conversation_id '{conversation_id}' for agent '{agent_id}'. "
                "Omit conversation_id to start a new conversation."
            )
    else:
        session = await service.create_session(
            app_name=agent_app.name, user_id=config.MCP_USER_ID, state={APP_KEY: agent_app.name}
        )

    runner = build_runner(agent_app, session_handler)
    reply = ""
    # One run per conversation at a time (parallel calls would make the session stale).
    async with session_lock(f"mcp:{agent_app.name}", session.id):
        # No human can approve over MCP, so "ask" controls become "off".
        async for event in runner.run_async(
            user_id=config.MCP_USER_ID,
            session_id=session.id,
            new_message=content,
            state_delta={**unattended_settings(), **new_request_state()},
        ):
            if event.is_final_response() and event.content and event.content.parts:
                text = "".join(p.text for p in event.content.parts if p.text and not p.thought)
                if text:
                    reply = text

    logger.info(
        "MCP agent call finished",
        agent_id=agent_id,
        conversation_id=session.id,
        reply_length=len(reply),
    )
    return session.id, reply
