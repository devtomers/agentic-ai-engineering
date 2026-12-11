"""Course expert agent – answers from the course knowledge base (OKF) and the course documents (RAG Engine)."""

from google.adk.agents import LlmAgent
from google.adk.tools import preload_memory

from app.agent_repo.course_expert_agent.prompt import COURSE_EXPERT_INSTRUCTION, COURSE_EXPERT_OKF_INSTRUCTION
from app.agent_repo.models import default_model
from app.agent_repo.tools import OKF_TOOLS, okf_propose, search_course_documents

DESCRIPTION = "Answers questions only from the course knowledge base (OKF) and the course documents (RAG), with citations."


def create_course_expert_agent(
    name: str = "course_expert_agent", *, extra_instruction: str = "", extra_tools=(), **kwargs
) -> LlmAgent:
    """Create a course expert agent (one instance per parent)."""
    return LlmAgent(
        name=name,
        model=default_model(),
        description=DESCRIPTION,
        instruction=COURSE_EXPERT_INSTRUCTION + extra_instruction,
        tools=[*OKF_TOOLS, search_course_documents, *extra_tools],
        **kwargs,
    )


# The standalone agent talks to you directly, so it reads the shared memory – and adds a
# concept to the knowledge base when you ask for it (okf_propose; 🎛️ Settings › Knowledge
# base decides whether it asks you first). Everything else the knowledge curator learns.
course_expert_agent = create_course_expert_agent(
    extra_instruction=COURSE_EXPERT_OKF_INSTRUCTION,
    extra_tools=[preload_memory, okf_propose],
)
