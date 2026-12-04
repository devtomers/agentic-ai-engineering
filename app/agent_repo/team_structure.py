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
    stack = [root]
    while stack:
        agent = stack.pop()
        stack.extend(agent.sub_agents)
        for tool in getattr(agent, "tools", None) or []:
            tool_name = getattr(tool, "__name__", None) or getattr(tool, "name", None)
            remote = _EXTERNAL_TOOLS.get(tool_name)
            if remote and remote not in found:
                found.append(remote)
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
