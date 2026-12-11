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
                "node"   a node of a graph-based ADK Workflow (node_type: LlmAgent,
                         FunctionNode, JoinNode, Workflow); the edges come from graph_edges()
  group       – for steps: the workflow agent it belongs to ({name, kind, max_iterations})
  aliases     – names of nested agents whose events count for this member
                (e.g. the steps inside a whole pipeline that is one member)

Specialists created at runtime (Level 4) are not part of the tree; the UI adds them live.
"""

from google.adk.agents import (
    BaseAgent,
    LlmAgent,
    LoopAgent,
    ParallelAgent,
    SequentialAgent,
)
from google.adk.tools import AgentTool

from app.agent_repo.external import EXTERNAL_AGENTS

_EXTERNAL_TOOLS = {meta["tool"]: agent_id for agent_id, meta in EXTERNAL_AGENTS.items()}

_WORKFLOW_KINDS = ((ParallelAgent, "parallel"), (LoopAgent, "loop"), (SequentialAgent, "sequential"))


def _workflow_kind(agent: BaseAgent) -> str | None:
    for cls, kind in _WORKFLOW_KINDS:
        if isinstance(agent, cls):
            return kind
    return None


# Dynamic workflows: an orchestrator node calls child nodes with ctx.run_node(); these
# calls are not graph edges, so the orchestrator's module registers its children here.
_DYNAMIC_CHILDREN: dict[str, list] = {}


def register_dynamic_children(orchestrator_name: str, children: list) -> None:
    """Declare which nodes a dynamic orchestrator node runs (for the UI and the topology)."""
    _DYNAMIC_CHILDREN[orchestrator_name] = list(children)


def _graph(agent):
    """The graph of an ADK 2 ``Workflow`` (nodes + edges), or None for other agents."""
    graph = getattr(agent, "graph", None)
    return graph if graph is not None and hasattr(graph, "edges") else None


def _graph_nodes(agent) -> list:
    """Nodes of a graph workflow, plus the children of its dynamic orchestrator nodes."""
    graph = _graph(agent)
    if not graph:
        return []
    nodes = [n for n in graph.nodes if n.name != "__START__"]
    for n in list(nodes):
        nodes += [c for c in _DYNAMIC_CHILDREN.get(n.name, []) if c not in nodes]
    return nodes


def _children(agent) -> list:
    """Sub-agents, or the nodes of a graph workflow."""
    return list(getattr(agent, "sub_agents", None) or []) + _graph_nodes(agent)


def _flow(agent) -> tuple[list[str], list[str], list[dict]]:
    """(entries, exits, edges) of a prebuilt workflow agent, derived from its tree.

    SequentialAgent chains its children, ParallelAgent runs them side by side (all are
    entries and exits), LoopAgent chains them and adds a back edge from the last child
    to the first ("repeat"). Any other agent is a single step.
    """
    kind = _workflow_kind(agent)
    if kind is None:
        return [agent.name], [agent.name], []
    parts = [_flow(sub) for sub in agent.sub_agents]
    if not parts:
        return [], [], []
    edges = [e for _, _, sub_edges in parts for e in sub_edges]
    if kind == "parallel":
        return [n for p in parts for n in p[0]], [n for p in parts for n in p[1]], edges
    for (_, exits, _), (entries, _, _) in zip(parts, parts[1:]):
        edges += [{"from": a, "to": b, "route": None} for a in exits for b in entries]
    if kind == "loop":
        rounds = getattr(agent, "max_iterations", None)
        label = f"repeat (max. {rounds})" if rounds else "repeat"
        edges += [{"from": a, "to": b, "route": label, "loop": True} for a in parts[-1][1] for b in parts[0][0]]
    return parts[0][0], parts[-1][1], edges


def graph_edges(agent) -> list[dict]:
    """Edges of a workflow: [{from, to, route}] ("START" for the entry).

    Graph-based ADK Workflows report their real graph (plus ctx.run_node children of
    dynamic orchestrator nodes); prebuilt workflow agents (Sequential / Parallel / Loop)
    get the edges their structure implies. Other agents have no edges.
    """
    graph = _graph(agent)
    if not graph:
        if _workflow_kind(agent) is None:
            return []
        entries, _, edges = _flow(agent)
        return [{"from": "START", "to": n, "route": None} for n in entries] + edges
    def name(n):
        return "START" if n.name == "__START__" else n.name
    edges: dict[tuple, dict] = {}
    for e in graph.edges:
        key = (name(e.from_node), name(e.to_node))
        routes = e.route if isinstance(e.route, list) else ([e.route] if e.route is not None else [])
        entry = edges.setdefault(key, {"from": key[0], "to": key[1], "route": []})
        entry["route"] += [str(r) for r in routes]
    result = [{**e, "route": ", ".join(e["route"]) or None} for e in edges.values()]
    for n in graph.nodes:
        for child in _DYNAMIC_CHILDREN.get(n.name, []):
            result.append({"from": n.name, "to": child.name, "route": None, "dynamic": True})
    return result


def _descendants(agent) -> list[str]:
    names: list[str] = []
    for sub in _children(agent):
        names.append(sub.name)
        names.extend(_descendants(sub))
    return names


def _member(agent: BaseAgent, role: str, group: dict | None = None) -> dict:
    return {
        "name": agent.name,
        "description": _node_description(agent),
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
        stack.extend(_children(agent))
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


def _uses_board(agent: BaseAgent) -> bool:
    names = {getattr(t, "__name__", None) or getattr(t, "name", None) for t in getattr(agent, "tools", None) or []}
    return bool(names & {"post_note", "read_board"})


def team_members(root: BaseAgent) -> list[dict]:
    """Return the members of the team rooted at *root* (plus external A2A agents it uses)."""
    if _graph(root):
        return [
            {**_member(n, "node"), "node_type": type(n).__name__} for n in _graph_nodes(root)
        ] + _remote_members(root)
    if not isinstance(root, LlmAgent):
        return _workflow_steps(root, None) + _remote_members(root)
    members = [{**_member(root, "lead"), "aliases": []}]
    members += [
        {
            **_member(sub, "member"),
            "transfers_to": _transfer_targets(sub, root),   # who it may hand over to
            "board": _uses_board(sub),                       # writes / reads the shared board
        }
        for sub in root.sub_agents
    ]
    members += [_member(tool.agent, "tool") for tool in root.tools if isinstance(tool, AgentTool)]
    return members + _remote_members(root)


# ── Topology: the full agent tree, for the 🗺 Topology view ──────────────

_TOOL_NOTES = {
    "google_search": "Google Search (built-in grounding)",
    "search_course_documents": "RAG over the course documents",
    "okf_search": "searches the OKF knowledge base (keywords)",
    "okf_read": "opens one OKF concept with its links",
    "okf_browse": "lists an OKF directory (index.md)",
    "okf_propose": "adds or updates an OKF concept (marked unverified until you check it)",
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


def _node_description(agent) -> str:
    """Description of an agent or graph node (function nodes: first docstring line)."""
    if getattr(agent, "description", None):
        return agent.description
    kind = type(agent).__name__
    if kind == "JoinNode":
        return "Waits for all incoming branches, then passes {node_name: output} on."
    func = getattr(agent, "_func", None) or getattr(agent, "func", None)
    doc = getattr(func, "__doc__", None) if callable(func) else None
    return (doc or "").strip().split("\n")[0]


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
    if not isinstance(agent, LlmAgent) or parent is None and not agent.sub_agents:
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
        "description": _node_description(agent),
        "output_key": getattr(agent, "output_key", None),
        "output_schema": getattr(getattr(agent, "output_schema", None), "__name__", None),
        "max_iterations": getattr(agent, "max_iterations", None),
        "transfers_to": _transfer_targets(agent, parent),
        "callbacks": _callbacks(agent),
        "tools": [],
        "children": [],
    }
    kind = _workflow_kind(agent)
    for i, sub in enumerate(getattr(agent, "sub_agents", None) or [], 1):
        node["children"].append({"edge": kind or "transfer", "order": i, "node": topology(sub, agent)})
    if _graph(agent):
        node["graph_edges"] = graph_edges(agent)
        dynamic = {c.name for kids in _DYNAMIC_CHILDREN.values() for c in kids}
        for i, sub in enumerate(n for n in _graph_nodes(agent) if n.name not in dynamic):
            node["children"].append({"edge": "graph", "order": i + 1, "node": topology(sub, None)})
    for i, child in enumerate(_DYNAMIC_CHILDREN.get(agent.name, []), 1):
        node["children"].append({"edge": "run_node", "order": i, "node": topology(child, None)})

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
