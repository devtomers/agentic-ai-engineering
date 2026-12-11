"""Writes what the user tells an agent to the shared memory (Memory Bank).

Runs after every request (``after_run_callback``) of the apps that may write memory
(registry flag ``memory_write``): the agents and teams you talk to directly. Workflow
pipelines and external A2A agents do not write.

Only the events of this request are sent, as one *stream* per conversation (the
session id), so Memory Bank sees each message once and extracts facts (preferences,
level, weak topics …) in the background – the answer is not delayed.
"""

import structlog
from google.adk.agents.invocation_context import InvocationContext
from google.adk.plugins.base_plugin import BasePlugin

logger = structlog.get_logger(__name__)


class MemoryWriterPlugin(BasePlugin):
    def __init__(self) -> None:
        super().__init__(name="memory_writer")

    async def after_run_callback(self, *, invocation_context: InvocationContext) -> None:
        memory = invocation_context.memory_service
        session = invocation_context.session
        if memory is None or session is None:
            return
        events = [e for e in session.events if e.invocation_id == invocation_context.invocation_id]
        if not events:
            return
        try:
            await memory.add_events_to_memory(
                app_name=session.app_name,
                user_id=session.user_id,
                events=events,
                session_id=session.id,
                custom_metadata={"stream_id": session.id},
            )
        except Exception as e:  # memory is optional – never break the answer
            logger.info("Not saved to memory", reason=str(e))
