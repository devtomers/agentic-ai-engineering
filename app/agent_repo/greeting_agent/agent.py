"""Greeting agent – welcomes students and helps them get started."""

from google.adk.agents import LlmAgent
from google.adk.tools import preload_memory

from app.agent_repo.greeting_agent.prompt import GREETING_AGENT_INSTRUCTION
from app.agent_repo.models import default_model
from app.agent_repo.tools import OKF_TOOLS, search_course_documents

greeting_agent = LlmAgent(
    name="greeting_agent",
    model=default_model(),
    description="Teaching assistant: welcomes students, helps with setup and answers from the course knowledge base and documents.",
    instruction=GREETING_AGENT_INSTRUCTION,
    # preload_memory: what the shared memory knows about the user (name, level, topics …)
    tools=[preload_memory, *OKF_TOOLS, search_course_documents],
)
