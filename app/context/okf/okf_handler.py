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
embeddings and costs nothing. It is read once and cached; ``reload()`` rereads it.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

import structlog
import yaml

from app import config

logger = structlog.get_logger(__name__)

RESERVED = {"index.md", "log.md"}
_LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_WORD = re.compile(r"[\w-]+", re.UNICODE)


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
        if lines[i].strip() == "---":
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
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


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

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.concepts: dict[str, Concept] = {}
        self.indexes: dict[str, str] = {}  # directory ("" = root) -> body of its index.md
        self.metadata: dict = {}
        self.log: str = ""
        self._load()

    # ── Loading ──────────────────────────────────────────────────────────

    def _load(self) -> None:
        if not self.root.is_dir():
            logger.warning("OKF bundle not found", path=str(self.root))
            return
        for path in sorted(self.root.rglob("*.md")):
            rel = path.relative_to(self.root).as_posix()
            if any(part.startswith(".") for part in rel.split("/")):
                continue
            text = path.read_text(encoding="utf-8")
            directory = posixpath.dirname(rel)
            if path.name == "index.md":
                meta, body = _split_frontmatter(text)
                if directory == "" and meta:
                    self.metadata = meta
                self.indexes[directory] = body if meta is not None else text
                continue
            if path.name == "log.md":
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
        logger.info("OKF bundle loaded", path=str(self.root), concepts=len(self.concepts))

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

    def search(self, query: str, limit: int = 6) -> list[dict]:
        """Keyword search: title and tags weigh most, then description, then body text."""
        terms = [t for t in _WORD.findall(query.lower()) if len(t) > 1]
        if not terms:
            return []
        results = []
        for c in self.concepts.values():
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
        return [{**c.summary(), "score": round(s, 1)} for s, c in results[:limit]]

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
            "directories": self.directories(),
            "concepts": [
                {
                    **c.summary(),
                    "directory": c.directory,
                    "status": str(c.meta.get("status") or "stable"),
                    "trust": trust_tier(c.meta),
                    "freshness": freshness(c.meta),
                    "links": c.links,
                }
                for c in self.concepts.values()
            ],
            "log": self.log,
        }


_bundle: OkfBundle | None = None


def get_bundle() -> OkfBundle:
    """The app's knowledge bundle (read once)."""
    global _bundle
    if _bundle is None:
        _bundle = OkfBundle(config.OKF_PATH)
    return _bundle


def reload() -> OkfBundle:
    """Read the bundle again (after its files changed)."""
    global _bundle
    _bundle = OkfBundle(config.OKF_PATH)
    return _bundle
