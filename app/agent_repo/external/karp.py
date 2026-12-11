"""KARP Research by SoulDriver – an external agent, reached over A2A.

KARP is run by another organisation (SoulDriver, Australia) and listed in the public
A2A Registry. This app only knows its agent card:
  https://agents.souldriver.com.au/.well-known/agent-card.json
It cannot see KARP's prompts, models or code – it sends an A2A message and gets an
A2A task back. KARP has GPT, Gemini, Grok and Claude each search the web and judge,
so the Gemini-only teams here get an independent second opinion.

Skills used (chosen with request metadata {"skill": ...}, as the card describes):
  fact_check        – verdict on ONE factual claim (free beta: 5 a day)
  research_cards    – multi-model research cards for a question (free beta: 25 a day)
  research_coverage – does KARP's library cover a question? (free)

Every call passes team_controls.check_external_allowed: off / ask (default) / auto and
a per-request limit, because the request text leaves this app.
"""

import json

import structlog
from google.adk.a2a import _compat
from google.adk.a2a.converters.part_converter import convert_a2a_part_to_genai_part
from google.adk.agents import BaseAgent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent
from google.adk.tools import AgentTool, ToolContext
from google.genai import types as genai_types

from app import config
from app.agent_repo import team_controls as tc

logger = structlog.get_logger(__name__)

KARP_LABEL = "KARP (SoulDriver)"
KARP_SKILLS = ("fact_check", "research_cards", "research_coverage")

# Metadata for the external-agent overview in the UI (/api/v1/external-agents).
KARP_META: dict[str, dict] = {
    "karp": {
        "label": "KARP Research",
        "provider": "SoulDriver (Australia)",
        "card_url": config.KARP_AGENT_CARD_URL,
        "tool": "ask_karp",
        "note": (
            "Requests leave this app: KARP forwards them to GPT, Gemini, Grok and Claude. "
            "Free beta: 5 fact-checks and 25 research-card requests a day."
        ),
    },
}

_remote_agents: dict[str, BaseAgent] = {}


def _compact(data: dict) -> str:
    """Turn KARP's structured result into short text an LLM can use."""
    summary = data.get("summary")
    if isinstance(summary, dict) and "verdicts" in data:  # fact_check
        lines = [
            f"Claim: {data.get('claim', '')}",
            (
                f"Verdict: {summary.get('verdict')} ({summary.get('agreement')} models agree, "
                f"mean confidence {summary.get('mean_confidence')}) – {summary.get('headline', '')}"
            ),
        ]
        sources: list[str] = []
        for v in data.get("verdicts") or []:
            lines.append(
                f"- {v.get('provider')} ({v.get('model')}): {v.get('verdict')}, "
                f"confidence {v.get('confidence')}. {str(v.get('reasoning', ''))[:400]}"
            )
            for c in v.get("citations") or []:
                url = c.get("url") if isinstance(c, dict) else None
                if url and url not in sources:
                    sources.append(url)
        if sources:
            lines.append("Sources: " + " ".join(sources[:6]))
        return "\n".join(lines)
    text = json.dumps(data, ensure_ascii=False)
    return text if len(text) <= 6000 else text[:6000] + " …(truncated)"


def _a2a_part_to_genai(a2a_part):
    """Like ADK's default converter, but structured data becomes readable text."""
    if _compat.is_data_part(a2a_part):
        return genai_types.Part(text=_compact(_compat.data_part_dict(a2a_part)))
    return convert_a2a_part_to_genai_part(a2a_part)


def _remote_agent(skill: str) -> BaseAgent:
    """One RemoteA2aAgent per skill: the skill travels as A2A request metadata."""
    if skill not in _remote_agents:
        metadata = {"skill": skill}
        if skill == "research_cards":
            metadata["max_cards"] = 3
        _remote_agents[skill] = RemoteA2aAgent(
            name=f"karp_{skill}",
            agent_card=config.KARP_AGENT_CARD_URL,
            description=f"KARP Research by SoulDriver – {skill} (external, A2A)",
            timeout=config.A2A_TIMEOUT,
            a2a_request_meta_provider=lambda _ctx, _msg, m=metadata: dict(m),
            a2a_part_converter=_a2a_part_to_genai,
        )
    return _remote_agents[skill]


async def ask_karp(request: str, skill: str, tool_context: ToolContext) -> dict:
    """Ask KARP, an EXTERNAL agent of another organisation (via the A2A protocol).

    Four AI models (GPT, Gemini, Grok, Claude) each search the web and judge – an
    independent second opinion from outside this app. A call may need the user's
    permission (depending on their settings) and uses KARP's small free daily quota, so use it only for what matters.

    Args:
        request: For fact_check: ONE short factual claim as a statement. For
            research_cards / research_coverage: one research question.
        skill: "fact_check" (verdict on one claim, 10-45 s), "research_cards"
            (multi-model research cards on a question) or "research_coverage"
            (free: does KARP's library cover the question?).
    """
    skill = skill if skill in KARP_SKILLS else "research_coverage"
    request = (request or "").strip()[:1500]
    blocked = tc.check_external_allowed(tool_context, KARP_LABEL, skill, request)
    if blocked:
        return blocked

    try:
        result = await AgentTool(_remote_agent(skill)).run_async(
            args={"request": request}, tool_context=tool_context
        )
    except Exception as e:
        logger.warning("KARP call failed", skill=skill, error=str(e))
        return {"status": "unreachable", "message": f"The external agent KARP did not answer ({e}). Continue without it."}

    if not result:
        return {"status": "unreachable", "message": "The external agent KARP returned no answer. Continue without it."}
    logger.info("KARP answered", skill=skill)
    return {
        "status": "done",
        "external_agent": KARP_LABEL,
        "protocol": "A2A",
        "skill": skill,
        "result": result,
    }
