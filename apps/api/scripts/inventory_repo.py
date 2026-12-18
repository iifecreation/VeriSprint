# Usage (from apps/api): PYTHONPATH=$PWD python scripts/inventory_repo.py <git repo> <out.json> [--self-check]
"""Phase 5 measurement: build the application-wide inventory of a real repository at its HEAD commit.

The commit is read the way production reads a repository (`git archive` -> `_read_tar`, with the snapshot manifest),
so the inventory sees exactly what the engine would. The JSON report holds counts, evidence levels, gap counts,
limitations and timing; it does not copy file contents.

--self-check (this repository only): compare the inventory with what the running code itself declares, which is
ground truth that does not come from the inventory's own patterns:
  * every HTTP route FastAPI actually serves (scripts/generate_inventory.collect_routes),
  * every arq function and cron job in WorkerSettings,
  * every Next.js page file and Alembic migration in `git ls-files`.
"""
from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import tarfile
import time
from typing import Any

from app.verification.v3.context import _read_tar
from app.verification.v3.frameworks import _segments
from app.verification.v3.inventory import build_inventory

REPO, OUT = sys.argv[1], sys.argv[2]
SELF_CHECK = "--self-check" in sys.argv[3:]


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", REPO, *args], check=True, capture_output=True).stdout


def _route_matches(item: dict[str, Any], method: str, path: str) -> bool:
    m, segs, tsegs = item["detail"]["method"], _segments(item["name"]), _segments(path)
    if m and m != method:
        return False
    if item["detail"]["path_certain"]:
        return len(segs) == len(tsegs) and all(a == b or "*" in (a, b) for a, b in zip(segs, tsegs, strict=True))
    if not segs:
        return not tsegs
    return len(segs) <= len(tsegs) and all(a == b or "*" in (a, b)
                                           for a, b in zip(segs, tsegs[-len(segs):], strict=True))


def self_check(inv: dict[str, Any]) -> dict[str, Any]:
    spec = importlib.util.spec_from_file_location("generate_inventory", "scripts/generate_inventory.py")
    assert spec and spec.loader
    gi = importlib.util.module_from_spec(spec)
    sys.modules["generate_inventory"] = gi
    spec.loader.exec_module(gi)
    served = {(m.lower(), r["path"]) for r in gi.collect_routes() for m in r["methods"].split(",")
              if m and m not in ("HEAD", "OPTIONS", "*")}
    api = [i for i in inv["items"] if i["kind"] == "route" and i["file"].startswith("apps/api/app/")]
    found = {t for t in served if any(_route_matches(i, *t) for i in api)}
    real = [i for i in api if any(_route_matches(i, *t) for t in served)]

    from app.queue.worker import WorkerSettings
    def job_name(f: Any) -> str:
        return str(getattr(f, "__name__", None) or getattr(f, "name", None) or f).split(":")[-1].split(".")[-1]
    jobs = {job_name(f) for f in WorkerSettings.functions}
    jobs |= {getattr(c, "name", "").split(":")[-1].split(".")[-1] for c in WorkerSettings.cron_jobs}
    listed_jobs = {i["name"] for i in inv["items"] if i["kind"] == "job" and i["file"].startswith("apps/api/")}

    pages = set(git("ls-files", "apps/*/src/app/**/page.tsx", "apps/*/src/app/page.tsx").decode().split())
    listed_pages = {i["file"] for i in inv["items"] if i["kind"] == "page"}
    migrations = set(git("ls-files", "apps/api/alembic/versions/*.py").decode().split())
    listed_migrations = {i["file"] for i in inv["items"] if i["kind"] == "migration"}
    return {
        "routes": {"served": len(served), "listed": len(api), "recall": f"{len(found)}/{len(served)}",
                   "precision": f"{len(real)}/{len(api)}", "missed": sorted(f"{m} {p}" for m, p in served - found),
                   "not_served": [f"{i['detail']['method']} {i['name']} ({i['file']}:{i['line']})"
                                  for i in api if i not in real]},
        "jobs": {"registered": len(jobs), "listed": len(listed_jobs), "missed": sorted(jobs - listed_jobs),
                 "extra": sorted(listed_jobs - jobs)},
        "pages": {"files": len(pages), "listed": len(listed_pages), "missed": sorted(pages - listed_pages),
                  "extra": sorted(listed_pages - pages)},
        "migrations": {"files": len(migrations), "missed": sorted(migrations - listed_migrations)},
    }


head = git("rev-parse", "HEAD").decode().strip()
raw = git("archive", "--format=tar", "--prefix=r/", head)
t0 = time.perf_counter()
with tarfile.open(fileobj=io.BytesIO(raw), mode="r") as tar:
    snap = _read_tar(tar, revision=head, max_files=20000, max_bytes=400_000)
read_ms = (time.perf_counter() - t0) * 1000
t1 = time.perf_counter()
inventory = build_inventory(snap)
build_ms = (time.perf_counter() - t1) * 1000
report: dict[str, Any] = {
    "commit": head[:12], "read_hash_ms": round(read_ms), "inventory_ms": round(build_ms),
    "snapshot": {k: inventory["snapshot"].get(k) for k in ("files", "counts", "complete", "gaps_total")},
    "counts": inventory["counts"], "evidence_levels": inventory["evidence_levels"],
    "gaps": {k: (len(v) if isinstance(v, list) else v) for k, v in inventory["gaps"].items()},
    "env_vars_not_declared": inventory["gaps"]["env_vars_not_declared"],
    "integrations_not_imported": inventory["gaps"]["integrations_not_imported"],
    "limitations": inventory["limitations"],
}
if SELF_CHECK:
    report["self_check"] = self_check(inventory)
print(json.dumps(report, indent=1))
with open(OUT, "w") as fh:
    json.dump(report, fh, indent=1)
