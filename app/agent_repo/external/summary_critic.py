"""Summary Critic – the project's OWN external agent, reached over A2A.

It is a separate service (external_agents/summary_critic, deployable to Hugging Face
Spaces). The study assistant only knows its agent card (SUMMARY_CRITIC_CARD_URL) and
calls it with ADK's RemoteA2aAgent – exactly like an agent of another organisation.
"""

import structlog
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent
from google.adk.tools import AgentTool, ToolContext

from app import config
from app.agent_repo import team_controls as tc

logger = structlog.get_logger(__name__)

CRITIC_LABEL = "Summary Critic (your A2A agent)"

CRITIC_META: dict[str, dict] = {
    "summary_critic": {
        "label": "Summary Critic",
        "provider": "this project (own A2A service)",
        "card_url": config.SUMMARY_CRITIC_CARD_URL,
        "tool": "ask_summary_critic",
        "note": (
            "The summary and an excerpt of its source are sent to the Summary Critic service "
            "(external_agents/summary_critic) – locally a Docker container, or a Hugging Face Space."
        ),
    },
}

_remote = None


def _critic_agent() -> RemoteA2aAgent:
    global _remote
    if _remote is None:
        _remote = RemoteA2aAgent(
            name="summary_critic",
            agent_card=config.SUMMARY_CRITIC_CARD_URL,
            description="Evaluates a summary against its source (external, A2A)",
            timeout=config.A2A_TIMEOUT,
        )
    return _remote


async def ask_summary_critic(summary: str, source: str, tool_context: ToolContext) -> dict:
    """Have the summary evaluated by the Summary Critic, an external agent (A2A).

    It judges coverage, faithfulness (no invented facts), conciseness and clarity and
    returns a JSON evaluation. The call may need the user's permission, depending on their settings (data leaves the app).

    Args:
        summary: The complete summary to evaluate.
        source: The source text the summary was written from (the pasted text or the
            relevant content of the uploaded document; an excerpt of up to ~6000
            characters is enough). Empty if there is no source.
    """
    summary = (summary or "").strip()[:4000]
    source = (source or "").strip()[:6000]
    blocked = tc.check_external_allowed(tool_context, CRITIC_LABEL, "evaluate_summary", summary)
    if blocked:
        return blocked
    message = f"SUMMARY:\n{summary}\n\nSOURCE:\n{source or '(no source given)'}"
    try:
        result = await AgentTool(_critic_agent()).run_async(args={"request": message}, tool_context=tool_context)
    except Exception as e:
        logger.warning("Summary Critic call failed", error=str(e))
        return {"status": "unreachable", "message": f"The Summary Critic did not answer ({e}). Continue without it."}
    if not result:
        return {"status": "unreachable", "message": "The Summary Critic returned no answer. Continue without it."}
    return {"status": "done", "external_agent": CRITIC_LABEL, "protocol": "A2A", "evaluation": result}
