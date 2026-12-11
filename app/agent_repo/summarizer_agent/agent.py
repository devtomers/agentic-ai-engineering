"""Summarizer agent – summarizes pasted texts and uploaded documents."""

from google.adk.agents import LlmAgent
from google.adk.tools import load_artifacts, preload_memory
from google.adk.tools.google_search_tool import GoogleSearchTool

from app.agent_repo.models import default_model
from app.agent_repo.summarizer_agent.prompt import SUMMARIZER_AGENT_INSTRUCTION
from app.agent_repo.team_controls import with_web_search_budget

DESCRIPTION = "Summarizes pasted texts and uploaded documents (PDF, Word, text, images)."


def create_summarizer_agent(
    name: str = "summarizer_agent", *, extra_instruction: str = "", extra_tools=(), **kwargs
) -> LlmAgent:
    """Create a summarizer agent (one instance per parent – ADK agents have one parent)."""
    return LlmAgent(
        name=name,
        model=default_model(),
        description=DESCRIPTION,
        instruction=SUMMARIZER_AGENT_INSTRUCTION + extra_instruction,
        tools=[
            # Uploaded files are stored as session artifacts by SaveFilesAsArtifactsPlugin;
            # load_artifacts lets the model re-read them in later turns.
            load_artifacts,
            # google_search is a Gemini built-in tool. bypass_multi_tools_limit lets ADK
            # combine it with other tools in the same agent.
            GoogleSearchTool(bypass_multi_tools_limit=True),
            *extra_tools,
        ],
        **with_web_search_budget(kwargs),  # hard limit on web searches per request
    )


# The standalone agent talks to you directly, so it reads the shared memory.
summarizer_agent = create_summarizer_agent(extra_tools=[preload_memory])
