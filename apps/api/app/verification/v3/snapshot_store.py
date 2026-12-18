"""Commit-addressed, immutable store of whole-repository snapshots, per process.

A commit's tree never changes, so a whole-repository snapshot of (installation, repository, commit) can be reused
by every later verification at that commit instead of downloading the repository again. Only whole-repository
snapshots are stored: a file-by-file selection depends on which files a change touched and stays per run.

- Immutable: storing a different snapshot (manifest digest) for a key already held is refused and logged as an
  integrity error; the first one is kept. A digest mismatch means the source served different content for one
  commit, which must be investigated, not silently overwritten.
- Isolated: the key includes the GitHub App installation, so one tenant's lookup can never return another's
  snapshot, even for a public repository both can read.
- Bounded: a byte cap and an expiry time. Content is held in memory only, never on disk.
- Erasable: `forget_installation` (app uninstalled) and `forget_repo` drop everything for that scope.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass

from app.verification.v3.model import RepoSnapshot

logger = logging.getLogger(__name__)

Key = tuple[int, str, str]      # (installation id, "owner/repo", full commit sha)


class SnapshotIntegrityError(RuntimeError):
    pass


@dataclass
class _Entry:
    snapshot: RepoSnapshot
    digest: str
    size: int
    stored_at: float


def _size(s: RepoSnapshot) -> int:
    return sum(len(t) for t in s.files.values()) + sum(len(p) for p in s.all_paths)


class SnapshotStore:
    def __init__(self, max_bytes: int = 128_000_000, ttl_seconds: float = 600.0) -> None:
        self.max_bytes, self.ttl = max_bytes, ttl_seconds
        self._data: OrderedDict[Key, _Entry] = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()
        self.hits = self.misses = 0

    @staticmethod
    def storable(s: RepoSnapshot) -> bool:
        """Only a whole-repository snapshot with a manifest, at a full commit sha, is commit-addressed."""
        return bool(s.manifest is not None and s.revision and len(s.revision) == 40 and
                    not any(e.status == "not_fetched" for e in s.manifest.entries.values()))

    def get(self, key: Key) -> RepoSnapshot | None:
        with self._lock:
            e = self._data.get(key)
            if e is not None and time.monotonic() - e.stored_at > self.ttl:
                self._drop(key)
                e = None
            if e is None:
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            return e.snapshot

    def put(self, key: Key, s: RepoSnapshot) -> RepoSnapshot:
        """Store `s` under `key` and return the stored snapshot (the earlier one if the key is already held)."""
        if not self.storable(s) or s.revision != key[2]:
            return s
        assert s.manifest is not None
        digest = s.manifest.digest()
        size = _size(s)
        with self._lock:
            held = self._data.get(key)
            if held is not None:
                if held.digest != digest:
                    logger.error("snapshot integrity: %s/%s@%s served different content (%s != %s); kept the first",
                                 key[0], key[1], key[2][:12], held.digest[:12], digest[:12])
                    raise SnapshotIntegrityError(f"different content for commit {key[2][:12]}")
                return held.snapshot
            if size > self.max_bytes:
                return s
            self._data[key] = _Entry(s, digest, size, time.monotonic())
            self._bytes += size
            while self._bytes > self.max_bytes and self._data:
                self._drop(next(iter(self._data)))
        return s

    def _drop(self, key: Key) -> None:
        e = self._data.pop(key, None)
        if e is not None:
            self._bytes -= e.size

    def forget_installation(self, installation_id: int) -> int:
        with self._lock:
            keys = [k for k in self._data if k[0] == installation_id]
            for k in keys:
                self._drop(k)
        return len(keys)

    def forget_repo(self, installation_id: int, repo_full_name: str) -> int:
        with self._lock:
            keys = [k for k in self._data if k[0] == installation_id and k[1] == repo_full_name]
            for k in keys:
                self._drop(k)
        return len(keys)

    def stats(self) -> dict[str, int | float | None]:
        total = self.hits + self.misses
        return {"hits": self.hits, "misses": self.misses, "hit_rate": round(self.hits / total, 4) if total else None,
                "entries": len(self._data), "bytes": self._bytes}


STORE = SnapshotStore()
