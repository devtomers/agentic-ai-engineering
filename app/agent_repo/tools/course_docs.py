"""Tool: search the course documents in the RAG Engine corpus."""

import asyncio

import structlog

from app.context.rag.rag_engine_handler import _rag, rag_engine_handler

logger = structlog.get_logger(__name__)

_TOP_K = 5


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


async def search_course_documents(query: str) -> dict:
    """Search the course documents (RAG corpus) for passages relevant to a query.

    Args:
        query: What to look for, e.g. "evaluation of agents" or "project deadline".

    Returns:
        A dict with "status" and, if found, "passages" (each with "source" and "text").
    """
    if not rag_engine_handler.available:
        return {"status": "unavailable", "message": "The course document store is not available."}
    try:
        passages = await asyncio.to_thread(_retrieve, query)
    except Exception as e:
        logger.warning("Course document search failed", error=str(e))
        return {"status": "error", "message": f"Search failed: {e}"}
    if not passages:
        return {
            "status": "no_results",
            "message": (
                "No matching passages. The corpus may be empty – documents can be added "
                "in the 'RAG Docs' panel of the Course Expert."
            ),
        }
    return {"status": "ok", "passages": passages}
