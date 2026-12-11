"""Progress plugin – tells the UI the moment an agent *starts*.

The team panel learns what an agent does from its events: tool calls, handoffs,
answers. An agent that only uses Gemini's built-in ``google_search`` produces no
event until its final answer – the search runs inside the model call, on Google's
side. In the Report Writer, for example, the web research runs in parallel with
the course research from the first second, but looked idle until it was done.

``before_agent_callback`` fires for every agent when it starts (also inside a
``ParallelAgent``, a ``LoopAgent`` iteration, an ``AgentTool`` call or a graph
node). The plugin puts a ``team`` message (and, for web search agents, a chat
status line) into the queue of the request that is running; the handler merges
that queue with the ADK events (``AgentTeamHandler._stream``).
"""

import contextvars
from asyncio import Queue

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.plugins.base_plugin import BasePlugin

# The queue of the request being streamed; copied into the tasks ADK starts for it.
progress_queue: contextvars.ContextVar[Queue | None] = contextvars.ContextVar("progress_queue", default=None)


def _uses_web_search(agent: BaseAgent) -> bool:
    return isinstance(agent, LlmAgent) and any(getattr(tool, "name", None) == "google_search" for tool in agent.tools)


def _label(name: str) -> str:
    return name.replace("_", " ").title()


class ProgressPlugin(BasePlugin):
    """Reports agent starts to the UI (no effect on the run itself)."""

    def __init__(self) -> None:
        super().__init__(name="progress")

    async def before_agent_callback(self, *, agent: BaseAgent, callback_context: CallbackContext):
        queue = progress_queue.get()
        if queue is None:  # not streamed to a browser (e.g. MCP)
            return None
        web = _uses_web_search(agent)
        detail = "searches the web (Google Search)" if web else "starts"
        queue.put_nowait({"type": "team", "state": "working", "agent": agent.name, "detail": detail})
        if web:
            queue.put_nowait({
                "type": "activity",
                "author": agent.name,
                "content": f"🔎 {_label(agent.name)} searches the web (Google Search)",
            })
        return None
