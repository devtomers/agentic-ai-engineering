"""Tool: search the course documents in the RAG Engine corpus."""

import asyncio

import structlog
from google.adk.tools import ToolContext

from app import config
from app.agent_repo.team_controls import count_one, count_used
from app.context.rag.rag_engine_handler import _rag, corpus_gone, rag_engine_handler

logger = structlog.get_logger(__name__)

_TOP_K = 5
_RETRY_DELAYS = (0.5, 1.5)  # RAG Engine answers 500 now and then (e.g. right after it was switched on)


def _is_server_error(e: Exception) -> bool:
    code = getattr(e, "code", None) or getattr(e, "status_code", None)
    return isinstance(code, int) and code >= 500


def _retrieve(query: str) -> list[dict]:
    response = _rag().retrieve_contexts(
        vertex_rag_store={"rag_resources": [{"rag_corpus": rag_engine_handler.corpus_name}]},
        query={"text": query, "rag_retrieval_config": {"top_k": _TOP_K}},
    )
    contexts = response.contexts.contexts if response.contexts else None
    return [
        {
            "source": c.source_display_name or c.source_uri or "unknown",
            "text": c.text or "",
        }
        for c in contexts or []
    ]


async def search_course_documents(query: str, tool_context: ToolContext) -> dict:
    """Search the course documents (RAG corpus) for passages relevant to a query.

    Each search returns the 5 best passages. You have a small budget of searches per
    question ("searches_left"): if the passages do not answer the question, the documents
    most likely do not cover it – say so instead of rephrasing the same query.

    Args:
        query: What to look for, e.g. "evaluation of agents" or "project deadline".

    Returns:
        A dict with "status", "searches_left" and, if found, "passages" (each with "source" and "text").
    """
    # Budget per agent and request (counted like the team limits, so it survives
    # nested agent calls and approvals in between).
    counter = f"doc_searches:{tool_context.agent_name}"
    used = count_used(tool_context, counter)
    if used >= config.RAG_MAX_SEARCHES:
        return {
            "status": "limit_reached",
            "message": (
                f"You have already searched the course documents {used} times for this request. "
                "Do not search again: answer with what you found, and say clearly that the course "
                "documents do not cover the rest."
            ),
        }
    count_one(tool_context, counter)
    left = config.RAG_MAX_SEARCHES - used - 1
    if not await asyncio.to_thread(lambda: rag_engine_handler.available):
        return {"status": "unavailable", "message": "The course document store is not available."}
    try:
        for delay in (*_RETRY_DELAYS, None):
            try:
                passages = await asyncio.to_thread(_retrieve, query)
                break
            except Exception as e:
                if delay is None or not _is_server_error(e):
                    raise
                logger.info("Course document search: server error, retrying", error=str(e)[:120], delay=delay)
                await asyncio.sleep(delay)
    except Exception as e:
        logger.warning("Course document search failed", error=str(e))
        if corpus_gone(e):
            rag_engine_handler.forget()
        return {"status": "error", "message": f"Search failed: {e}"}
    if not passages:
        return {
            "status": "no_results",
            "searches_left": left,
            "message": (
                "No matching passages. The corpus may be empty – documents can be added "
                "in the 🗂️ RAG Docs panel."
            ),
        }
    return {"status": "ok", "searches_left": left, "passages": passages}
