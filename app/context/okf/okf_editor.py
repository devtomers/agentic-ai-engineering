"""Changing the OKF knowledge base at runtime: add / update concepts, review, remove.

All changes go to the learned layer (``okf_store``) – the seed files in the image
are never modified. Every change gets a line in the bundle's ``log.md`` (OKF §6),
and a written concept records who wrote it and when (``generated``). A new or
updated concept is *unverified* until a person reviews it (``verified`` with
``by: human:…``), which the 📖 Knowledge panel offers.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

import yaml

from app import config
from app.context.okf.okf_handler import _split_frontmatter, get_bundle, reload
from app.context.okf.okf_store import get_store

_SLUG = re.compile(r"[^a-z0-9]+")
_DIR = re.compile(r"^[a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)*$")
LEARNED_DIR = "learned"
MAX_BODY = 20_000
CONCEPT_TYPES = ("Concept", "Reference", "Comparison", "How-to", "Course Info")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def slugify(title: str) -> str:
    return _SLUG.sub("-", title.lower()).strip("-")[:60] or "concept"


def _render(meta: dict, body: str) -> str:
    front = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=1000).strip()
    return f"---\n{front}\n---\n{body.strip()}\n"


def _append_log(line: str) -> None:
    """Add a dated line to log.md (the learned copy replaces the seed log)."""
    log = get_bundle().log or "# Directory Update Log\n"
    day = _now()[:10]
    if f"## {day}" not in log:
        log = log.rstrip() + f"\n\n## {day}\n"
    get_store().write("log.md", log.rstrip() + f"\n* {line}\n")


def propose_concept(
    *,
    title: str,
    description: str,
    body: str,
    by: str,
    directory: str = LEARNED_DIR,
    concept_type: str = "Concept",
    tags: list[str] | None = None,
    sources: list[dict] | None = None,
    update_of: str | None = None,
) -> dict:
    """Write a new concept, or a new version of ``update_of``. Returns the result for the agent."""
    bundle = get_bundle()
    title, description, body = title.strip(), description.strip(), body.strip()
    if not title or not description or not body:
        return {"status": "invalid", "message": "title, description and body are required."}
    if len(body) > MAX_BODY:
        return {"status": "invalid", "message": f"The body is too long (max. {MAX_BODY} characters) – keep concepts short."}
    clean_sources = [
        {k: str(v) for k, v in s.items() if k in ("id", "title", "resource") and v}
        for s in (sources or []) if isinstance(s, dict) and (s.get("resource") or s.get("title"))
    ]
    if not clean_sources:
        return {"status": "invalid", "message": "Give at least one source (title and/or resource: URL, document name or concept id)."}

    if update_of:
        existing = bundle.find(update_of)
        if existing is None:
            return {"status": "not_found", "message": f"No concept '{update_of}' to update. Leave update_of empty to add a new one."}
        concept_id, meta = existing.id, dict(existing.meta)
        meta.pop("verified", None)  # a new version has to be reviewed again
        action = "Updated"
    else:
        directory = (directory or LEARNED_DIR).strip().strip("/").lower()
        if not _DIR.match(directory) or ".." in directory:
            return {"status": "invalid", "message": f"Invalid directory '{directory}'."}
        if directory not in bundle.directories() and directory != LEARNED_DIR:
            directory = LEARNED_DIR
        concept_id = f"{directory}/{slugify(title)}"
        if concept_id in bundle.concepts:
            return {"status": "exists", "message": f"'{concept_id}' already exists. Read it with okf_read and pass update_of='{concept_id}' to improve it."}
        meta = {}
        action = "Added"

    meta.update({
        "type": concept_type if concept_type in CONCEPT_TYPES else str(meta.get("type") or "Concept"),
        "title": title,
        "description": description,
        "tags": [str(t).strip().lower() for t in (tags or meta.get("tags") or []) if str(t).strip()][:8],
        "sources": clean_sources,
        "generated": {"by": by, "at": _now()},
    })
    get_store().write(concept_id + ".md", _render(meta, body))
    _append_log(f"**{action}** [{title}](/{concept_id}.md) by `{by}` – unverified, waiting for a review.")
    reload()
    return {"status": "ok", "action": action.lower(), "id": concept_id, "trust": "unverified",
            "message": f"{action} '{concept_id}' in the knowledge base. It is unverified until the user reviews it in 📖 Knowledge."}


def verify_concept(concept_id: str, by: str | None = None) -> dict:
    """Mark a concept as reviewed by a person (adds a current ``verified`` event)."""
    bundle = get_bundle()
    concept = bundle.find(concept_id)
    if concept is None:
        return {"status": "not_found"}
    meta, body = _split_frontmatter(bundle.files[concept.id + ".md"])
    meta = dict(meta or concept.meta)
    reviewer = by or f"human:{config.USER_ID}"
    events = meta.get("verified")
    events = events if isinstance(events, list) else ([events] if isinstance(events, dict) else [])
    events.append({"by": reviewer, "at": _now()})
    meta["verified"] = events
    get_store().write(concept.id + ".md", _render(meta, body))
    _append_log(f"**Reviewed** [{concept.title}](/{concept.id}.md) by `{reviewer}`.")
    reload()
    return {"status": "ok", "id": concept.id, "trust": "human-reviewed"}


def remove_concept(concept_id: str) -> dict:
    """Delete a learned concept, or revert a changed seed concept to its original."""
    bundle = get_bundle()
    concept = bundle.find(concept_id)
    if concept is None:
        return {"status": "not_found"}
    path = concept.id + ".md"
    if path not in bundle.learned_paths:
        return {"status": "invalid", "message": "Concepts that ship with the app can't be removed – only learned ones, changes and reviews."}
    origin = bundle.origin(concept.id)
    action = {"learned": "removed", "changed": "reverted", "seed": "review_withdrawn"}[origin]
    get_store().delete(path)
    label = {"removed": "Removed", "reverted": "Reverted to the original", "review_withdrawn": "Review withdrawn"}[action]
    _append_log(f"**{label}** {concept.title} (`{concept.id}`).")
    reload()
    return {"status": "ok", "id": concept.id, "action": action}
