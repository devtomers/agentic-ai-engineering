"""OKF handler – reads a knowledge bundle in the Open Knowledge Format (v0.3).

An OKF bundle is a directory tree of Markdown files. Every ``.md`` file with YAML
frontmatter and a non-empty ``type`` is a *concept*; its id is its path without
``.md`` (``concepts/rag``). ``index.md`` (directory listing, bundle metadata) and
``log.md`` (change history) are reserved. Concepts link to each other with normal
Markdown links; ``/x.md`` resolves from the bundle root, anything else from the
file's directory.

Spec: https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md

The bundle is plain files inside the app (``OKF_PATH``, default
``app/knowledge/okf``), so it works the same locally and on Cloud Run, needs no
embeddings and costs nothing. On top of it lies the *learned* layer
(``okf_store``): concepts the agents add after your approval and your reviews.
A learned file with the same path replaces the seed file. The merged bundle is
cached; ``get_bundle()`` rereads it when the learned layer changed (checked at most
every ``OKF_REFRESH_SECONDS``), so all Cloud Run instances see new concepts.
"""

from __future__ import annotations

import posixpath
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import unquote

import structlog
import yaml

from app import config

logger = structlog.get_logger(__name__)

RESERVED = {"index.md", "log.md"}
_LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_WORD = re.compile(r"[\w-]+", re.UNICODE)

# Kind of knowledge a concept holds (frontmatter "type"). OKF leaves the values to the
# bundle; this is the app's list – the agents get it in the tool descriptions, the curator
# in its rules, the UI as tooltips. One place, so everyone means the same thing.
CONCEPT_TYPES: dict[str, str] = {
    "Concept": "what something is and how it works (default)",
    "Workflow Pattern": "how agents are wired together – sequence, parallel, loop, graph, routing, teams",
    "Comparison": "two or more things side by side – differences, when to use which",
    "Playbook": "steps to do something – set up, run, deploy, fix",
    "Reference": "facts to look up – lists, settings, limits, versions",
    "Course Info": "course organisation – dates, tasks, exam",
}
TYPES_TEXT = "; ".join(f'"{name}" = {meaning}' for name, meaning in CONCEPT_TYPES.items())
_TYPE_ALIASES = {"howto": "Playbook", "guide": "Playbook", "workflow": "Workflow Pattern", "pattern": "Workflow Pattern",
                 "course": "Course Info", "comparisons": "Comparison", "vs": "Comparison"}


def normalize_type(value: object) -> str:
    """The canonical type name for *value* ("how to", "workflow pattern" …), or "" if unknown."""
    key = re.sub(r"[^a-z]", "", str(value or "").lower())
    exact = next((t for t in CONCEPT_TYPES if re.sub(r"[^a-z]", "", t.lower()) == key), "")
    return exact or _TYPE_ALIASES.get(key, "")


@dataclass
class Concept:
    id: str  # path in the bundle without .md, e.g. "concepts/rag"
    meta: dict
    body: str
    links: list[str] = field(default_factory=list)  # ids of linked concepts (in the bundle)
    backlinks: list[str] = field(default_factory=list)

    @property
    def title(self) -> str:
        return str(self.meta.get("title") or self.id.rsplit("/", 1)[-1].replace("-", " ").capitalize())

    @property
    def directory(self) -> str:
        return self.id.rsplit("/", 1)[0] if "/" in self.id else ""

    def summary(self) -> dict:
        """The short form: what an index or a search result shows."""
        return {
            "id": self.id,
            "title": self.title,
            "type": str(self.meta.get("type")),
            "description": str(self.meta.get("description") or ""),
            "tags": [str(t) for t in self.meta.get("tags") or []],
        }


def _split_frontmatter(text: str) -> tuple[dict | None, str]:
    """``(frontmatter, body)``; frontmatter is None if the file has none (or it is invalid)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    for i in range(1, len(lines)):
        if lines[i].rstrip() == "---":  # unindented only – YAML continuation lines may hold "  ---"
            try:
                meta = yaml.safe_load("\n".join(lines[1:i])) or {}
            except yaml.YAMLError:
                return None, text
            return (meta if isinstance(meta, dict) else None), "\n".join(lines[i + 1:]).lstrip("\n")
    return None, text


def _as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _parse_time(value) -> datetime | None:
    """A timezone-aware datetime (UTC if none is given); YAML may hand over a date or datetime."""
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day)
    if not isinstance(value, datetime):
        try:
            value = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def trust_tier(meta: dict) -> str:
    """unverified / machine-confirmed / human-reviewed, from the *current* ``verified`` events (§5.3)."""
    generated_at = _parse_time((meta.get("generated") or {}).get("at")) if isinstance(meta.get("generated"), dict) else None
    current = []
    for event in _as_list(meta.get("verified")):
        if not isinstance(event, dict) or not event.get("by") or not event.get("at"):
            continue
        at = _parse_time(event["at"])
        if at and (generated_at is None or at >= generated_at):
            current.append(str(event["by"]))
    if any(by.startswith("human:") for by in current):
        return "human-reviewed"
    return "machine-confirmed" if current else "unverified"


def freshness(meta: dict) -> str:
    """fresh / stale / malformed, from ``stale_after`` (§5.5)."""
    value = meta.get("stale_after")
    if value in (None, ""):
        return "fresh"
    at = _parse_time(value)
    if at is None:
        return "malformed"
    return "stale" if datetime.now(timezone.utc) >= at else "fresh"


class OkfBundle:
    """One OKF bundle: its concepts, link graph, indexes and bundle metadata."""

    def __init__(self, root: str | Path, learned: dict[str, str] | None = None) -> None:
        self.root = Path(root)
        self.concepts: dict[str, Concept] = {}
        self.indexes: dict[str, str] = {}  # directory ("" = root) -> body of its index.md
        self.metadata: dict = {}
        self.log: str = ""
        self.files: dict[str, str] = {}      # merged: path -> text (seed, replaced by learned)
        self.seed_paths: set[str] = set()
        self.seed_files: dict[str, str] = {}
        self.learned_paths: set[str] = set()
        self._load(learned or {})

    # ── Loading ──────────────────────────────────────────────────────────

    def origin(self, concept_id: str) -> str:
        """seed (as shipped, perhaps reviewed) · learned (added at runtime) · changed (seed content replaced)."""
        path = concept_id + ".md"
        if path not in self.learned_paths:
            return "seed"
        if path not in self.seed_paths:
            return "learned"
        # Only a review (verified) added? Then it is still the seed content.
        def content(text: str):
            meta, body = _split_frontmatter(text)
            meta = {k: v for k, v in (meta or {}).items() if k != "verified"}
            return meta, body.strip()
        return "seed" if content(self.files[path]) == content(self.seed_files[path]) else "changed"

    def _load(self, learned: dict[str, str]) -> None:
        if self.root.is_dir():
            for path in sorted(self.root.rglob("*.md")):
                rel = path.relative_to(self.root).as_posix()
                self.files[rel] = self.seed_files[rel] = path.read_text(encoding="utf-8")
                self.seed_paths.add(rel)
        else:
            logger.warning("OKF bundle not found", path=str(self.root))
        for rel, text in learned.items():
            self.files[rel] = text
            self.learned_paths.add(rel)
        for rel in sorted(self.files):
            if any(part.startswith(".") for part in rel.split("/")):
                continue
            text = self.files[rel]
            name = posixpath.basename(rel)
            directory = posixpath.dirname(rel)
            if name == "index.md":
                meta, body = _split_frontmatter(text)
                if directory == "" and meta:
                    self.metadata = meta
                self.indexes[directory] = body if meta is not None else text
                continue
            if name == "log.md":
                if directory == "":
                    self.log = text
                continue
            meta, body = _split_frontmatter(text)
            if not meta or not str(meta.get("type") or "").strip():
                continue  # not a concept (e.g. a README) – skipped, as the spec says
            self.concepts[rel[:-3]] = Concept(id=rel[:-3], meta=meta, body=body)
        for concept in self.concepts.values():
            targets = [m.group(2) for m in _LINK.finditer(concept.body)]
            if concept.meta.get("superseded_by"):
                targets.append(str(concept.meta["superseded_by"]))
            for target in targets:
                target_id = self.resolve(target, concept.id)
                if target_id and target_id != concept.id and target_id not in concept.links:
                    concept.links.append(target_id)
        for concept in self.concepts.values():
            for target_id in concept.links:
                self.concepts[target_id].backlinks.append(concept.id)
        logger.info("OKF bundle loaded", path=str(self.root), concepts=len(self.concepts), learned=len(self.learned_paths))

    def resolve(self, target: str, from_id: str = "") -> str | None:
        """The concept id a link target points to, or None (external, asset, broken link)."""
        target = unquote(target.split("#", 1)[0].strip())
        if not target or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            return None  # empty or an absolute URL
        base = "" if target.startswith("/") else posixpath.dirname(from_id)
        path = posixpath.normpath(posixpath.join(base, target.lstrip("/")))
        if path.startswith("..") or not path.endswith(".md"):
            return None
        return path[:-3] if path[:-3] in self.concepts else None

    # ── Queries ──────────────────────────────────────────────────────────

    def find(self, concept: str) -> Concept | None:
        """A concept by id, path (with or without ``/`` and ``.md``) or exact title."""
        key = concept.strip().lstrip("/").removesuffix(".md")
        if key in self.concepts:
            return self.concepts[key]
        lowered = concept.strip().lower()
        return next((c for c in self.concepts.values() if c.title.lower() == lowered), None)

    def directories(self) -> list[str]:
        dirs = {c.directory for c in self.concepts.values()} | set(self.indexes)
        return sorted(dirs)

    def listing(self, directory: str = "") -> dict:
        """What is in *directory*: its index.md text, subdirectories and concepts (progressive disclosure)."""
        directory = directory.strip().strip("/")
        subdirs = sorted({
            d for d in self.directories()
            if d and posixpath.dirname(d) == directory and d != directory
        })
        return {
            "directory": "/" + directory if directory else "/",
            "index": self.indexes.get(directory, ""),
            "subdirectories": ["/" + d + "/" for d in subdirs],
            "concepts": [c.summary() for c in self.concepts.values() if c.directory == directory],
        }

    def search(self, query: str, limit: int = 6, concept_type: str = "") -> list[dict]:
        """Keyword search: title and tags weigh most, then description, then body text.

        *concept_type* (one of ``CONCEPT_TYPES``) keeps only concepts of that type.
        """
        terms = [t for t in _WORD.findall(query.lower()) if len(t) > 1]
        if not terms:
            return []
        wanted = normalize_type(concept_type)
        results = []
        for c in self.concepts.values():
            if wanted and normalize_type(c.meta.get("type")) != wanted:
                continue
            title = c.title.lower()
            tags = " ".join(str(t) for t in c.meta.get("tags") or []).lower()
            description = str(c.meta.get("description") or "").lower()
            body = c.body.lower()
            score = 0.0
            for term in terms:
                score += 5 * (term in title) + 4 * (term in tags) + 3 * (term in description)
                score += min(body.count(term), 5) * 0.5
                score += 2 * (term in c.id.lower())
            if score:
                results.append((score, c))
        results.sort(key=lambda r: -r[0])
        return [{**c.summary(), "trust": trust_tier(c.meta), "origin": self.origin(c.id), "score": round(s, 1)}
                for s, c in results[:limit]]

    def detail(self, concept: Concept) -> dict:
        """The full concept: metadata, body, links and backlinks, trust and freshness."""
        meta = concept.meta
        return {
            **concept.summary(),
            "resource": meta.get("resource"),
            "status": str(meta.get("status") or "stable"),
            "superseded_by": self.resolve(str(meta["superseded_by"]), concept.id) if meta.get("superseded_by") else None,
            "trust": trust_tier(meta),
            "freshness": freshness(meta),
            "origin": self.origin(concept.id),
            "learned_copy": concept.id + ".md" in self.learned_paths,
            "generated": meta.get("generated"),
            "verified": _as_list(meta.get("verified")),
            "sources": [s for s in _as_list(meta.get("sources")) if isinstance(s, dict)],
            "body": concept.body,
            "links_to": [self.concepts[i].summary() for i in concept.links],
            "linked_from": [self.concepts[i].summary() for i in concept.backlinks],
        }

    def graph(self) -> dict:
        """All concepts (short form plus trust, status, links) and bundle metadata – for the UI."""
        return {
            "title": str(self.metadata.get("title") or "Knowledge base"),
            "description": str(self.metadata.get("description") or ""),
            "okf_version": str(self.metadata.get("okf_version") or ""),
            "license": self.metadata.get("license"),
            "path": str(self.root),
            "learned_store": _learned_store_name(),
            "directories": self.directories(),
            "types": CONCEPT_TYPES,
            "concepts": [
                {
                    **c.summary(),
                    "directory": c.directory,
                    "status": str(c.meta.get("status") or "stable"),
                    "trust": trust_tier(c.meta),
                    "freshness": freshness(c.meta),
                    "origin": self.origin(c.id),
                    "learned_copy": c.id + ".md" in self.learned_paths,
                    "links": c.links,
                }
                for c in self.concepts.values()
            ],
            "log": self.log,
        }


_bundle: OkfBundle | None = None
_checked_at = 0.0
_fingerprint: tuple = ()


def _learned_store_name() -> str:
    from app.context.okf.okf_store import get_store
    return get_store().describe()


PROPOSALS_DIR = "_proposals/"
_proposals: dict[str, str] = {}


def _read_bundle() -> OkfBundle:
    global _fingerprint, _checked_at
    from app.context.okf.okf_store import get_store
    store = get_store()
    global _proposals
    try:
        # Fingerprint first: a write that lands in between is then seen as a change next time.
        fingerprint = store.fingerprint()
        files = store.files()
        _fingerprint = fingerprint
    except Exception as e:
        logger.warning("OKF learned layer could not be read", error=str(e))
        _checked_at = time.monotonic()
        if _bundle is not None:   # keep the last good state instead of losing the learned layer
            return _bundle
        files = {}                # first read: the seed bundle still works without it
    _checked_at = time.monotonic()
    # Suggestions of the knowledge curator wait in _proposals/ – not part of the bundle
    # (agents don't see them) until you accept them in 📖 Knowledge.
    _proposals = {p[len(PROPOSALS_DIR):]: t for p, t in files.items() if p.startswith(PROPOSALS_DIR)}
    learned = {p: t for p, t in files.items() if not p.startswith(PROPOSALS_DIR)}
    return OkfBundle(config.OKF_PATH, learned)


def get_proposals() -> dict[str, str]:
    """Pending suggestions of the knowledge curator: path (``<concept id>.md``) -> file text."""
    get_bundle()
    return dict(_proposals)


def get_bundle() -> OkfBundle:
    """The app's knowledge bundle: seed + learned layer, reread when the learned layer changed."""
    global _bundle, _checked_at
    if _bundle is None:
        _bundle = _read_bundle()
    elif time.monotonic() - _checked_at > config.OKF_REFRESH_SECONDS:
        from app.context.okf.okf_store import get_store
        _checked_at = time.monotonic()
        try:
            changed = get_store().fingerprint() != _fingerprint
        except Exception:
            changed = False
        if changed:
            _bundle = _read_bundle()
    return _bundle


def reload() -> OkfBundle:
    """Read the bundle again (after its files changed)."""
    global _bundle
    _bundle = _read_bundle()
    return _bundle
