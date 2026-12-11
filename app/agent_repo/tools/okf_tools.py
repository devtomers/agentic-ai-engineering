"""Tools for the OKF knowledge base (``app/knowledge/okf``).

ADK has no built-in OKF support, so the bundle is reached with four plain function
tools – the agent explores it step by step instead of getting everything at once
(progressive context loading):

1. ``okf_search``  – find concepts by keyword (optionally of one type): titles, types and
   descriptions only.
2. ``okf_read``    – open one concept: its text, sources, trust level, links and backlinks.
3. ``okf_browse``  – walk the bundle's directory indexes.
4. ``okf_propose`` – add a new concept or improve one (the knowledge base grows). Gated by
   🎛️ Settings › Knowledge base: off / ask me (default) / auto; written to the learned
   layer as *unverified* until the user reviews it.

Every concept has a type (``CONCEPT_TYPES``); the tool descriptions below explain them, so
the agent knows what a result holds before it opens it and can ask for one kind only.
"""

import asyncio
import re
from functools import lru_cache
from pathlib import Path

from google.adk.tools import ToolContext

from app import config
from app.agent_repo import team_controls as tc
from app.context.okf import OkfBundle, get_bundle
from app.context.okf.okf_handler import CONCEPT_TYPES, TYPES_TEXT, normalize_type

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


def okf_search(query: str, tool_context: ToolContext, concept_type: str = "") -> dict:
    """Search the course knowledge base (OKF) for concepts matching a query.

    Returns titles, types and one-line descriptions only; open a concept with `okf_read`.
    Every concept has a type that says what kind of knowledge it holds: {types}.
    Use concept_type when the question asks for one kind, e.g. "Comparison" for
    "X vs. Y" or "Playbook" for "how do I …".

    Args:
        query: Keywords, e.g. "graph workflow", "memory bank", "exam".
        concept_type: Optional – only concepts of this type (one of the types above).

    Returns:
        A dict with "status" and "results" (each with "id", "title", "type", "description", "tags").
    """
    bundle = _bundle(tool_context)
    if not bundle.concepts:
        return {"status": "unavailable", "message": "The knowledge base is empty."}
    wanted = normalize_type(concept_type)
    if concept_type and not wanted:
        return {"status": "invalid_type", "message": f"Unknown type '{concept_type}'. Types: {', '.join(CONCEPT_TYPES)}."}
    results = bundle.search(query, concept_type=wanted)
    if not results and wanted:
        others = bundle.search(query)
        if others:
            return {"status": "no_results_of_type",
                    "message": f"No {wanted} concept matches – these concepts of other types do:",
                    "results": others}
    if not results:
        return {
            "status": "no_results",
            "message": "No matching concept. Try other keywords or browse with okf_browse.",
        }
    return {"status": "ok", "results": results}


# The model reads the docstring as the tool description – give it the type list.
okf_search.__doc__ = (okf_search.__doc__ or "").replace("{types}", TYPES_TEXT)


def okf_read(concept: str, tool_context: ToolContext) -> dict:
    """Read one concept of the course knowledge base (OKF).

    Args:
        concept: The concept id from okf_search or okf_browse, e.g. "concepts/rag"
            (a path like "/concepts/rag.md" or the exact title also works).

    Returns:
        A dict with the concept's "body" (Markdown), "type" and "type_meaning" (what kind
        of knowledge it is), "sources", "trust", "status", "links_to" and "linked_from"
        (related concepts you can read next).
    """
    bundle = _bundle(tool_context)
    found = bundle.find(concept)
    if found is None:
        return {"status": "not_found", "message": f"No concept '{concept}'. Use okf_search to find its id."}
    detail = bundle.detail(found)
    return {"status": "ok", **detail, "type_meaning": CONCEPT_TYPES.get(normalize_type(detail.get("type")), "")}


def okf_browse(tool_context: ToolContext, directory: str = "") -> dict:
    """List what the course knowledge base (OKF) contains in a directory.

    Args:
        directory: "" or "/" for the top level, or a directory such as "workflows".

    Returns:
        A dict with the directory's "index" text, its "subdirectories" and its
        "concepts" (id, title, type, description). Types: see okf_search.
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


async def okf_propose(
    title: str,
    description: str,
    body: str,
    sources: list[str],
    tool_context: ToolContext,
    tags: list[str] | None = None,
    directory: str = "learned",
    update_of: str = "",
    concept_type: str = "Concept",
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
        concept_type: What kind of knowledge the body holds – one of the types listed
            in okf_search. Pick it by the shape of the body, not the topic.

    Returns:
        A dict with "status" (ok, awaiting_user_approval, rejected_by_user, okf_disabled, limit_reached, exists, ...) and a message.
    """
    from app.context.okf.okf_editor import propose_concept, slugify, validate_concept

    if tool_context.state.get(OKF_FIXTURE):
        # Evaluations work on a fixed test knowledge base – never write into the real one.
        return {"status": "okf_disabled", "message": "The knowledge base is read-only in this evaluation. Just answer."}
    parsed_sources = [_parse_source(s, i + 1) for i, s in enumerate(sources or []) if str(s).strip()]
    # Check everything that can fail BEFORE asking the user (no approval for a write that fails).
    invalid = validate_concept(title, description, body, parsed_sources)
    if invalid:
        return invalid
    bundle = await asyncio.to_thread(get_bundle)
    update = bool(update_of.strip())
    if update and bundle.find(update_of) is None:
        return {"status": "not_found", "message": f"No concept '{update_of}'. Leave update_of empty to add a new concept."}
    if not update:
        same = bundle.find(f"{(directory or 'learned').strip().strip('/').lower()}/{slugify(title)}")
        if same is not None and same.title.strip().lower() == title.strip().lower():
            return {"status": "exists", "message": f"'{same.id}' already exists. Read it with okf_read and pass update_of='{same.id}' to improve it."}
    target = bundle.find(update_of).id if update else f"{(directory or 'learned').strip('/')}/…"
    blocked = tc.check_okf_allowed(tool_context, title, target, update)
    if blocked:
        return blocked
    try:
        return await asyncio.to_thread(
            propose_concept,
            title=title,
            description=description,
            body=body,
            by=f"agent:{tool_context.agent_name}",
            directory=directory,
            concept_type=concept_type,
            tags=tags,
            sources=parsed_sources,
            update_of=update_of.strip() or None,
        )
    except Exception as e:  # storage error (disk, bucket) – report it, don't end the run
        return {"status": "error", "message": f"Could not save to the knowledge base ({e}). Just answer."}


OKF_TOOLS = [okf_search, okf_read, okf_browse]
"""Read-only tools: every agent that uses the knowledge base gets these."""
