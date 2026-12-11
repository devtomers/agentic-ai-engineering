"""Agent registry – maps agent_id to agent instances and display metadata.

To add a new agent:
  1. Create a new sub-package under agent_repo/
  2. Import the agent here
  3. Add an entry to AGENT_REGISTRY

Agent levels (how dynamic the collaboration is):
  1 fixed workflow · 2 dynamic routing · 3 dynamic planning ·
  4 dynamic team building · 5 self-organizing team
"""

from google.adk.agents import BaseAgent

from app.agent_repo.course_expert_agent import course_expert_agent
from app.agent_repo.deep_research import deep_research
from app.agent_repo.fact_checker_agent import fact_checker_agent
from app.agent_repo.greeting_agent import greeting_agent
from app.agent_repo.intros import INTROS
from app.agent_repo.orchestrator_agent import orchestrator_agent
from app.agent_repo.peer_team import peer_team
from app.agent_repo.report_agent import report_agent
from app.agent_repo.report_graph import report_graph
from app.agent_repo.researcher_agent import researcher_agent
from app.agent_repo.study_team import study_team
from app.agent_repo.summarizer_agent import summarizer_agent
from app.agent_repo.summary_team import summary_team
from app.agent_repo.team_structure import graph_edges, team_members
from app.agent_repo.tutor_agent import tutor_agent

# Optional UI capability flags an entry may set to True.
_UI_FLAGS = ("has_upload", "has_artifacts", "has_rag")


AGENT_REGISTRY: dict[str, dict] = {
    # ── Single agents ────────────────────────────────────────────────────
    "greeting_agent": {
        "memory_write": True,
        "agent": greeting_agent,
        "label": "Welcome",
        "description": "Welcomes you, helps with the setup and answers from the course documents.",
        "icon": "👋",
    },
    "summarizer_agent": {
        "memory_write": True,
        "agent": summarizer_agent,
        "label": "Summarizer",
        "description": "Summarizes texts and uploaded documents.",
        "icon": "📝",
        "has_upload": True,
        "has_artifacts": True,
    },
    "researcher_agent": {
        "memory_write": True,
        "team_controls": ["okf"],
        "agent": researcher_agent,
        "label": "Researcher",
        "description": "Researches current information on the web, with sources.",
        "icon": "🔎",
    },
    "course_expert_agent": {
        "memory_write": True,
        "team_controls": ["okf"],
        "agent": course_expert_agent,
        "label": "Course Expert",
        "description": "Answers only from the course documents (RAG).",
        "icon": "📚",
        "has_rag": True,
    },
    "tutor_agent": {
        "memory_write": True,
        "agent": tutor_agent,
        "label": "Tutor",
        "description": "Quizzes you and remembers your learning progress.",
        "icon": "🧑‍🏫",
        "has_upload": True,
    },
    # ── External agents (A2A) ────────────────────────────────────────────
    "fact_checker_agent": {
        "agent": fact_checker_agent,
        "label": "KARP Fact-Checker",
        "description": "External agent via A2A: GPT, Gemini, Grok and Claude check a claim.",
        "icon": "🌐",
        "external": True,
        "team_controls": ["external"],
    },
    # ── Multi-agent systems ──────────────────────────────────────────────
    "report_agent": {
        "agent": report_agent,
        "label": "Report Writer",
        "description": "Level 1 · fixed workflow: parallel research → write ⇄ review → PDF.",
        "icon": "📄",
        "level": 1,
        "has_artifacts": True,
    },
    "report_graph": {
        "agent": report_graph,
        "label": "Report Graph",
        "description": "Level 1 · graph-based workflow: parallel research → JoinNode → write ⇄ review (conditional route) → PDF.",
        "icon": "🕸️",
        "level": 1,
        "has_artifacts": True,
    },
    "summary_team": {
        "agent": summary_team,
        "label": "Summarize + Evaluate",
        "description": "Level 1 · fixed workflow + own A2A agent: Summarizer → external Summary Critic evaluates the summary.",
        "icon": "🧪",
        "level": 1,
        "has_upload": True,
        "has_artifacts": True,
        "team_controls": ["external"],
    },
    "deep_research": {
        "agent": deep_research,
        "label": "Deep Research",
        "description": "Level 3 · dynamic workflow: code decides at runtime – plan → parallel web + course research → gap-check loop → synthesis.",
        "icon": "🧬",
        "level": 3,
    },
    "study_team": {
        "memory_write": True,
        "agent": study_team,
        "label": "Study Team",
        "description": "Level 2 · dynamic routing: a coordinator hands you to the right expert.",
        "icon": "🎓",
        "level": 2,
        "has_upload": True,
        "has_artifacts": True,
        "team_controls": ["external"],
    },
    "orchestrator_agent": {
        "memory_write": True,
        "agent": orchestrator_agent,
        "label": "Orchestrator",
        "description": "Level 3+4 · plans, delegates in parallel and can create new specialists.",
        "icon": "🧠",
        "level": 4,
        "has_upload": True,
        "has_artifacts": True,
        "team_controls": ["worker_calls", "spawn", "external"],
    },
    "peer_team": {
        "memory_write": True,
        "agent": peer_team,
        "label": "Peer Team",
        "description": "Level 5 · self-organizing: peers decide among themselves who continues.",
        "icon": "🤝",
        "level": 5,
        "has_upload": True,
        "has_artifacts": True,
        "team_controls": ["handoff", "external"],
    },
}


def writes_memory(agent: BaseAgent) -> bool:
    """Does this root agent save the conversation to the shared memory (``memory_write``)?"""
    return any(e["agent"] is agent and e.get("memory_write") for e in AGENT_REGISTRY.values())


def get_agent(agent_id: str) -> BaseAgent:
    """Look up an agent by ID. Raises KeyError if not found."""
    entry = AGENT_REGISTRY[agent_id]
    return entry["agent"]


def list_agents() -> list[dict]:
    """Return metadata for all registered agents (for the UI).

    Optional fields: ``memory_write`` (saves to the shared memory), the flags ``has_upload``, ``has_artifacts`` and
    ``has_rag`` (show the upload button / panels), ``level`` (1-5) and
    ``team_controls`` (which controls the Team panel shows), ``external`` (talks to an
    external A2A agent) and, for teams and external agents, ``members``
    (see ``team_structure.team_members``) for the live team overview.
    """
    agents = []
    for agent_id, meta in AGENT_REGISTRY.items():
        entry = {
            "id": agent_id,
            "label": meta["label"],
            "description": meta["description"],
            "icon": meta["icon"],
            "intro": INTROS.get(agent_id, ""),   # fixed text, shown without an LLM call
            **{flag: True for flag in _UI_FLAGS if meta.get(flag)},
        }
        entry["memory_write"] = bool(meta.get("memory_write"))  # saves to the shared memory
        for key in ("level", "team_controls", "external"):
            if key in meta:
                entry[key] = meta[key]
        if "level" in meta or meta.get("external"):
            entry["members"] = team_members(meta["agent"])
            edges = graph_edges(meta["agent"])
            if edges:
                entry["graph"] = edges
        agents.append(entry)
    return agents
