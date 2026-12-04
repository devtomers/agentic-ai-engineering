"""MCP server – exposes selected API functionality as MCP tools.

Tools:
  - list_agents       – which agents exist and what they can do
  - ask_agent         – chat with any agent (multi-turn via conversation_id)
  - summarize_text    – summarize pasted text with the summarizer agent
  - summarize_file    – summarize an uploaded file (PDF, Word, text, images, ...)
  - list_artifacts    – files saved in a conversation
  - get_artifact      – read one of those files
"""

import base64
import binascii

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from app import config
from app.agent_repo import list_agents as registry_list_agents
from app.context.artifacts.artifact_service_handler import artifact_service_handler
from app.handlers.agent_team_handler import AgentTeamHandler
from app.mcp_server.agent_bridge import app_name_for, run_agent

SUMMARIZER_AGENT_ID = "summarizer_agent"

# Same per-message limit as the chat UI.
MAX_FILE_BYTES = 10 * 1024 * 1024

mcp_server = MCPServer(
    name="agentic-ai-engineering",
    instructions=(
        "Access to the agents of the Agentic AI Engineering app. Use summarize_text or "
        "summarize_file for summaries, ask_agent to chat with any agent from list_agents. "
        "Agent calls can take 10-60 seconds. Pass the returned conversation_id to continue "
        "a conversation; files uploaded in a conversation can be read with list_artifacts "
        "and get_artifact."
    ),
)

_READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
_AGENT_CALL = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True)


# ── Result models (become the tools' structured output schemas) ──────────


class AgentInfo(BaseModel):
    id: str
    label: str
    description: str
    accepts_files: bool = Field(description="True if the agent can work with uploaded files.")


class AgentReply(BaseModel):
    agent_id: str
    conversation_id: str = Field(description="Pass this back to continue the conversation.")
    reply: str = Field(description="The agent's answer (Markdown).")


class ArtifactList(BaseModel):
    agent_id: str
    conversation_id: str
    filenames: list[str]


class ArtifactContent(BaseModel):
    filename: str
    mime_type: str
    size_bytes: int
    encoding: str = Field(description="'text' if content is plain text, 'base64' otherwise.")
    content: str


# ── Agent tools ──────────────────────────────────────────────────────────


@mcp_server.tool(annotations=_READ_ONLY)
def list_agents() -> list[AgentInfo]:
    """List all agents of the app with a short description of what each one does."""
    return [
        AgentInfo(
            id=a["id"],
            label=a["label"],
            description=a["description"],
            accepts_files=bool(a.get("has_upload")),
        )
        for a in registry_list_agents()
    ]


@mcp_server.tool(annotations=_AGENT_CALL)
async def ask_agent(agent_id: str, message: str, conversation_id: str | None = None) -> AgentReply:
    """Send a message to an agent and return its reply.

    Args:
        agent_id: ID of the agent, see list_agents (e.g. "summarizer_agent").
        message: The message to send.
        conversation_id: Optional. Continue an earlier conversation with this agent;
            omit it to start a new one.
    """
    content = AgentTeamHandler._build_user_content(message)
    conv_id, reply = await run_agent(agent_id, content, conversation_id)
    return AgentReply(agent_id=agent_id, conversation_id=conv_id, reply=reply)


@mcp_server.tool(annotations=_AGENT_CALL)
async def summarize_text(
    text: str, instructions: str | None = None, conversation_id: str | None = None
) -> AgentReply:
    """Summarize a text with the summarizer agent.

    Args:
        text: The text to summarize.
        instructions: Optional wishes for the summary, e.g. "3 bullet points",
            "for a manager", "focus on the methodology", "in German".
        conversation_id: Optional. Continue an earlier summarizer conversation.
    """
    if not text.strip():
        raise ToolError("text is empty.")
    request = "Summarize the following text."
    if instructions:
        request += f" Instructions: {instructions}"
    message = f"{request}\n\n---\n{text}"
    content = AgentTeamHandler._build_user_content(message)
    conv_id, reply = await run_agent(SUMMARIZER_AGENT_ID, content, conversation_id)
    return AgentReply(agent_id=SUMMARIZER_AGENT_ID, conversation_id=conv_id, reply=reply)


@mcp_server.tool(annotations=_AGENT_CALL)
async def summarize_file(
    filename: str,
    content_base64: str,
    instructions: str | None = None,
    conversation_id: str | None = None,
) -> AgentReply:
    """Summarize a file with the summarizer agent. The file is saved as an artifact.

    Supported: PDF, Word (.docx), plain text, Markdown, CSV, JSON, HTML and images (max 10 MB).

    Args:
        filename: File name including extension (used to detect the file type).
        content_base64: The file content, base64-encoded.
        instructions: Optional wishes for the summary, e.g. "only the key figures".
        conversation_id: Optional. Continue an earlier summarizer conversation.
    """
    try:
        data = base64.b64decode(content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise ToolError("content_base64 is not valid base64.")
    if not data:
        raise ToolError("The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise ToolError(f"The file is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB.")

    message = instructions or ""
    content = AgentTeamHandler._build_user_content(
        message, [{"name": filename, "mime": "", "data": data}]
    )
    conv_id, reply = await run_agent(SUMMARIZER_AGENT_ID, content, conversation_id)
    return AgentReply(agent_id=SUMMARIZER_AGENT_ID, conversation_id=conv_id, reply=reply)


# ── Artifact tools ───────────────────────────────────────────────────────


@mcp_server.tool(annotations=_READ_ONLY)
async def list_artifacts(agent_id: str, conversation_id: str) -> ArtifactList:
    """List the files (artifacts) saved in a conversation, e.g. uploaded documents.

    Args:
        agent_id: The agent the conversation belongs to.
        conversation_id: The conversation_id returned by an earlier agent call.
    """
    keys = await artifact_service_handler.service.list_artifact_keys(
        app_name=app_name_for(agent_id),
        user_id=config.MCP_USER_ID,
        session_id=conversation_id,
    )
    return ArtifactList(agent_id=agent_id, conversation_id=conversation_id, filenames=keys)


@mcp_server.tool(annotations=_READ_ONLY)
async def get_artifact(agent_id: str, conversation_id: str, filename: str) -> ArtifactContent:
    """Read a file (artifact) saved in a conversation.

    Text files are returned as text, all other files base64-encoded.

    Args:
        agent_id: The agent the conversation belongs to.
        conversation_id: The conversation_id returned by an earlier agent call.
        filename: Name of the file, see list_artifacts.
    """
    part = await artifact_service_handler.service.load_artifact(
        app_name=app_name_for(agent_id),
        user_id=config.MCP_USER_ID,
        session_id=conversation_id,
        filename=filename,
    )
    if part is None:
        raise ToolError(f"No artifact '{filename}' in this conversation. Call list_artifacts.")

    if part.text is not None:
        data, mime = part.text.encode("utf-8"), "text/plain"
    elif part.inline_data and part.inline_data.data is not None:
        data = part.inline_data.data
        mime = part.inline_data.mime_type or "application/octet-stream"
    else:
        raise ToolError(f"Artifact '{filename}' has no readable content.")

    if mime.startswith("text/"):
        try:
            return ArtifactContent(
                filename=filename, mime_type=mime, size_bytes=len(data),
                encoding="text", content=data.decode("utf-8"),
            )
        except UnicodeDecodeError:
            pass
    return ArtifactContent(
        filename=filename, mime_type=mime, size_bytes=len(data),
        encoding="base64", content=base64.b64encode(data).decode("ascii"),
    )
