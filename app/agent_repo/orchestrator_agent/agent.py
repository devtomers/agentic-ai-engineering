"""Orchestrator – Level 3 (dynamic planning) + Level 4 (dynamic team building).

Level 3: the orchestrator records a plan (record_plan), calls workers as tools (AgentTool;
several calls in one turn run in parallel), checks the results and re-plans if needed.
The number of worker calls per request is capped (user setting).

Level 4: if no worker fits, spawn_specialist creates a new LlmAgent at runtime with a
generated role/instruction and only approved tools. Controlled by the user: mode
off / ask (approve each) / auto, max specialists per request, allowed tools.
"""

import re

import structlog
from google.adk.agents import LlmAgent
from google.adk.tools import preload_memory
from google.adk.tools import AgentTool, ToolContext, load_artifacts
from google.adk.tools.google_search_tool import GoogleSearchTool

from app.agent_repo import team_controls as tc
from app.agent_repo.course_expert_agent import create_course_expert_agent
from app.agent_repo.external import ask_karp
from app.agent_repo.models import default_model
from app.agent_repo.orchestrator_agent.prompt import (
    ORCHESTRATOR_INSTRUCTION,
    SPECIALIST_SUFFIX,
)
from app.agent_repo.report_agent import (
    create_critic_agent,
    create_report_pipeline,
    create_writer_agent,
)
from app.agent_repo.researcher_agent import create_researcher_agent
from app.agent_repo.summarizer_agent import create_summarizer_agent
from app.agent_repo.tools import search_course_documents

logger = structlog.get_logger(__name__)

PLAN_KEY = "team_plan"

# Tools a spawned specialist can be given (factories: a fresh tool per agent).
_SPECIALIST_TOOLS = {
    "web_search": lambda: GoogleSearchTool(bypass_multi_tools_limit=True),
    "course_docs": lambda: search_course_documents,
    "files": lambda: load_artifacts,
}


def record_plan(steps: list[str], tool_context: ToolContext) -> dict:
    """Record or update your plan. Call it before delegating and whenever you re-plan.

    Args:
        steps: Ordered, short steps, each naming the worker that does it (max. 10).
    """
    tool_context.state[PLAN_KEY] = [s.strip()[:200] for s in steps[:10]]
    return {"status": "recorded", "steps": len(tool_context.state[PLAN_KEY])}


def specialist_name(role: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", role.lower()).strip("_")[:40]
    return f"specialist_{slug or 'agent'}"


async def spawn_specialist(
    role: str, instruction: str, task: str, tools: list[str], tool_context: ToolContext
) -> dict:
    """Create a new, temporary specialist agent for a step no existing worker covers, and run it.

    Args:
        role: Short role name, e.g. "Statistics tutor" or "Devil's advocate".
        instruction: The specialist's system instruction: who it is, how it works, output format.
        task: The concrete, self-contained task for the specialist.
        tools: Tools it needs, any of "web_search", "course_docs", "files" (may be empty).
    """
    allowed = set(tc.get_setting(tool_context, tc.SPAWN_TOOLS))
    granted = [t for t in dict.fromkeys(tools) if t in allowed and t in _SPECIALIST_TOOLS]
    denied = [t for t in tools if t not in granted]

    blocked = tc.check_spawn_allowed(tool_context, role, granted)
    if blocked:
        return blocked

    specialist = LlmAgent(
        name=specialist_name(role),
        model=default_model(),
        description=role[:200],
        # A callable instruction: ADK would otherwise treat "{...}" in the LLM-written
        # text as session-state placeholders (KeyError, or leaking state into the prompt).
        instruction=lambda _ctx, text=instruction[:4000] + SPECIALIST_SUFFIX: text,
        tools=[_SPECIALIST_TOOLS[t]() for t in granted],
        before_tool_callback=tc.limit_web_searches,
    )
    try:
        result = await AgentTool(specialist).run_async(args={"request": task}, tool_context=tool_context)
    except Exception as e:  # a failed specialist must not end the orchestrator's whole request
        logger.warning("Specialist failed", role=role, error=str(e))
        return {"status": "error", "specialist": role, "message": f"The specialist failed ({e}). Continue without it."}
    return {"status": "done", "specialist": role, "tools": granted, "denied_tools": denied, "result": result}


_workers = [
    create_researcher_agent("researcher"),
    create_course_expert_agent("course_expert"),
    create_summarizer_agent("summarizer"),
    create_writer_agent("writer"),
    create_critic_agent("critic"),
    create_report_pipeline("report_pipeline", prefix="pipeline_"),
]
_worker_tools = [AgentTool(w) for w in _workers]

orchestrator_agent = LlmAgent(
    name="orchestrator",
    model=default_model(),
    description="Plans multi-step tasks, delegates to workers in parallel and can create new specialists.",
    instruction=ORCHESTRATOR_INSTRUCTION + (
        "\nYou may know facts about the user from memory (past conversations). Use them to fit "
        "your answer to the user, but never pass personal facts about the user to ask_karp – "
        "that is an external service of another organisation."
    ),
    # ask_karp: an external agent (A2A); gated by the user's external-agent controls.
    # preload_memory: the shared memory of the user (only the lead – workers get tasks).
    tools=[preload_memory, record_plan, *_worker_tools, spawn_specialist, ask_karp],
    # Level 3 guardrail: cap worker calls (spawning counts as a worker call too).
    before_tool_callback=tc.make_worker_call_limiter({w.name for w in _workers} | {"spawn_specialist"}),
)
