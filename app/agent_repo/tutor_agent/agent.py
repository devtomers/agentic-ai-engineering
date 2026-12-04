"""Tutor agent – quizzes the student and remembers their progress (Memory Bank)."""

import structlog
from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.tools import load_artifacts, preload_memory

from app.agent_repo.models import default_model
from app.agent_repo.tools import search_course_documents
from app.agent_repo.tutor_agent.prompt import TUTOR_INSTRUCTION

logger = structlog.get_logger(__name__)

DESCRIPTION = "Quizzes the student on a topic or document and remembers their learning progress."


async def save_progress_to_memory(callback_context: CallbackContext) -> None:
    """After each turn, let Memory Bank extract facts (e.g. weak topics) from the session."""
    try:
        await callback_context.add_session_to_memory()
    except Exception as e:  # Memory Bank is optional (e.g. not available locally)
        logger.info("Tutor progress not saved to memory", reason=str(e))


def create_tutor_agent(
    name: str = "tutor_agent", *, extra_instruction: str = "", extra_tools=(), **kwargs
) -> LlmAgent:
    """Create a tutor agent (one instance per parent)."""
    return LlmAgent(
        name=name,
        model=default_model(),
        description=DESCRIPTION,
        instruction=TUTOR_INSTRUCTION + extra_instruction,
        # preload_memory injects relevant memories into every request.
        tools=[preload_memory, search_course_documents, load_artifacts, *extra_tools],
        after_agent_callback=save_progress_to_memory,
        **kwargs,
    )


tutor_agent = create_tutor_agent()
