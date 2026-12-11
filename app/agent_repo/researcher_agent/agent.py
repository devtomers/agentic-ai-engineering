"""Researcher agent – researches current information on the web, with sources."""

from google.adk.agents import LlmAgent
from google.adk.tools import preload_memory
from google.adk.tools.google_search_tool import GoogleSearchTool

from app.agent_repo.models import default_model
from app.agent_repo.team_controls import with_web_search_budget
from app.agent_repo.researcher_agent.prompt import RESEARCHER_INSTRUCTION, RESEARCHER_OKF_INSTRUCTION
from app.agent_repo.tools import okf_propose, okf_read, okf_search

DESCRIPTION = "Researches current information on the web (Google Search) and cites sources."


def create_researcher_agent(
    name: str = "researcher_agent", *, extra_instruction: str = "", extra_tools=(), **kwargs
) -> LlmAgent:
    """Create a researcher agent (one instance per parent)."""
    return LlmAgent(
        name=name,
        model=default_model(),
        description=DESCRIPTION,
        instruction=RESEARCHER_INSTRUCTION + extra_instruction,
        # bypass_multi_tools_limit: allows combining search with transfer/other tools.
        tools=[GoogleSearchTool(bypass_multi_tools_limit=True), *extra_tools],
        **with_web_search_budget(kwargs),  # hard limit on web searches per request
    )


# The standalone agent talks to you directly, so it reads the shared memory – and can save
# a research result to the knowledge base when you ask for it (okf_propose, needs your OK).
researcher_agent = create_researcher_agent(
    extra_instruction=RESEARCHER_OKF_INSTRUCTION,
    extra_tools=[preload_memory, okf_search, okf_read, okf_propose],
)
