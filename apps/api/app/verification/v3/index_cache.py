"""Incremental indexing: per-file symbol indexes cached by content.

A file's index depends only on its path, role, language and text, and on the indexer's own code. The cache key is
the sha256 of exactly those, with the indexer's code represented by a hash of the modules that produce the index.
So an unchanged file is never parsed twice: not within one push (every requirement re-indexes the same head), and
not across commits (most files are unchanged between them). Changing the indexer's rules changes every key, so no
stale entry is ever served.

Entries are stored pickled and returned as fresh objects: a verification that changed a cached index could not
affect the next one. The cache is per process, bounded in bytes, and holds parsed structure of files the process
has already read for the same purpose. It is never written to disk.
"""
from __future__ import annotations

import hashlib
import pickle
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any

_INDEXER_MODULES = ("symbols.py", "lang.py", "model.py")


def indexer_version() -> str:
    here = Path(__file__).resolve().parent
    h = hashlib.sha256()
    for name in _INDEXER_MODULES:
        h.update((here / name).read_bytes())
    return h.hexdigest()[:16]


class IndexCache:
    def __init__(self, max_bytes: int = 256_000_000, version: str | None = None) -> None:
        self.max_bytes = max_bytes
        self.version = version or indexer_version()
        self._data: OrderedDict[str, bytes] = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def key(self, path: str, role: str, language: str, text: str) -> str:
        h = hashlib.sha256()
        for part in (self.version, path, role, language):
            h.update(part.encode() + b"\0")
        h.update(text.encode("utf-8", errors="surrogatepass"))
        return h.hexdigest()

    def get_or_build(self, key: str, build: Callable[[], Any]) -> Any:
        with self._lock:
            blob = self._data.get(key)
            if blob is not None:
                self._data.move_to_end(key)
                self.hits += 1
        if blob is not None:
            return pickle.loads(blob)
        self.misses += 1
        value = build()
        blob = pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)
        if len(blob) <= self.max_bytes // 4:
            with self._lock:
                if key not in self._data:
                    self._data[key] = blob
                    self._bytes += len(blob)
                    while self._bytes > self.max_bytes and self._data:
                        _, old = self._data.popitem(last=False)
                        self._bytes -= len(old)
        return value

    def stats(self) -> dict[str, Any]:
        total = self.hits + self.misses
        return {"hits": self.hits, "misses": self.misses, "hit_rate": round(self.hits / total, 4) if total else None,
                "entries": len(self._data), "bytes": self._bytes, "indexer_version": self.version}

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._bytes = 0
            self.hits = self.misses = 0


DEFAULT_CACHE = IndexCache()
