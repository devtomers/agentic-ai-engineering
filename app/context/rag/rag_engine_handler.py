"""RAG engine handler – manages an Agent Platform RAG corpus for document retrieval.

Auto-provisions a RAG corpus on first use if ``RAG_CORPUS`` is not set.

Documents get into the corpus without manual steps:
  - ``add_document``: a file added in the UI is stored in ``gs://<bucket>/rag/`` and
    uploaded straight into the corpus (``rag.upload_file``) – searchable right away.
  - ``sync_bucket``: files in ``gs://<bucket>/rag/`` that the corpus does not have yet are
    uploaded too (at startup and on demand), so dropping files there is enough.
Both use direct upload instead of a GCS import, which needs no bucket-ownership lookup
via the Cloud Resource Manager API. ``import_files`` (any gs:// path) is still available.

Uses the ``agentplatform`` client (``client.rag``), which replaces the
deprecated ``vertexai.preview.rag`` module.
"""

from __future__ import annotations

import asyncio
import os
import tempfile
import threading
import time
from functools import cache
from pathlib import PurePosixPath

import agentplatform
import structlog
from agentplatform import types
from google.genai import types as genai_types

from app import config

logger = structlog.get_logger(__name__)

_DISPLAY_NAME = "agentic-ai-engineering-rag"
RAG_PREFIX = "rag/"  # folder in GOOGLE_CLOUD_STORAGE_BUCKET whose files belong in the corpus
SUPPORTED = {".pdf", ".docx", ".pptx", ".txt", ".md", ".markdown", ".html", ".htm", ".json", ".csv"}
MAX_BYTES = 25 * 1024 * 1024


def _transformation() -> types.RagFileTransformationConfig:
    """How documents are split before embedding (same for upload and import)."""
    return types.RagFileTransformationConfig(
        rag_file_chunking_config=types.RagFileChunkingConfig(
            fixed_length_chunking=types.RagFileChunkingConfigFixedLengthChunking(
                chunk_size=1024,
                chunk_overlap=200,
            ),
        ),
    )


@cache
def _bucket():
    from google.cloud import storage

    return storage.Client(project=config.GOOGLE_CLOUD_PROJECT).bucket(config.GOOGLE_CLOUD_STORAGE_BUCKET)


@cache
def _rag():
    """Return the RAG API module bound to ``GOOGLE_CLOUD_LOCATION`` (RAG Engine is regional)."""
    client = agentplatform.Client(
        project=config.GOOGLE_CLOUD_PROJECT,
        location=config.GOOGLE_CLOUD_LOCATION,
    )
    return client.rag


def _get_or_create_corpus() -> str | None:
    """Return the RAG corpus resource name, creating one if needed.

    Returns ``None`` if corpus creation fails.
    """
    if config.RAG_CORPUS:
        logger.info("Using configured RAG corpus", rag_corpus=config.RAG_CORPUS)
        return config.RAG_CORPUS

    if not config.USE_ENTERPRISE:
        logger.info("RAG disabled (GOOGLE_GENAI_USE_ENTERPRISE=FALSE)")
        return None

    try:
        rag = _rag()
        # Look for an existing corpus with our display name (paginated).
        found = []
        page_token = None
        while True:
            page = rag.list_corpora(config=types.ListRagCorporaConfig(page_token=page_token))
            found += [c for c in page.rag_corpora or [] if c.display_name == _DISPLAY_NAME]
            page_token = page.next_page_token
            if not page_token:
                break
        if found:  # several (e.g. created at the same time by two instances): always the oldest
            corpus = min(found, key=lambda c: (str(c.create_time or ""), c.name))
            logger.info("Found existing RAG corpus", corpus_name=corpus.name, display_name=corpus.display_name)
            return corpus.name

        # Create a new corpus
        logger.info("No RAG corpus found, creating a new one", display_name=_DISPLAY_NAME)
        corpus = rag.create_corpus(
            rag_corpus=types.RagCorpus(
                display_name=_DISPLAY_NAME,
                vector_db_config=types.RagVectorDbConfig(
                    rag_embedding_model_config=types.RagEmbeddingModelConfig(
                        vertex_prediction_endpoint=types.RagEmbeddingModelConfigVertexPredictionEndpoint(
                            endpoint=config.publisher_model(config.RAG_EMBEDDING_MODEL),
                        ),
                    ),
                ),
            ),
        )
        logger.info("Created RAG corpus", corpus_name=corpus.name)
        return _adopt_oldest(rag, corpus.name)
    except Exception:
        logger.warning("RAG corpus unavailable - running without RAG", exc_info=True)
        return None


def _adopt_oldest(rag, created: str) -> str:
    """Two instances may create a corpus at the same moment – all use the oldest one,
    and a duplicate we just created is deleted again."""
    try:
        found = []
        page_token = None
        while True:
            page = rag.list_corpora(config=types.ListRagCorporaConfig(page_token=page_token))
            found += [c for c in page.rag_corpora or [] if c.display_name == _DISPLAY_NAME]
            page_token = page.next_page_token
            if not page_token:
                break
        oldest = min(found, key=lambda c: (str(c.create_time or ""), c.name)).name if found else created
        if oldest != created:
            logger.warning("Another instance created the RAG corpus first – using it", corpus_name=oldest)
            rag.delete_corpus(name=created)
        return oldest
    except Exception:
        logger.warning("Could not check for duplicate RAG corpora", exc_info=True)
        return created


_RETRY_INIT_AFTER = 60  # seconds: try again after RAG Engine was unavailable (e.g. switched off)


def corpus_gone(e: Exception) -> bool:
    """True if *e* says the corpus no longer exists (deleted, or RAG Engine switched off)."""
    code = getattr(e, "code", None) or getattr(e, "status_code", None)
    text = str(e)
    return code == 404 or "unprovisioned" in text or ("corpus" in text.lower() and "NOT_FOUND" in text)


class RagEngineHandler:
    """Provides a configured RAG corpus for document retrieval.

    Initialisation is lazy and best-effort: the first access to
    ``corpus_name`` or ``available`` triggers corpus provisioning.
    If the corpus cannot be created, ``corpus_name`` stays ``None`` and RAG is
    not available – the next access after ``_RETRY_INIT_AFTER`` seconds tries again,
    so the app recovers when RAG Engine is switched on without a restart.
    ``forget()`` drops a corpus that turned out to be gone, so it is looked up again.
    """

    def __init__(self) -> None:
        self._corpus_name: str | None = None
        self._initialized = False
        self._failed_at = 0.0
        self._lock = threading.Lock()
        # Uploads, deletions, syncs and imports change the corpus and the bucket folder
        # together – one at a time, so a sync never sees a half-deleted document.
        self._mutex = threading.Lock()

    def _ensure_initialized(self) -> None:
        """Lazy-init: provision the corpus on first access (thread-safe)."""
        if self._initialized and (self._corpus_name or time.monotonic() - self._failed_at < _RETRY_INIT_AFTER):
            return
        with self._lock:
            if self._initialized and (self._corpus_name or time.monotonic() - self._failed_at < _RETRY_INIT_AFTER):
                return                     # double-check after acquiring lock
            recovering = self._initialized or self._failed_at > 0  # not the first start
            try:
                self._corpus_name = _get_or_create_corpus()
            except Exception:
                logger.warning("RAG engine init failed", exc_info=True)
            if not self._corpus_name:
                self._failed_at = time.monotonic()
            self._initialized = True
            if self._corpus_name and recovering and config.RAG_AUTO_SYNC:
                # RAG Engine is back (or the corpus was new): fill it from the bucket again,
                # like at startup – in the background.
                self._failed_at = 0.0
                threading.Thread(target=self._resync_quietly, daemon=True).start()

    def _resync_quietly(self) -> None:
        try:
            self._sync_bucket_sync()
        except Exception:
            logger.warning("RAG re-sync after recovery failed", exc_info=True)

    def forget(self) -> None:
        """The corpus is gone (deleted, RAG Engine switched off): look it up again next time."""
        with self._lock:
            if self._corpus_name:
                logger.warning("RAG corpus is gone – it is looked up again", corpus_name=self._corpus_name)
            self._corpus_name = None
            self._failed_at = time.monotonic() - _RETRY_INIT_AFTER  # retry on the next access

    @property
    def corpus_name(self) -> str | None:
        """Full resource name of the RAG corpus, or ``None``."""
        self._ensure_initialized()
        return self._corpus_name

    @property
    def available(self) -> bool:
        self._ensure_initialized()
        return self._corpus_name is not None

    def _import_files_sync(self, gcs_uris: list[str]) -> dict:
        """Synchronous implementation of file import."""
        with self._mutex:
            return self._import_files_locked(gcs_uris)

    def _import_files_locked(self, gcs_uris: list[str]) -> dict:
        response = _rag().import_files(
            name=self._corpus_name,
            import_config=types.ImportRagFilesConfig(
                gcs_source=genai_types.GcsSource(uris=gcs_uris),
                rag_file_transformation_config=_transformation(),
            ),
        )
        imported = response.imported_rag_files_count or 0
        logger.info(
            "Files imported into RAG corpus",
            corpus=self._corpus_name,
            imported=imported,
            failed=response.failed_rag_files_count or 0,
        )
        return {
            "status": "ok",
            "imported_count": imported,
        }

    async def import_files(self, gcs_uris: list[str]) -> dict:
        """Import files from GCS URIs into the corpus.

        Args:
            gcs_uris: List of ``gs://bucket/path`` URIs. The bucket must
                belong to ``GOOGLE_CLOUD_PROJECT``.

        Returns:
            A summary dict with status and imported count.
        """
        if not await asyncio.to_thread(lambda: self.available):  # may call RAG Engine
            return {"status": "error", "message": "RAG corpus not available"}
        try:
            return await asyncio.to_thread(self._import_files_sync, gcs_uris)
        except Exception as e:
            logger.error("Failed to import files", error=str(e))
            return {"status": "error", "message": str(e)}

    def _list_files_sync(self) -> list[dict]:
        """Synchronous implementation of file listing (paginated)."""
        rag = _rag()
        files: list[dict] = []
        page_token = None
        while True:
            page = rag.list_files(
                name=self._corpus_name,
                config=types.ListRagFilesConfig(page_token=page_token),
            )
            files.extend(
                {
                    "name": f.name,
                    "display_name": f.display_name,
                    "size_bytes": f.size_bytes,
                }
                for f in page.rag_files or []
            )
            page_token = page.next_page_token
            if not page_token:
                return files

    async def list_files(self) -> list[dict]:
        """List files currently in the corpus."""
        if not await asyncio.to_thread(lambda: self.available):  # may call RAG Engine
            return []
        try:
            return await asyncio.to_thread(self._list_files_sync)
        except Exception as e:
            logger.error("Failed to list RAG files", error=str(e))
            if corpus_gone(e):
                self.forget()
            return []

    def _delete_file_sync(self, file_name: str) -> dict:
        """Delete a file from the corpus – and first its copy in gs://<bucket>/rag/, so no
        sync can bring it back."""
        with self._mutex:
            display_name = next(
                (f["display_name"] for f in self._list_files_sync() if f["name"] == file_name), None
            )
            if display_name:
                blob = _bucket().blob(RAG_PREFIX + display_name)
                if blob.exists():
                    blob.delete()
            _rag().delete_file(name=file_name)
        logger.info("Deleted RAG file", file_name=file_name, display_name=display_name)
        return {"status": "ok"}

    # ── Adding documents without manual steps ───────────────────────────

    def _upload_to_corpus(self, local_path: str, display_name: str) -> None:
        _rag().upload_file(
            corpus_name=self._corpus_name,
            path=local_path,
            display_name=display_name,
            upload_rag_file_config=types.UploadRagFileConfig(
                rag_file_transformation_config=_transformation(),
            ),
        )

    def _add_document_sync(self, filename: str, data: bytes) -> dict:
        with self._mutex:
            return self._add_document_locked(filename, data)

    def _add_document_locked(self, filename: str, data: bytes) -> dict:
        name = PurePosixPath(filename.replace("\\", "/")).name
        suffix = PurePosixPath(name).suffix.lower()
        if not name or suffix not in SUPPORTED:
            return {"name": filename, "status": "error",
                    "message": f"Unsupported file type – use {', '.join(sorted(SUPPORTED))}"}
        if len(data) > MAX_BYTES:
            return {"name": name, "status": "error", "message": "File is larger than 25 MB"}
        if name in {f["display_name"] for f in self._list_files_sync()}:
            return {"name": name, "status": "exists", "message": "Already in the course documents"}
        _bucket().blob(RAG_PREFIX + name).upload_from_string(data)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, name)
            with open(path, "wb") as f:
                f.write(data)
            self._upload_to_corpus(path, name)
        logger.info("Added RAG document", name=name, size=len(data))
        return {"name": name, "status": "added"}

    async def add_document(self, filename: str, data: bytes) -> dict:
        """Store a file in gs://<bucket>/rag/ and upload it into the corpus."""
        if not await asyncio.to_thread(lambda: self.available):  # may call RAG Engine
            return {"name": filename, "status": "error", "message": "RAG corpus not available"}
        try:
            return await asyncio.to_thread(self._add_document_sync, filename, data)
        except Exception as e:
            logger.error("Failed to add RAG document", name=filename, error=str(e))
            return {"name": filename, "status": "error", "message": str(e)}

    def _sync_bucket_sync(self) -> dict:
        with self._mutex:
            return self._sync_bucket_locked()

    def _sync_bucket_locked(self) -> dict:
        existing = {f["display_name"] for f in self._list_files_sync()}
        added, failed = [], []
        skipped = 0
        for blob in _bucket().client.list_blobs(config.GOOGLE_CLOUD_STORAGE_BUCKET, prefix=RAG_PREFIX):
            # The path below rag/ ("lectures/w1.pdf") – unique, and delete finds the blob again.
            name = blob.name[len(RAG_PREFIX):]
            if blob.name.endswith("/") or PurePosixPath(name).suffix.lower() not in SUPPORTED:
                continue
            if name in existing:
                skipped += 1
                continue
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    path = os.path.join(tmp, PurePosixPath(name).name)
                    blob.download_to_filename(path)
                    self._upload_to_corpus(path, name)
                added.append(name)
                existing.add(name)
            except Exception as e:
                logger.warning("RAG sync failed for file", name=name, error=str(e))
                failed.append({"name": name, "message": str(e)[:200]})
        logger.info("RAG bucket sync done", added=len(added), skipped=skipped, failed=len(failed))
        return {"status": "ok", "added": added, "skipped": skipped, "failed": failed}

    async def sync_bucket(self) -> dict:
        """Upload every file in gs://<bucket>/rag/ that the corpus does not have yet."""
        if not await asyncio.to_thread(lambda: self.available):  # may call RAG Engine
            return {"status": "error", "message": "RAG corpus not available"}
        try:
            return await asyncio.to_thread(self._sync_bucket_sync)
        except Exception as e:
            logger.error("RAG bucket sync failed", error=str(e))
            if corpus_gone(e):
                self.forget()
                return {"status": "error", "message": "The RAG corpus was gone – try again; the app looks it up or creates it anew."}
            return {"status": "error", "message": str(e)}

    async def delete_file(self, file_name: str) -> dict:
        """Delete a file from the corpus by resource name."""
        if not await asyncio.to_thread(lambda: self.available):  # may call RAG Engine
            return {"status": "error", "message": "RAG corpus not available"}
        try:
            return await asyncio.to_thread(self._delete_file_sync, file_name)
        except Exception as e:
            logger.error("Failed to delete RAG file", error=str(e))
            return {"status": "error", "message": str(e)}


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

rag_engine_handler = RagEngineHandler()
