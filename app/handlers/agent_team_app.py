"""App factory for agent management and orchestration."""

from google.adk.agents import BaseAgent
from google.adk.apps.app import App
from google.adk.plugins.save_files_as_artifacts_plugin import SaveFilesAsArtifactsPlugin

from app.agent_repo import get_agent


def create_agent_app(agent: BaseAgent) -> App:
    """Create an ADK App wrapping the given agent."""
    return App(
        name=f"{agent.name}_app",
        root_agent=agent,
        plugins=[SaveFilesAsArtifactsPlugin()],
    )


def app_name_for(agent_id: str) -> str:
    """ADK app name of a registered agent (sessions, artifacts and memory are stored under it).

    It comes from the root agent's *name*, which can differ from the registry id
    (e.g. ``orchestrator_agent`` → ``orchestrator_app``).
    """
    return f"{get_agent(agent_id).name}_app"
