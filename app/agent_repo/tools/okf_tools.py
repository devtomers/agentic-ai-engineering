"""Tools for the OKF knowledge base (``app/knowledge/okf``).

ADK has no built-in OKF support, so the bundle is reached with three plain function
tools – the agent explores it step by step instead of getting everything at once
(progressive context loading):

1. ``okf_search``  – find concepts by keyword: titles, types and descriptions only.
2. ``okf_read``    – open one concept: its text, sources, trust level, links and backlinks.
3. ``okf_browse``  – walk the bundle's directory indexes.
4. ``okf_propose`` – add a new concept or improve one (the knowledge base grows). Gated by
   🎛️ Settings › Knowledge base: off / ask me (default) / auto; written to the learned
   layer as *unverified* until the user reviews it.
"""

import re
from functools import lru_cache
from pathlib import Path

from google.adk.tools import ToolContext

from app import config
from app.agent_repo import team_controls as tc
from app.context.okf import OkfBundle, get_bundle

# Evaluations can pin a fixed test knowledge base: session state "okf_fixture" = <name>
# loads evals/<name>/okf/ instead of the live bundle (only from inside EVALS_PATH).
OKF_FIXTURE = "okf_fixture"


@lru_cache(maxsize=8)
def _fixture_bundle(name: str) -> OkfBundle | None:
    if not re.fullmatch(r"[a-z0-9_]+", name):
        return None
    root = (Path(config.EVALS_PATH) / name / "okf").resolve()
    if root.parent.parent != Path(config.EVALS_PATH).resolve() or not root.is_dir():
        return None
    return OkfBundle(root)


def _bundle(tool_context: ToolContext | None) -> OkfBundle:
    name = tool_context.state.get(OKF_FIXTURE) if tool_context is not None else None
    return (_fixture_bundle(str(name)) if name else None) or get_bundle()


def okf_search(query: str, tool_context: ToolContext) -> dict:
    """Search the course knowledge base (OKF) for concepts matching a query.

    Returns titles and one-line descriptions only; open a concept with `okf_read`.

    Args:
        query: Keywords, e.g. "graph workflow", "memory bank", "exam".

    Returns:
        A dict with "status" and "results" (each with "id", "title", "type", "description", "tags").
    """
    bundle = _bundle(tool_context)
    if not bundle.concepts:
        return {"status": "unavailable", "message": "The knowledge base is empty."}
    results = bundle.search(query)
    if not results:
        return {
            "status": "no_results",
            "message": "No matching concept. Try other keywords or browse with okf_browse.",
        }
    return {"status": "ok", "results": results}


def okf_read(concept: str, tool_context: ToolContext) -> dict:
    """Read one concept of the course knowledge base (OKF).

    Args:
        concept: The concept id from okf_search or okf_browse, e.g. "concepts/rag"
            (a path like "/concepts/rag.md" or the exact title also works).

    Returns:
        A dict with the concept's "body" (Markdown), "sources", "trust", "status",
        "links_to" and "linked_from" (related concepts you can read next).
    """
    bundle = _bundle(tool_context)
    found = bundle.find(concept)
    if found is None:
        return {"status": "not_found", "message": f"No concept '{concept}'. Use okf_search to find its id."}
    return {"status": "ok", **bundle.detail(found)}


def okf_browse(tool_context: ToolContext, directory: str = "") -> dict:
    """List what the course knowledge base (OKF) contains in a directory.

    Args:
        directory: "" or "/" for the top level, or a directory such as "workflows".

    Returns:
        A dict with the directory's "index" text, its "subdirectories" and its
        "concepts" (id, title, type, description).
    """
    bundle = _bundle(tool_context)
    listing = bundle.listing(directory)
    if not listing["index"] and not listing["concepts"] and not listing["subdirectories"]:
        return {"status": "not_found", "message": f"No directory '{directory}'.", "top_level": bundle.listing("")["subdirectories"]}
    if listing["directory"] == "/":
        listing["bundle"] = {k: bundle.metadata.get(k) for k in ("title", "description", "okf_version") if bundle.metadata.get(k)}
    return {"status": "ok", **listing}


def _parse_source(text: str, index: int) -> dict:
    """"Title | resource" or just a resource (URL, document name, concept id)."""
    title, _, resource = text.partition("|")
    title, resource = title.strip(), resource.strip()
    if not resource:
        title, resource = "", title
    return {"id": f"s{index}", "title": title or resource, "resource": resource}


def okf_propose(
    title: str,
    description: str,
    body: str,
    sources: list[str],
    tool_context: ToolContext,
    tags: list[str] | None = None,
    directory: str = "learned",
    update_of: str = "",
) -> dict:
    """Add a new concept to the course knowledge base (OKF), or improve an existing one.

    Use it only for lasting, reusable knowledge the knowledge base does not have yet
    (a definition, a comparison, a fact from the course documents or a reliable web
    source) – never for personal information about the user. Search first; if a
    concept on the topic exists, read it and pass its id as update_of with the full
    improved body. Depending on the user's settings this asks the user first.

    Args:
        title: Short title, e.g. "Prompt caching".
        description: One sentence: what the concept explains.
        body: The concept in Markdown (about 80–300 words). Link related concepts like
            [RAG](/concepts/rag.md).
        sources: Where the facts come from, each "Title | URL or document name or concept id".
        tags: A few lowercase keywords.
        directory: For new concepts: "learned" (default) or an existing directory such as "concepts".
        update_of: Id of an existing concept to replace with an improved version (e.g. "concepts/rag").

    Returns:
        A dict with "status" (ok, awaiting_user_approval, rejected_by_user, disabled, exists, ...) and a message.
    """
    bundle = get_bundle()
    update = bool(update_of.strip())
    if update and bundle.find(update_of) is None:
        return {"status": "not_found", "message": f"No concept '{update_of}'. Leave update_of empty to add a new concept."}
    target = bundle.find(update_of).id if update else f"{(directory or 'learned').strip('/')}/…"
    blocked = tc.check_okf_allowed(tool_context, title, target, update)
    if blocked:
        return blocked
    from app.context.okf.okf_editor import propose_concept

    return propose_concept(
        title=title,
        description=description,
        body=body,
        by=f"agent:{tool_context.agent_name}",
        directory=directory,
        tags=tags,
        sources=[_parse_source(s, i + 1) for i, s in enumerate(sources or []) if str(s).strip()],
        update_of=update_of.strip() or None,
    )


OKF_TOOLS = [okf_search, okf_read, okf_browse]
"""Read-only tools: every agent that uses the knowledge base gets these."""
