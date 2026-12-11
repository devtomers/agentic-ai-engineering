"""User controls for dynamic agent teams.

Settings live in session state (keys ``team_*``). The chat UI sends them with each
message (``state_delta``), so changes apply to the next request. Defaults come from
``app.config`` (env vars ``TEAM_*``).

Controlled behaviour:
  - Level 3 (dynamic planning):      max worker calls per request
  - Level 4 (dynamic team building): spawn mode off / ask / auto, max spawns,
                                     tools a spawned specialist may get
  - Level 5 (self-organizing team):  handoff mode off / ask / auto, max handoffs
  - External agents (A2A):           mode off / ask / auto, max calls per request
                                     (a call sends data to another organisation)
  - Knowledge base (OKF):            mode off / ask / auto, max new or updated
                                     concepts per request (okf_propose)
  - Knowledge curator (all agents):  off / suggest / auto (okf_curator.py)

"ask" uses ADK's tool confirmation: the run stops, the UI shows Approve / Reject,
and the answer resumes the run.
"""

import uuid
from typing import Any

from google.adk.tools import BaseTool, ToolContext

from app import config

MODES = ("off", "ask", "auto")
SPAWN_TOOL_CHOICES = ("web_search", "course_docs", "files")

MAX_WORKER_CALLS = "team_max_worker_calls"
SPAWN_MODE = "team_spawn_mode"
MAX_SPAWNS = "team_max_spawns"
SPAWN_TOOLS = "team_spawn_tools"
HANDOFF_MODE = "team_handoff_mode"
MAX_HANDOFFS = "team_max_handoffs"
EXTERNAL_MODE = "team_external_mode"
MAX_EXTERNAL = "team_max_external"
OKF_MODE = "team_okf_mode"
CURATOR_MODE = "team_okf_curator"
CURATOR_MODES = ("off", "suggest", "auto")
MAX_OKF = "team_max_okf"

# Per-request counters. They live in normal session state, tagged with the id of
# the request: "temp:" state would be lost at every Approve/Reject (a new run) and
# inside nested agent calls (AgentTool), so the limits would never be reached.
REQUEST_ID = "team_request_id"
_WORKER_CALLS_COUNT = "worker_calls"
_SPAWN_COUNT = "spawns"
_HANDOFF_COUNT = "handoffs"
_EXTERNAL_COUNT = "external_calls"
_OKF_COUNT = "okf_writes"

_LIMITS = {MAX_WORKER_CALLS: (1, 20), MAX_SPAWNS: (0, 5), MAX_HANDOFFS: (0, 15), MAX_EXTERNAL: (0, 5), MAX_OKF: (0, 5)}
_MODE_SETTINGS = (SPAWN_MODE, HANDOFF_MODE, EXTERNAL_MODE, OKF_MODE)


# ── Settings ─────────────────────────────────────────────────────────────


def _mode(value: str) -> str:
    # An unknown value (typo, "Ask") must not act like "auto": fall back to asking.
    value = str(value or "").strip().lower()
    return value if value in MODES else "ask"


def _limit(key: str, value: int) -> int:
    low, high = _LIMITS[key]
    return max(low, min(high, int(value)))


def default_settings() -> dict[str, Any]:
    curator = str(config.OKF_CURATOR_MODE or "").strip().lower()
    return {
        MAX_WORKER_CALLS: _limit(MAX_WORKER_CALLS, config.TEAM_MAX_WORKER_CALLS),
        SPAWN_MODE: _mode(config.TEAM_SPAWN_MODE),
        MAX_SPAWNS: _limit(MAX_SPAWNS, config.TEAM_MAX_SPAWNS),
        SPAWN_TOOLS: [t for t in config.TEAM_SPAWN_TOOLS if t in SPAWN_TOOL_CHOICES],
        HANDOFF_MODE: _mode(config.TEAM_HANDOFF_MODE),
        MAX_HANDOFFS: _limit(MAX_HANDOFFS, config.TEAM_MAX_HANDOFFS),
        EXTERNAL_MODE: _mode(config.TEAM_EXTERNAL_MODE),
        MAX_EXTERNAL: _limit(MAX_EXTERNAL, config.TEAM_MAX_EXTERNAL),
        OKF_MODE: _mode(config.TEAM_OKF_MODE),
        MAX_OKF: _limit(MAX_OKF, config.TEAM_MAX_OKF),
        CURATOR_MODE: curator if curator in CURATOR_MODES else "off",
    }


def sanitize_settings(raw: dict | None) -> dict[str, Any]:
    """Validate settings from a client; unknown keys are dropped, values clamped."""
    settings = default_settings()
    for key, value in (raw or {}).items():
        if key in _MODE_SETTINGS and value in MODES:
            settings[key] = value
        elif key == CURATOR_MODE and value in CURATOR_MODES:
            settings[key] = value
        elif key in _LIMITS:
            try:
                low, high = _LIMITS[key]
                settings[key] = max(low, min(high, int(value)))
            except (TypeError, ValueError, OverflowError):  # e.g. "abc", None, Infinity
                pass
        elif key == SPAWN_TOOLS and isinstance(value, list):
            settings[key] = [t for t in value if t in SPAWN_TOOL_CHOICES]
    return settings


def unattended_settings() -> dict[str, Any]:
    """Settings for callers without a human in the loop (e.g. MCP): "ask" becomes "off"."""
    settings = default_settings()
    for key in _MODE_SETTINGS:
        if settings[key] == "ask":
            settings[key] = "off"
    return settings


def get_setting(tool_context: ToolContext, key: str) -> Any:
    value = tool_context.state.get(key)
    return default_settings()[key] if value is None else value


# ── Approval helpers ─────────────────────────────────────────────────────


def approval_status(tool_context: ToolContext) -> str:
    """Return "pending" (not asked yet), "approved" or "rejected"."""
    confirmation = tool_context.tool_confirmation
    if confirmation is None:
        return "pending"
    return "approved" if confirmation.confirmed else "rejected"


def request_approval(tool_context: ToolContext, hint: str, payload: dict) -> dict:
    """Ask the user to approve the current tool call and end the run until they answer."""
    tool_context.request_confirmation(hint=hint, payload=payload)
    # End the turn here – otherwise the model would continue (and guess) before approval.
    tool_context.actions.skip_summarization = True
    return {"status": "awaiting_user_approval", "hint": hint}


def new_request_state() -> dict[str, str]:
    """State delta for a new user message: starts fresh per-request counters."""
    return {REQUEST_ID: uuid.uuid4().hex}


def _request_id(tool_context: ToolContext) -> str:
    # Callers without a request id (e.g. evals) count per ADK invocation.
    return tool_context.state.get(REQUEST_ID) or tool_context.invocation_id


def count_used(tool_context: ToolContext, counter: str) -> int:
    """How often *counter* was used in the current request."""
    value = tool_context.state.get(f"team_count:{counter}")
    if isinstance(value, dict) and value.get("request") == _request_id(tool_context):
        return int(value.get("n", 0))
    return 0


def count_one(tool_context: ToolContext, counter: str) -> int:
    """Add one use of *counter* to the current request; returns the new count."""
    used = count_used(tool_context, counter) + 1
    tool_context.state[f"team_count:{counter}"] = {"request": _request_id(tool_context), "n": used}
    return used


def take_slot(tool_context: ToolContext, counter: str, limit: int) -> bool:
    """Increment a per-request counter; False if the limit is already reached."""
    if count_used(tool_context, counter) >= limit:
        return False
    count_one(tool_context, counter)
    return True


# ── Level 3: limit worker calls of the orchestrator ──────────────────────


def make_worker_call_limiter(worker_names: set[str]):
    """before_tool_callback that caps how many workers the orchestrator calls per request."""

    def limit_worker_calls(tool: BaseTool, args: dict, tool_context: ToolContext) -> dict | None:
        if tool.name not in worker_names:
            return None
        limit = int(get_setting(tool_context, MAX_WORKER_CALLS))
        if take_slot(tool_context, _WORKER_CALLS_COUNT, limit):
            return None
        return {
            "status": "limit_reached",
            "message": f"Worker call limit ({limit}) reached. Answer with what you have.",
        }

    return limit_worker_calls


# ── Level 4: spawning specialists (used by the spawn_specialist tool) ────


def check_spawn_allowed(tool_context: ToolContext, role: str, tools: list[str]) -> dict | None:
    """Return a tool result that blocks or pauses the spawn, or None to proceed."""
    mode = get_setting(tool_context, SPAWN_MODE)
    if mode == "off":
        return {
            "status": "disabled",
            "message": "Creating new specialists is switched off by the user. Use existing workers.",
        }
    status = approval_status(tool_context)
    if status == "rejected":
        return {"status": "rejected_by_user", "message": "The user rejected this specialist."}
    limit = int(get_setting(tool_context, MAX_SPAWNS))
    if count_used(tool_context, _SPAWN_COUNT) >= limit:  # also for approved calls
        return {"status": "limit_reached", "message": f"Specialist limit ({limit}) reached."}
    if mode == "ask" and status == "pending":
        tool_list = ", ".join(tools) or "no tools"
        return request_approval(
            tool_context,
            hint=f"Create a new specialist '{role}' (tools: {tool_list})?",
            payload={"role": role, "tools": tools},
        )
    count_one(tool_context, _SPAWN_COUNT)
    return None


# ── Level 5: gate handoffs between peers ─────────────────────────────────


def gate_peer_handoff(tool: BaseTool, args: dict, tool_context: ToolContext) -> dict | None:
    """before_tool_callback for peers: applies the handoff mode and limit to transfers."""
    if tool.name != "transfer_to_agent":
        return None
    target = args.get("agent_name", "?")
    blocked_note = "Do NOT try to hand over again – finish the task yourself and answer the user."
    mode = get_setting(tool_context, HANDOFF_MODE)
    if mode == "off":
        return {"status": "handoffs_disabled", "message": f"Handoffs are switched off. {blocked_note}"}

    status = approval_status(tool_context)
    if status == "rejected":
        return {"status": "handoff_rejected_by_user", "message": blocked_note}
    limit = int(get_setting(tool_context, MAX_HANDOFFS))
    if count_used(tool_context, _HANDOFF_COUNT) >= limit:  # also for approved calls
        return {"status": "handoff_limit_reached", "message": f"Limit of {limit} handoffs reached. {blocked_note}"}
    if mode == "ask" and status == "pending":
        return request_approval(
            tool_context,
            hint=f"{tool_context.agent_name} wants to hand over to {target}. Allow?",
            payload={"from": tool_context.agent_name, "to": target},
        )
    count_one(tool_context, _HANDOFF_COUNT)
    return None


# ── External agents (A2A): calls that leave this app ─────────────────────


def check_external_allowed(tool_context: ToolContext, agent_label: str, skill: str, request: str) -> dict | None:
    """Return a tool result that blocks or pauses an external A2A call, or None to proceed."""
    mode = get_setting(tool_context, EXTERNAL_MODE)
    if mode == "off":
        return {
            "status": "external_disabled",
            "message": "External agents are switched off by the user. Answer without them.",
        }
    status = approval_status(tool_context)
    if status == "rejected":
        return {"status": "rejected_by_user", "message": "The user did not allow sending this to the external agent."}
    limit = int(get_setting(tool_context, MAX_EXTERNAL))
    if count_used(tool_context, _EXTERNAL_COUNT) >= limit:  # also for approved calls
        return {"status": "limit_reached", "message": f"Limit of {limit} external calls reached."}
    if mode == "ask" and status == "pending":
        preview = request if len(request) <= 160 else request[:157] + "..."
        return request_approval(
            tool_context,
            hint=f"Send to the external agent {agent_label} ({skill}): “{preview}”? This leaves the app.",
            payload={"agent": agent_label, "skill": skill},
        )
    count_one(tool_context, _EXTERNAL_COUNT)
    return None


# ── Knowledge base (OKF): agents add or update concepts ──────────────────


def check_okf_allowed(tool_context: ToolContext, title: str, target: str, update: bool) -> dict | None:
    """Return a tool result that blocks or pauses a knowledge-base write, or None to proceed."""
    mode = get_setting(tool_context, OKF_MODE)
    if mode == "off":
        return {"status": "okf_disabled", "message": "Adding to the knowledge base is switched off by the user. Just answer."}
    status = approval_status(tool_context)
    if status == "rejected":
        return {"status": "rejected_by_user", "message": "The user did not want this in the knowledge base. Do not propose it again."}
    limit = int(get_setting(tool_context, MAX_OKF))
    if count_used(tool_context, _OKF_COUNT) >= limit:  # also for approved calls
        return {"status": "limit_reached", "message": f"Limit of {limit} knowledge-base changes per request reached."}
    if mode == "ask" and status == "pending":
        verb = f"Update “{target}” in" if update else f"Add “{title}” to"
        return request_approval(
            tool_context,
            hint=f"{verb} the knowledge base (OKF)? It stays marked as unverified until you review it in 📖 Knowledge.",
            payload={"title": title, "concept": target, "update": update},
        )
    count_one(tool_context, _OKF_COUNT)
    return None


# ── Web search budget (all agents with google_search) ───────────────────

# With bypass_multi_tools_limit, ADK runs google_search as this agent tool.
WEB_SEARCH_TOOL = "google_search_agent"


def limit_web_searches(tool: BaseTool, args: dict, tool_context: ToolContext) -> dict | None:
    """before_tool_callback: at most WEB_MAX_SEARCHES web searches per agent and request."""
    if tool.name != WEB_SEARCH_TOOL:
        return None
    counter = f"web_searches:{tool_context.agent_name}"
    used = count_used(tool_context, counter)
    if used >= config.WEB_MAX_SEARCHES:
        return {
            "status": "limit_reached",
            "message": (
                f"You have already searched the web {used} times for this request. Do not search "
                "again: answer with what you found and say what remains uncertain."
            ),
        }
    count_one(tool_context, counter)
    return None


def with_web_search_budget(kwargs: dict) -> dict:
    """Agent kwargs with limit_web_searches added in front of any before_tool_callback."""
    existing = kwargs.get("before_tool_callback")
    others = [] if existing is None else list(existing) if isinstance(existing, (list, tuple)) else [existing]
    return {**kwargs, "before_tool_callback": [limit_web_searches, *others]}
