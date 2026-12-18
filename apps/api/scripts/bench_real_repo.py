# Usage (from apps/api): PYTHONPATH=$PWD python scripts/bench_real_repo.py <git repo> <out.json>
"""Phase 2 measurements on a real repository: this one, at real commits from its own history.

For each scope (one app, the API, the whole monorepo): archive the scope at a commit with `git archive`, read it with
production's _read_tar (manifest + hashing), then verify the real diff of that commit with a cold and a warm index
cache. Then walk consecutive commits to measure incremental indexing (cache hits across commits).
"""
from __future__ import annotations

import io
import json
import subprocess
import sys
import tarfile
import time
import tracemalloc

from app.verification.v3.context import _read_tar
from app.verification.v3.index_cache import DEFAULT_CACHE
from app.verification.v3.model import VerificationBundle
from app.verification.v3.pipeline import EngineOptions, verify

REPO = sys.argv[1]


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", REPO, *args], check=True, capture_output=True).stdout


def snapshot(commit: str, scope: str):
    raw = git("archive", "--format=tar", "--prefix=r/", commit, *([scope] if scope != "." else []))
    t = time.perf_counter()
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r") as tar:
        snap = _read_tar(tar, revision=commit, max_files=20000, max_bytes=400_000)
    return snap, (time.perf_counter() - t) * 1000, len(raw)


def commits(scope: str, n: int) -> list[str]:
    out = git("log", "--format=%H", "--no-merges", f"-{n}", "--", scope).decode().split()
    return list(reversed(out))


def run(commit: str, scope: str, snap):
    diff = git("diff", f"{commit}^", commit, "--", scope).decode(errors="replace")
    subject = git("log", "-1", "--format=%s", commit).decode().strip()
    b = VerificationBundle(title=subject, acceptance_criteria=[subject], diff_text=diff, snapshot=snap)
    t = time.perf_counter()
    v = verify(b, EngineOptions())
    ms = (time.perf_counter() - t) * 1000
    index_ms = next((s.ms for s in v.stages if s.name == "index"), None)
    return v, ms, index_ms, len(diff)


rows = []
for scope in ("apps/marketing", "apps/web", "apps/api", "."):
    head = commits(scope, 1)[0]
    snap, read_ms, size = snapshot(head, scope)
    m = snap.manifest.summary()
    DEFAULT_CACHE.clear()
    tracemalloc.start()
    v, cold_ms, cold_idx, dlen = run(head, scope, snap)
    peak = tracemalloc.get_traced_memory()[1] / 1e6
    tracemalloc.stop()
    _, warm_ms, warm_idx, _ = run(head, scope, snap)
    rows.append({"scope": scope, "commit": head[:10], "archive_mb": round(size / 1e6, 1), "counts": m["counts"],
                 "complete": m["complete"], "gaps": m["gaps_total"], "read_hash_ms": round(read_ms),
                 "diff_kb": round(dlen / 1e3, 1), "verify_cold_ms": round(cold_ms), "index_cold_ms": cold_idx,
                 "verify_warm_ms": round(warm_ms), "index_warm_ms": warm_idx, "peak_mb": round(peak),
                 "status": v.status, "cache": DEFAULT_CACHE.stats()["hit_rate"]})
    print(json.dumps(rows[-1]), flush=True)

# Incremental: consecutive commits of the API, each verified after the previous one.
DEFAULT_CACHE.clear()
seq = commits("apps/api", 8)
inc = []
for i, c in enumerate(seq):
    before = (DEFAULT_CACHE.hits, DEFAULT_CACHE.misses)
    snap, _, _ = snapshot(c, "apps/api")
    _, ms, idx_ms, _ = run(c, "apps/api", snap)
    hits, misses = DEFAULT_CACHE.hits - before[0], DEFAULT_CACHE.misses - before[1]
    inc.append({"step": i, "commit": c[:10], "files_indexed": misses, "files_reused": hits,
                "index_ms": idx_ms, "verify_ms": round(ms)})
    print(json.dumps(inc[-1]), flush=True)
with open(sys.argv[2], "w") as fh:
    json.dump({"scopes": rows, "incremental": inc}, fh, indent=1)
