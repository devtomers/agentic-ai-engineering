"""Agent repository – central registry of all available agents."""

from .agent_registry import AGENT_REGISTRY, get_agent, list_agents
from .greeting_agent import greeting_agent
from .summarizer_agent import summarizer_agent

__all__ = [
	"AGENT_REGISTRY",
	"get_agent",
	"greeting_agent",
	"list_agents",
	"summarizer_agent",
]
