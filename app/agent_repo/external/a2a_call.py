"""Run a remote A2A agent as a tool call and tell real answers from failures.

``RemoteA2aAgent`` catches its own errors (timeout, HTTP error, agent card not
reachable, task failed) and only emits an event with ``error_message``. ``AgentTool``
then returns that text as if it were the answer. ``call_remote`` turns it back into
a failure, so the calling agent does not present an error as an evaluation.
"""

from google.adk.agents import BaseAgent
from google.adk.tools import AgentTool, ToolContext

# Error texts of RemoteA2aAgent / AgentTool (google.adk.a2a.agent._remote_a2a_agent)
_FAILURE_PREFIXES = (
    "Failed to initialize remote A2A agent",
    "A2A request failed",
    "Remote A2A task failed",
    "Failed to process A2A response",
    "Unknown A2A response type",
    "Error: agent ",
)


class RemoteCallFailed(Exception):
    """The remote agent did not deliver an answer."""


async def call_remote(agent: BaseAgent, request: str, tool_context: ToolContext):
    """The remote agent's answer; raises ``RemoteCallFailed`` if there is none."""
    result = await AgentTool(agent).run_async(args={"request": request}, tool_context=tool_context)
    if not result:
        raise RemoteCallFailed("no answer")
    if isinstance(result, str) and result.lstrip().startswith(_FAILURE_PREFIXES):
        raise RemoteCallFailed(result.strip()[:300])
    return result
