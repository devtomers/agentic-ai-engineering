"""Changing the OKF knowledge base at runtime: add / update concepts, review, remove.

All changes go to the learned layer (``okf_store``) – the seed files in the image
are never modified. Every change gets a line in the bundle's ``log.md`` (OKF §6),
and a written concept records who wrote it and when (``generated``). A new or
updated concept is *unverified* until a person reviews it (``verified`` with
``by: human:…``), which the 📖 Knowledge panel offers.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app import config
from app.context.okf.okf_handler import (
    PROPOSALS_DIR, _split_frontmatter, get_bundle, get_proposals, normalize_type, reload,
)
from app.context.okf.okf_store import get_store

_SLUG = re.compile(r"[^a-z0-9]+")
_DIR = re.compile(r"^[a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)*$")
LEARNED_DIR = "learned"
# The bundle starts empty – these are the directories concepts can be added to.
DIRECTORIES = ("concepts", "workflows", "course", "project", LEARNED_DIR)
MAX_BODY = 20_000


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def slugify(title: str) -> str:
    """ASCII slug: "Über Graphen" -> "uber-graphen" (accents dropped, not the letter)."""
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return _SLUG.sub("-", ascii_title.lower()).strip("-")[:60].strip("-") or "concept"


def _one_line(text: object) -> str:
    """Frontmatter values stay on one line (a "---" line inside a value would end the frontmatter)."""
    return " ".join(str(text).split())


def _render(meta: dict, body: str) -> str:
    front = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=1000).strip()
    return f"---\n{front}\n---\n{body.strip()}\n"


def _append_log(line: str) -> None:
    """Add a dated line to log.md (the learned copy replaces the seed log).

    Read fresh from the store, not from the cached bundle – another instance may have
    written to it a moment ago.
    """
    seed = Path(config.OKF_PATH) / "log.md"
    log = get_store().read("log.md") or (seed.read_text(encoding="utf-8") if seed.is_file() else "") or "# Directory Update Log\n"
    day = _now()[:10]
    if f"## {day}" not in log:
        log = log.rstrip() + f"\n\n## {day}\n"
    get_store().write("log.md", log.rstrip() + f"\n* {line}\n")


def _clean_sources(sources: list[dict] | None) -> list[dict]:
    return [
        {k: _one_line(v) for k, v in s.items() if k in ("id", "title", "resource") and v}
        for s in (sources or []) if isinstance(s, dict) and (s.get("resource") or s.get("title"))
    ]


def validate_concept(title: str, description: str, body: str, sources: list[dict] | None) -> dict | None:
    """The "invalid" result for a concept that cannot be written, or None if it is fine.

    No I/O – tools call it before asking the user, so nobody approves a write that fails.
    """
    if not _one_line(title) or not _one_line(description) or not (body or "").strip():
        return {"status": "invalid", "message": "title, description and body are required."}
    if len(body.strip()) > MAX_BODY:
        return {"status": "invalid", "message": f"The body is too long (max. {MAX_BODY} characters) – keep concepts short."}
    if not _clean_sources(sources):
        return {"status": "invalid", "message": "Give at least one source (title and/or resource: URL, document name or concept id)."}
    return None


def propose_concept(
    *,
    title: str,
    description: str,
    body: str,
    by: str,
    directory: str = LEARNED_DIR,
    concept_type: str = "",
    tags: list[str] | None = None,
    sources: list[dict] | None = None,
    update_of: str | None = None,
    pending: bool = False,
    origin_note: str = "",
) -> dict:
    """Write a new concept, or a new version of ``update_of``. Returns the result for the agent.

    ``pending``: only a suggestion – stored in ``_proposals/`` until you accept it
    (knowledge curator in "suggest" mode). ``origin_note``: where the knowledge came from
    (shown with the suggestion, e.g. "course documents").
    """
    invalid = validate_concept(title, description, body, sources)
    if invalid:
        return invalid
    bundle = reload()  # fresh state – the cache may be OKF_REFRESH_SECONDS old
    title, description, body = _one_line(title), _one_line(description), body.strip()
    clean_sources = _clean_sources(sources)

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
        if directory not in DIRECTORIES and directory not in bundle.directories():
            directory = LEARNED_DIR
        base = f"{directory}/{slugify(title)}"
        taken = set(bundle.concepts) | {p[:-3] for p in get_proposals()}
        same = next((c for c in bundle.concepts.values() if c.id == base and c.title.strip().lower() == title.lower()), None)
        if same is not None:
            return {"status": "exists", "message": f"'{base}' already exists. Read it with okf_read and pass update_of='{base}' to improve it."}
        if base + ".md" in get_proposals() and pending:
            return {"status": "exists", "message": f"There is already a suggestion for '{base}'."}
        # A different concept whose title gives the same slug gets its own id (-2, -3 …).
        concept_id, n = base, 2
        while concept_id in taken:
            concept_id, n = f"{base}-{n}", n + 1
        meta = {}
        action = "Added"

    meta.update({
        # A valid new type wins; an update without one keeps the old type.
        "type": normalize_type(concept_type) or normalize_type(meta.get("type")) or "Concept",
        "title": title,
        "description": description,
        "tags": [_one_line(t).lower() for t in (tags or meta.get("tags") or []) if str(t).strip()][:8],
        "sources": clean_sources,
        "generated": {"by": by, "at": _now(), **({"from": _one_line(origin_note)} if origin_note else {}),
                      **({"update_of": concept_id} if pending and update_of else {})},
    })
    if pending:
        if concept_id + ".md" in get_proposals():
            return {"status": "exists", "message": f"There is already a suggestion for '{concept_id}'."}
        get_store().write(PROPOSALS_DIR + concept_id + ".md", _render(meta, body))
        reload()
        return {"status": "ok", "action": "suggested", "id": concept_id, "update": bool(update_of), "title": title,
                "message": f"Suggested '{concept_id}' – waiting for the user to accept it in 📖 Knowledge."}
    get_store().write(concept_id + ".md", _render(meta, body))
    _append_log(f"**{action}** [{title}](/{concept_id}.md) by `{by}` – unverified, waiting for a review.")
    reload()
    return {"status": "ok", "action": action.lower(), "id": concept_id, "trust": "unverified", "title": title,
            "message": f"{action} '{concept_id}' in the knowledge base. It is unverified until the user reviews it in 📖 Knowledge."}


def verify_concept(concept_id: str, by: str | None = None) -> dict:
    """Mark a concept as reviewed by a person (adds a current ``verified`` event)."""
    bundle = get_bundle()
    concept = bundle.find(concept_id)
    if concept is None:
        return {"status": "not_found"}
    path = concept.id + ".md"
    meta, body = _split_frontmatter(get_store().read(path) or bundle.files[path])  # fresh, not cached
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


# ── Suggestions of the knowledge curator ────────────────────────────────


def list_proposals() -> list[dict]:
    """Pending suggestions, newest first: id, title, description, body, sources, who and why."""
    bundle = get_bundle()
    items = []
    for path, text in get_proposals().items():
        meta, body = _split_frontmatter(text)
        meta = meta or {}
        concept_id = path[:-3]
        generated = meta.get("generated") or {}
        items.append({
            "id": concept_id,
            "title": str(meta.get("title") or concept_id),
            "description": str(meta.get("description") or ""),
            "type": str(meta.get("type") or "Concept"),
            "tags": [str(t) for t in meta.get("tags") or []],
            "sources": meta.get("sources") or [],
            "body": body,
            "by": str(generated.get("by") or ""),
            "at": str(generated.get("at") or ""),
            "from": str(generated.get("from") or ""),
            "update": concept_id in bundle.concepts,
        })
    items.sort(key=lambda x: x["at"], reverse=True)
    return items


def accept_proposal(concept_id: str) -> dict:
    """Move a suggestion into the knowledge base (as an unverified, learned concept)."""
    concept_id = concept_id.strip().strip("/")
    path = concept_id + ".md"
    store = get_store()
    text = store.read(PROPOSALS_DIR + path)  # fresh – another instance may have handled it already
    if text is None:
        reload()
        return {"status": "not_found"}
    meta, _ = _split_frontmatter(text)
    title = str((meta or {}).get("title") or concept_id)
    is_update = bool(((meta or {}).get("generated") or {}).get("update_of"))
    exists = concept_id in reload().concepts
    if exists and not is_update:
        return {"status": "exists", "id": concept_id,
                "message": f"'{concept_id}' was added in the meantime. Open it, or reject this suggestion."}
    action = "Updated" if exists else "Added"
    store.write(path, text)
    store.delete(PROPOSALS_DIR + path)
    by = str(((meta or {}).get("generated") or {}).get("by") or "curator")
    _append_log(f"**{action}** [{title}](/{path}) – suggested by `{by}`, accepted by you; unverified until reviewed.")
    reload()
    return {"status": "ok", "id": concept_id, "action": action.lower(), "title": title}


def reject_proposal(concept_id: str) -> dict:
    """Discard a suggestion."""
    concept_id = concept_id.strip().strip("/")
    deleted = get_store().delete(PROPOSALS_DIR + concept_id + ".md")
    reload()
    return {"status": "ok", "id": concept_id, "action": "rejected"} if deleted else {"status": "not_found"}


_counter_lock = threading.Lock()


def _counter_path(day: str | None = None) -> str:
    return f"_curator/{day or _now()[:10]}.count"  # not .md: never part of the bundle


def curator_writes_today() -> int:
    """How many concepts and suggestions the curator wrote today (UTC day) – for the daily
    limit. A counter in the store, so rejecting or removing does not free the quota and all
    instances share it."""
    try:
        return int((get_store().read(_counter_path()) or "0").strip() or 0)
    except (ValueError, OSError):
        return 0


def count_curator_write() -> int:
    """Count one curator write (call after it was stored); returns today's total."""
    with _counter_lock:
        total = curator_writes_today() + 1
        get_store().write(_counter_path(), str(total))
        return total
