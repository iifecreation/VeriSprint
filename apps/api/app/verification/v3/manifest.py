"""Snapshot completeness manifest: what the engine read of a repository at one commit, and what it did not.

A single `complete` flag says whether absence of a caller can be trusted, but not *which* files were missing or
why. The manifest records every path in the tree at the analysed revision with one status:

    included              read and analysed; its sha256 and size are recorded
    not_fetched           relevant, but left out by context selection (repository over the file budget)
    too_large             relevant, over the per-file byte limit
    binary                relevant by name, but not text
    unreadable            relevant, but the read failed
    excluded_vendor       dependency or build output (node_modules, vendor, dist, …): never analysed
    unsupported_language  source code in a language the engine has no analyser for
    not_analysed          not code, tests, configuration or manifests (docs, images, data)

The snapshot is complete only when no relevant file is `not_fetched`, `too_large`, `binary` or `unreadable`.
`unsupported_language` files do not make it incomplete; they are reported as a limitation, because the engine
cannot see calls from them. The manifest digest, together with the revision, identifies exactly what a verdict was
computed from.
"""
from __future__ import annotations

import hashlib
import posixpath
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

INCLUDED = "included"
NOT_FETCHED = "not_fetched"
TOO_LARGE = "too_large"
BINARY = "binary"
UNREADABLE = "unreadable"
EXCLUDED_VENDOR = "excluded_vendor"
UNSUPPORTED = "unsupported_language"
NOT_ANALYSED = "not_analysed"

GAP_STATUSES = frozenset({NOT_FETCHED, TOO_LARGE, BINARY, UNREADABLE})
STATUSES = (INCLUDED, NOT_FETCHED, TOO_LARGE, BINARY, UNREADABLE, EXCLUDED_VENDOR, UNSUPPORTED, NOT_ANALYSED)

# Source code the engine has no analyser for (see lang._EXT_LANG for those it has).
_UNSUPPORTED_EXT = frozenset({
    ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".m", ".mm", ".scala", ".sc", ".ex", ".exs", ".erl", ".hrl", ".clj",
    ".cljs", ".dart", ".lua", ".r", ".fs", ".fsx", ".vb", ".pl", ".pm", ".hs", ".elm", ".zig", ".nim", ".sol", ".groovy",
    ".ml", ".mli", ".jl", ".cr", ".v", ".sv", ".vhd", ".ps1", ".sh", ".bash", ".zsh", ".sql", ".graphql", ".proto",
})


def unsupported_language(path: str) -> bool:
    return posixpath.splitext(path)[1].lower() in _UNSUPPORTED_EXT


@dataclass(frozen=True)
class ManifestEntry:
    status: str
    size: int | None = None
    sha256: str | None = None


@dataclass
class SnapshotManifest:
    revision: str | None = None
    entries: dict[str, ManifestEntry] = field(default_factory=dict)

    def record(self, path: str, status: str, *, content: bytes | None = None, size: int | None = None) -> None:
        if status not in STATUSES:
            raise ValueError(f"unknown manifest status {status!r}")
        digest = hashlib.sha256(content).hexdigest() if content is not None and status == INCLUDED else None
        self.entries[path] = ManifestEntry(status, len(content) if content is not None else size, digest)

    def gaps(self) -> list[str]:
        return sorted(p for p, e in self.entries.items() if e.status in GAP_STATUSES)

    @property
    def complete(self) -> bool:
        return bool(self.entries) and not self.gaps()

    def digest(self) -> str:
        """sha256 over every (path, status, content hash): equal digests mean the engine saw exactly the same input."""
        h = hashlib.sha256()
        h.update((self.revision or "").encode() + b"\n")
        for p in sorted(self.entries):
            e = self.entries[p]
            h.update(f"{p}\0{e.status}\0{e.sha256 or ''}\n".encode())
        return h.hexdigest()

    def summary(self, sample: int = 20) -> dict[str, Any]:
        counts = Counter(e.status for e in self.entries.values())
        unsupported = sorted(p for p, e in self.entries.items() if e.status == UNSUPPORTED)
        gaps = self.gaps()
        return {
            "revision": self.revision,
            "digest": self.digest(),
            "files": len(self.entries),
            "counts": {s: counts.get(s, 0) for s in STATUSES if counts.get(s)},
            "complete": self.complete,
            "gaps": [{"path": p, "status": self.entries[p].status} for p in gaps[:sample]],
            "gaps_total": len(gaps),
            "unsupported_sample": unsupported[:sample],
        }

    def limitations(self) -> list[str]:
        out: list[str] = []
        gaps = self.gaps()
        if gaps:
            by = Counter(self.entries[p].status for p in gaps)
            detail = ", ".join(f"{n} {s.replace('_', ' ')}" for s, n in sorted(by.items()))
            out.append(f"{len(gaps)} relevant file(s) were not analysed ({detail}), e.g. {', '.join(gaps[:3])}; "
                       "callers or registrations in them are unknown.")
        unsupported = [p for p, e in self.entries.items() if e.status == UNSUPPORTED]
        if unsupported:
            out.append(f"{len(unsupported)} file(s) are in languages the engine cannot analyse, e.g. "
                       f"{', '.join(sorted(unsupported)[:3])}; calls from them are not seen.")
        return out
