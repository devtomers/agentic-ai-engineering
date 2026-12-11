"""Storage of the *learned* layer of the OKF knowledge base.

The bundle in the image (``OKF_PATH``) is the seed. Everything that changes at
runtime – concepts the agents add or update (after your approval) and your reviews
(``verified``) – is written as Markdown files into a second layer:

- ``gcs`` (default): ``gs://<GOOGLE_CLOUD_STORAGE_BUCKET>/<OKF_LEARNED_PREFIX>`` – shared by
  the local app and Cloud Run and kept across restarts and deploys (Cloud Run's disk is not).
- ``local``: the directory ``OKF_LEARNED_DIR`` (e.g. for tests or without a bucket).

A file in the layer with the same path as a seed file replaces it (``concepts/rag.md``);
deleting it brings the seed version back.
"""

from __future__ import annotations

from pathlib import Path

import structlog

from app import config

logger = structlog.get_logger(__name__)


class LocalLearnedStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def files(self) -> dict[str, str]:
        if not self.root.is_dir():
            return {}
        return {p.relative_to(self.root).as_posix(): p.read_text(encoding="utf-8") for p in sorted(self.root.rglob("*.md"))}

    def read(self, path: str) -> str | None:
        """One file, fresh from disk (None if it doesn't exist)."""
        target = self.root / path
        return target.read_text(encoding="utf-8") if target.is_file() else None

    def fingerprint(self) -> tuple:
        if not self.root.is_dir():
            return ()
        return tuple(sorted((p.relative_to(self.root).as_posix(), p.stat().st_mtime_ns) for p in self.root.rglob("*.md")))

    def write(self, path: str, text: str) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def delete(self, path: str) -> bool:
        target = self.root / path
        if not target.is_file():
            return False
        target.unlink()
        return True

    def describe(self) -> str:
        return str(self.root)


class GcsLearnedStore:
    def __init__(self, bucket: str, prefix: str) -> None:
        from google.cloud import storage

        self.bucket_name, self.prefix = bucket, prefix
        self.bucket = storage.Client(project=config.GOOGLE_CLOUD_PROJECT).bucket(bucket)

    def _blobs(self):
        return [b for b in self.bucket.list_blobs(prefix=self.prefix) if b.name.endswith(".md")]

    def files(self) -> dict[str, str]:
        return {b.name[len(self.prefix):]: b.download_as_text(encoding="utf-8") for b in self._blobs()}

    def read(self, path: str) -> str | None:
        """One file, fresh from the bucket (None if it doesn't exist)."""
        from google.api_core.exceptions import NotFound

        try:
            return self.bucket.blob(self.prefix + path).download_as_text(encoding="utf-8")
        except NotFound:
            return None

    def fingerprint(self) -> tuple:
        return tuple(sorted((b.name, b.generation) for b in self._blobs()))

    def write(self, path: str, text: str) -> None:
        self.bucket.blob(self.prefix + path).upload_from_string(text, content_type="text/markdown; charset=utf-8")

    def delete(self, path: str) -> bool:
        blob = self.bucket.blob(self.prefix + path)
        if not blob.exists():
            return False
        blob.delete()
        return True

    def describe(self) -> str:
        return f"gs://{self.bucket_name}/{self.prefix}"


_store = None


def get_store():
    """The configured learned layer (GCS, or a local directory as fallback)."""
    global _store
    if _store is None:
        if config.OKF_LEARNED_STORE == "gcs" and config.GOOGLE_CLOUD_STORAGE_BUCKET:
            try:
                _store = GcsLearnedStore(config.GOOGLE_CLOUD_STORAGE_BUCKET, config.OKF_LEARNED_PREFIX)
            except Exception as e:  # no credentials / bucket – keep the app working
                logger.warning("OKF learned layer: GCS unavailable, using a local directory", error=str(e))
        if _store is None:
            _store = LocalLearnedStore(config.OKF_LEARNED_DIR)
        logger.info("OKF learned layer", store=_store.describe())
    return _store
