# Usage (from apps/api): PYTHONPATH=$PWD python scripts/bench_project_run.py <git repo> <out.json> [--verdicts FILE]
"""Phase 9 measurement: one project verification run (many requirements, one code change) on real commits.

A project run verifies every requirement against the same commit range, so this is the unit whose latency and compute
cost matter. Each scope is archived with `git archive`, read with production's _read_tar, and verified against the
commit's real diff. `--verdicts` writes every verdict without its timings, so two versions of the engine can be compared
for equality. Run it alone: nothing else should be using the CPU.
"""
from __future__ import annotations

import argparse
import inspect
import io
import json
import statistics
import subprocess
import tarfile
import time

from app.verification.v3.context import _read_tar
from app.verification.v3.index_cache import DEFAULT_CACHE
from app.verification.v3.model import VerificationBundle
from app.verification.v3.pipeline import EngineOptions, verify

REQUIREMENTS = [
    ("Runtime jobs are claimed by one runner", ["A queued runtime job is claimed by exactly one runner"]),
    ("Expired leases are requeued", ["A job whose lease expired is returned to the queue"]),
    ("Unsigned runner results are rejected", ["A result with an invalid signature is rejected with 401"]),
    ("Audit budget stops a run", ["Verification stops when the monthly budget is exhausted", "Finished items are kept"]),
    ("Verdict reviews are append only", ["A review can never be edited or deleted"]),
    ("Holdout cases are validated", ["A case without two reviewers is refused"]),
    ("Export a report as PDF", ["The report downloads as a PDF file"]),
    ("Dark mode", ["Users can switch the dashboard to a dark theme"]),
    ("Archive repository snapshots", ["The whole repository is read from one tarball of at most 50 MB"]),
    ("Evidence levels are shown", ["Each requirement shows the level of evidence that was found"]),
]
COMMITS = [("apps/api", "5a37134"), ("apps/api", "89710c7"), ("apps/web", "5a37134")]


def plain(verdict) -> dict:
    """A verdict without its timings (and without the seal, which covers the timings)."""
    d = verdict.to_dict()
    d.pop("integrity", None)
    d["coverage"].pop("total_ms", None)
    d["ai"].pop("latency_ms", None)
    d["stages"] = sorted([s["name"], s["ok"], s["error"]] for s in d["stages"])
    d["inputs"].pop("engine", None)      # names the engine code itself, which is what is being compared
    return json.loads(json.dumps(d, default=sorted))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("out")
    ap.add_argument("--verdicts")
    args = ap.parse_args()

    def git(*a: str) -> bytes:
        return subprocess.run(["git", "-C", args.repo, *a], check=True, capture_output=True).stdout

    shared = "session" in inspect.signature(EngineOptions).parameters
    rows, verdicts = [], {}
    for scope, commit in COMMITS:
        raw = git("archive", "--format=tar", "--prefix=r/", commit, scope)
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r") as tar:
            snap = _read_tar(tar, revision=commit, max_files=20000, max_bytes=400_000)
        diff = git("diff", f"{commit}^", commit, "--", scope).decode(errors="replace")
        opts = EngineOptions()
        if shared:
            from app.verification.v3.session import AnalysisSession
            opts = EngineOptions(session=AnalysisSession())
        DEFAULT_CACHE.clear()
        times = []
        for title, criteria in REQUIREMENTS:
            b = VerificationBundle(title=title, acceptance_criteria=criteria, diff_text=diff, snapshot=snap)
            t = time.perf_counter()
            v = verify(b, opts)
            times.append(time.perf_counter() - t)
            verdicts[f"{scope}@{commit}:{title}"] = plain(v)
        rows.append({"scope": scope, "commit": commit, "diff_kb": round(len(diff) / 1e3, 1), "files": len(snap.files),
                     "requirements": len(times), "run_s": round(sum(times), 2), "first_s": round(times[0], 2),
                     "next_median_s": round(statistics.median(times[1:]), 3)})
        print(json.dumps(rows[-1]), flush=True)
    with open(args.out, "w") as fh:
        json.dump({"analysis_shared_within_run": shared, "runs": rows}, fh, indent=1)
    if args.verdicts:
        with open(args.verdicts, "w") as fh:
            json.dump(verdicts, fh, sort_keys=True)


if __name__ == "__main__":
    main()
