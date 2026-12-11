"""Course expert agent – answers from the course documents (RAG Engine)."""

from google.adk.agents import LlmAgent
from google.adk.tools import preload_memory

from app.agent_repo.course_expert_agent.prompt import COURSE_EXPERT_INSTRUCTION
from app.agent_repo.models import default_model
from app.agent_repo.tools import search_course_documents

DESCRIPTION = "Answers questions only from the indexed course documents (RAG), with citations."


def create_course_expert_agent(
    name: str = "course_expert_agent", *, extra_instruction: str = "", extra_tools=(), **kwargs
) -> LlmAgent:
    """Create a course expert agent (one instance per parent)."""
    return LlmAgent(
        name=name,
        model=default_model(),
        description=DESCRIPTION,
        instruction=COURSE_EXPERT_INSTRUCTION + extra_instruction,
        tools=[search_course_documents, *extra_tools],
        **kwargs,
    )


# The standalone agent talks to you directly, so it reads the shared memory.
course_expert_agent = create_course_expert_agent(extra_tools=[preload_memory])
