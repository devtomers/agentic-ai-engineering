"""Tools for the OKF knowledge base (``app/knowledge/okf``).

ADK has no built-in OKF support, so the bundle is reached with three plain function
tools – the agent explores it step by step instead of getting everything at once
(progressive context loading):

1. ``okf_search``  – find concepts by keyword: titles, types and descriptions only.
2. ``okf_read``    – open one concept: its text, sources, trust level, links and backlinks.
3. ``okf_browse``  – walk the bundle's directory indexes.
"""

from app.context.okf import get_bundle


def okf_search(query: str) -> dict:
    """Search the course knowledge base (OKF) for concepts matching a query.

    Returns titles and one-line descriptions only; open a concept with `okf_read`.

    Args:
        query: Keywords, e.g. "graph workflow", "memory bank", "exam".

    Returns:
        A dict with "status" and "results" (each with "id", "title", "type", "description", "tags").
    """
    bundle = get_bundle()
    if not bundle.concepts:
        return {"status": "unavailable", "message": "The knowledge base is empty."}
    results = bundle.search(query)
    if not results:
        return {
            "status": "no_results",
            "message": "No matching concept. Try other keywords or browse with okf_browse.",
        }
    return {"status": "ok", "results": results}


def okf_read(concept: str) -> dict:
    """Read one concept of the course knowledge base (OKF).

    Args:
        concept: The concept id from okf_search or okf_browse, e.g. "concepts/rag"
            (a path like "/concepts/rag.md" or the exact title also works).

    Returns:
        A dict with the concept's "body" (Markdown), "sources", "trust", "status",
        "links_to" and "linked_from" (related concepts you can read next).
    """
    bundle = get_bundle()
    found = bundle.find(concept)
    if found is None:
        return {"status": "not_found", "message": f"No concept '{concept}'. Use okf_search to find its id."}
    return {"status": "ok", **bundle.detail(found)}


def okf_browse(directory: str = "") -> dict:
    """List what the course knowledge base (OKF) contains in a directory.

    Args:
        directory: "" or "/" for the top level, or a directory such as "workflows".

    Returns:
        A dict with the directory's "index" text, its "subdirectories" and its
        "concepts" (id, title, type, description).
    """
    bundle = get_bundle()
    listing = bundle.listing(directory)
    if not listing["index"] and not listing["concepts"] and not listing["subdirectories"]:
        return {"status": "not_found", "message": f"No directory '{directory}'.", "top_level": bundle.listing("")["subdirectories"]}
    if listing["directory"] == "/":
        listing["bundle"] = {k: bundle.metadata.get(k) for k in ("title", "description", "okf_version") if bundle.metadata.get(k)}
    return {"status": "ok", **listing}


OKF_TOOLS = [okf_search, okf_read, okf_browse]
