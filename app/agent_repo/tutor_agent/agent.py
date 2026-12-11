"""Tutor agent – quizzes the student and remembers their progress (Memory Bank)."""

from google.adk.agents import LlmAgent
from google.adk.tools import load_artifacts, preload_memory

from app.agent_repo.models import default_model
from app.agent_repo.tools import OKF_TOOLS, search_course_documents
from app.agent_repo.tutor_agent.prompt import TUTOR_INSTRUCTION

DESCRIPTION = "Quizzes the student on a topic or document and remembers their learning progress."


def create_tutor_agent(
    name: str = "tutor_agent", *, extra_instruction: str = "", extra_tools=(), **kwargs
) -> LlmAgent:
    """Create a tutor agent (one instance per parent)."""
    return LlmAgent(
        name=name,
        model=default_model(),
        description=DESCRIPTION,
        instruction=TUTOR_INSTRUCTION + extra_instruction,
        # preload_memory injects relevant memories into every request. Saving to memory is
        # done for the whole app by MemoryWriterPlugin (agent_team_app.py).
        tools=[preload_memory, *OKF_TOOLS, search_course_documents, load_artifacts, *extra_tools],
        **kwargs,
    )


tutor_agent = create_tutor_agent()
