"""Describe who is in a team, derived from the ADK agent tree (for the UI's team overview).

Each member is a dict:
  name        – agent name (= event author in the chat stream)
  description – the agent's description
  role        – "lead"   the LlmAgent the request goes to (coordinator, orchestrator, entry)
                "member" a sub-agent the lead transfers to (Level 2, 5)
                "tool"   a worker the lead calls as AgentTool (Level 3/4)
                "step"   a step of a workflow agent (Level 1)
                "remote" an external agent of another organisation, reached over A2A
                         (label, provider and card_url are added)
  group       – for steps: the workflow agent it belongs to ({name, kind, max_iterations})
  aliases     – names of nested agents whose events count for this member
                (e.g. the steps inside a whole pipeline that is one member)

Specialists created at runtime (Level 4) are not part of the tree; the UI adds them live.
"""

from google.adk.agents import BaseAgent, LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.tools import AgentTool

from app.agent_repo.external import EXTERNAL_AGENTS

_EXTERNAL_TOOLS = {meta["tool"]: agent_id for agent_id, meta in EXTERNAL_AGENTS.items()}

_WORKFLOW_KINDS = ((ParallelAgent, "parallel"), (LoopAgent, "loop"), (SequentialAgent, "sequential"))


def _workflow_kind(agent: BaseAgent) -> str | None:
    for cls, kind in _WORKFLOW_KINDS:
        if isinstance(agent, cls):
            return kind
    return None


def _descendants(agent: BaseAgent) -> list[str]:
    names: list[str] = []
    for sub in agent.sub_agents:
        names.append(sub.name)
        names.extend(_descendants(sub))
    return names


def _member(agent: BaseAgent, role: str, group: dict | None = None) -> dict:
    return {
        "name": agent.name,
        "description": agent.description,
        "role": role,
        "group": group,
        "aliases": _descendants(agent),
    }


def _workflow_steps(agent: BaseAgent, group: dict | None) -> list[dict]:
    kind = _workflow_kind(agent)
    if kind is None:
        return [_member(agent, "step", group)]
    own = {"name": agent.name, "kind": kind, "max_iterations": getattr(agent, "max_iterations", None)}
    steps: list[dict] = []
    for sub in agent.sub_agents:
        steps.extend(_workflow_steps(sub, own))
    return steps


def _remote_members(root: BaseAgent) -> list[dict]:
    """External A2A agents that any agent in the tree can call (via their tool)."""
    found: list[str] = []
    callers: dict[str, list[str]] = {}
    stack = [root]
    while stack:
        agent = stack.pop()
        stack.extend(agent.sub_agents)
        for tool in getattr(agent, "tools", None) or []:
            tool_name = getattr(tool, "__name__", None) or getattr(tool, "name", None)
            remote = _EXTERNAL_TOOLS.get(tool_name)
            if remote:
                if remote not in found:
                    found.append(remote)
                callers.setdefault(remote, []).append(agent.name)
    return [
        {
            "name": remote,
            "label": EXTERNAL_AGENTS[remote]["label"],
            "description": f"External agent by {EXTERNAL_AGENTS[remote]['provider']}, reached over A2A",
            "provider": EXTERNAL_AGENTS[remote]["provider"],
            "card_url": EXTERNAL_AGENTS[remote]["card_url"],
            "role": "remote",
            "group": None,
            "aliases": [],
            "called_by": callers.get(remote, []),
        }
        for remote in found
    ]


def team_members(root: BaseAgent) -> list[dict]:
    """Return the members of the team rooted at *root* (plus external A2A agents it uses)."""
    if not isinstance(root, LlmAgent):
        return _workflow_steps(root, None) + _remote_members(root)
    members = [{**_member(root, "lead"), "aliases": []}]
    members += [_member(sub, "member") for sub in root.sub_agents]
    members += [_member(tool.agent, "tool") for tool in root.tools if isinstance(tool, AgentTool)]
    return members + _remote_members(root)


# ── Topology: the full agent tree, for the 🗺 Topology view ──────────────

_TOOL_NOTES = {
    "google_search": "Google Search (built-in grounding)",
    "search_course_documents": "RAG over the course documents",
    "load_artifacts": "reads uploaded files",
    "preload_memory": "loads Memory Bank facts",
    "load_memory": "searches Memory Bank",
    "record_plan": "writes the plan to session state",
    "spawn_specialist": "creates a new LlmAgent at runtime – gated by Settings › Level 4",
    "post_note": "writes to the shared board",
    "read_board": "reads the shared board",
    "exit_loop": "ends the LoopAgent early",
}


def _agent_type(agent: BaseAgent) -> str:
    return type(agent).__name__


def _model_name(agent: BaseAgent) -> str | None:
    model = getattr(agent, "model", None)
    if not model:
        return None
    return getattr(model, "model", None) or str(model)


def _callbacks(agent: BaseAgent) -> list[dict]:
    """Callbacks (guards / hooks) an agent runs, e.g. the handoff gate or the worker limit."""
    found = []
    for hook in ("before_agent_callback", "after_agent_callback", "before_model_callback",
                 "after_model_callback", "before_tool_callback", "after_tool_callback"):
        value = getattr(agent, hook, None)
        for fn in value if isinstance(value, list) else [value]:
            if fn:
                found.append({"hook": hook, "name": getattr(fn, "__name__", type(fn).__name__)})
    return found


def _external_node(remote: str) -> dict:
    meta = EXTERNAL_AGENTS[remote]
    return {
        "name": remote,
        "type": "RemoteA2aAgent",
        "external": True,
        "label": meta["label"],
        "provider": meta["provider"],
        "card_url": meta["card_url"],
        "description": f"External agent by {meta['provider']} – reached over the A2A protocol",
        "tools": [], "children": [], "callbacks": [],
    }


def _transfer_targets(agent: BaseAgent, parent: BaseAgent | None) -> list[str]:
    """Agents an LlmAgent may hand the conversation to with transfer_to_agent."""
    if not isinstance(agent, LlmAgent):
        return []
    targets = [sub.name for sub in agent.sub_agents]
    if parent is not None and isinstance(parent, LlmAgent):
        if not agent.disallow_transfer_to_parent:
            targets.append(parent.name)
        if not agent.disallow_transfer_to_peers:
            targets += [s.name for s in parent.sub_agents if s is not agent]
    return targets


def topology(agent: BaseAgent, parent: BaseAgent | None = None) -> dict:
    """The agent tree below *agent*: types, models, tools, edges, transfer targets, guards.

    children[].edge:
      "transfer"   sub-agent of an LlmAgent – gets the conversation via transfer_to_agent
      "sequential" / "parallel" / "loop"  step of a workflow agent
      "tool"       agent wrapped as AgentTool – called like a function, result returns
      "a2a"        external agent of another organisation, called over A2A
    """
    node = {
        "name": agent.name,
        "type": _agent_type(agent),
        "model": _model_name(agent),
        "description": agent.description,
        "output_key": getattr(agent, "output_key", None),
        "max_iterations": getattr(agent, "max_iterations", None),
        "transfers_to": _transfer_targets(agent, parent),
        "callbacks": _callbacks(agent),
        "tools": [],
        "children": [],
    }
    kind = _workflow_kind(agent)
    for i, sub in enumerate(agent.sub_agents, 1):
        node["children"].append({"edge": kind or "transfer", "order": i, "node": topology(sub, agent)})

    for tool in getattr(agent, "tools", None) or []:
        if isinstance(tool, AgentTool):
            node["children"].append({"edge": "tool", "node": topology(tool.agent, None)})
            continue
        name = getattr(tool, "__name__", None) or getattr(tool, "name", None) or type(tool).__name__
        if name in _EXTERNAL_TOOLS:
            node["tools"].append({"name": name, "note": "calls an external agent over A2A – gated by Settings › External agents"})
            node["children"].append({"edge": "a2a", "via": name, "node": _external_node(_EXTERNAL_TOOLS[name])})
            continue
        node["tools"].append({"name": name, "note": _TOOL_NOTES.get(name, "")})
    return node
