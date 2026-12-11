"""Memory bank handler – wraps ADK VertexAiMemoryBankService for the application."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import structlog
from google.adk.events import Event
from google.adk.memory import VertexAiMemoryBankService
from google.adk.memory.base_memory_service import SearchMemoryResponse
from google.adk.memory.memory_entry import MemoryEntry
from google.adk.sessions import Session

from app import config
from app.context.agent_engine import get_agent_engine_id

logger = structlog.get_logger(__name__)


class SharedMemoryBankService(VertexAiMemoryBankService):
    """Memory Bank with ONE scope for all agents.

    ADK scopes memories by the app name, i.e. per agent (``tutor_agent_app``,
    ``study_team_app`` …), so agents would not know what another agent learned about
    you. This service replaces the app name with ``config.MEMORY_SCOPE``: every agent
    reads and writes the same memories of the user.
    """

    scope = config.MEMORY_SCOPE

    async def search_memory(self, *, app_name: str, user_id: str, query: str) -> SearchMemoryResponse:
        return await super().search_memory(app_name=self.scope, user_id=user_id, query=query)

    async def add_session_to_memory(self, session: Session) -> None:
        await super().add_session_to_memory(session.model_copy(update={"app_name": self.scope}))

    async def add_events_to_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        events: Sequence[Event],
        session_id: str | None = None,
        custom_metadata: Mapping[str, object] | None = None,
    ) -> None:
        await super().add_events_to_memory(
            app_name=self.scope, user_id=user_id, events=events,
            session_id=session_id, custom_metadata=custom_metadata,
        )

    async def add_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        memories: Sequence[MemoryEntry],
        custom_metadata: Mapping[str, object] | None = None,
    ) -> None:
        await super().add_memory(
            app_name=self.scope, user_id=user_id, memories=memories, custom_metadata=custom_metadata,
        )


class MemoryBankHandler:
    """Provides a configured Agent Platform Memory Bank service.

    Initialisation is best-effort: if the Agent Runtime cannot be
    created (e.g. region not supported), the handler logs a warning
    and ``service`` returns ``None``.
    """

    def __init__(self) -> None:
        self._service: VertexAiMemoryBankService | None = None
        try:
            agent_engine_id = get_agent_engine_id()
            self._service = SharedMemoryBankService(
                project=config.GOOGLE_CLOUD_PROJECT,
                location=config.MEMORY_BANK_LOCATION,
                agent_engine_id=agent_engine_id,
            )
            logger.info(
                "Shared memory scope", scope=config.MEMORY_SCOPE,
            )
            logger.info(
                "Memory bank service initialized",
                project=config.GOOGLE_CLOUD_PROJECT,
                location=config.MEMORY_BANK_LOCATION,
                agent_engine_id=agent_engine_id,
            )
        except Exception:
            logger.warning(
                "Memory bank unavailable – running without memory",
                exc_info=True,
            )

    @property
    def service(self) -> VertexAiMemoryBankService | None:
        """The underlying ADK memory bank service, or ``None`` if init failed."""
        return self._service


# ---------------------------------------------------------------------------
# Singleton – shared across all connections for the application lifetime.
# ---------------------------------------------------------------------------

memory_bank_handler = MemoryBankHandler()
