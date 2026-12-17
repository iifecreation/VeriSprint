"""Where verified runtime artifacts are kept: object storage, keyed by workspace, job and sha256."""
from __future__ import annotations

import pathlib
from typing import Protocol

from app.config import get_settings

_LOCAL_DIR = pathlib.Path(__file__).resolve().parents[2] / ".local_object_storage" / "runtime-artifacts"


def storage_key(workspace_id: str, job_id: str, sha256: str) -> str:
    return f"runtime-artifacts/{workspace_id}/{job_id}/{sha256}"


class ArtifactStore(Protocol):
    def put(self, key: str, content: bytes, content_type: str) -> None: ...

    def get(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


class ObjectStorageArtifactStore:
    """S3 when OBJECT_STORAGE_BUCKET is set; local disk in development (same rule as raw diffs)."""

    def _s3(self):
        from app.integrations.object_storage import _s3_client

        return _s3_client()

    def _path(self, key: str) -> pathlib.Path:
        return _LOCAL_DIR / key.replace("/", "__")

    def put(self, key: str, content: bytes, content_type: str) -> None:
        bucket = get_settings().object_storage_bucket
        if bucket:
            self._s3().put_object(Bucket=bucket, Key=key, Body=content, ContentType=content_type)
            return
        _LOCAL_DIR.mkdir(parents=True, exist_ok=True)
        self._path(key).write_bytes(content)

    def get(self, key: str) -> bytes:
        bucket = get_settings().object_storage_bucket
        if bucket:
            return self._s3().get_object(Bucket=bucket, Key=key)["Body"].read()
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        bucket = get_settings().object_storage_bucket
        if bucket:
            self._s3().delete_object(Bucket=bucket, Key=key)
            return
        self._path(key).unlink(missing_ok=True)


class MemoryArtifactStore:
    def __init__(self) -> None:
        self.blobs: dict[str, bytes] = {}

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.blobs[key] = content

    def get(self, key: str) -> bytes:
        return self.blobs[key]

    def delete(self, key: str) -> None:
        self.blobs.pop(key, None)


_default_store: ArtifactStore | None = None


def get_artifact_store() -> ArtifactStore:
    global _default_store
    if _default_store is None:
        _default_store = ObjectStorageArtifactStore()
    return _default_store


def set_artifact_store(store: ArtifactStore | None) -> None:
    """Tests swap in a MemoryArtifactStore."""
    global _default_store
    _default_store = store
