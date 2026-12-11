"""App factory for agent management and orchestration."""

from google.adk.agents import BaseAgent
from google.adk.apps.app import App
from google.adk.plugins.save_files_as_artifacts_plugin import SaveFilesAsArtifactsPlugin

from app.agent_repo import get_agent
from app.agent_repo.agent_registry import writes_memory
from app.context.memory.memory_plugin import MemoryWriterPlugin
from app.context.okf.okf_curator import OkfCuratorPlugin
from app.handlers.progress_plugin import ProgressPlugin


def create_agent_app(agent: BaseAgent) -> App:
    """Create an ADK App wrapping the given agent.

    Agents you talk to directly also save each request to the shared memory. Every app
    hands outside knowledge to the knowledge curator (OKF, runs in the background).
    """
    plugins = [SaveFilesAsArtifactsPlugin(), ProgressPlugin(), OkfCuratorPlugin()]
    if writes_memory(agent):
        plugins.append(MemoryWriterPlugin())
    return App(name=f"{agent.name}_app", root_agent=agent, plugins=plugins)


def app_name_for(agent_id: str) -> str:
    """ADK app name of a registered agent (sessions, artifacts and memory are stored under it).

    It comes from the root agent's *name*, which can differ from the registry id
    (e.g. ``orchestrator_agent`` → ``orchestrator_app``).
    """
    return f"{get_agent(agent_id).name}_app"
