"""Exploratory benchmark against AI-assisted DRAFT labels.  NOT_RELEASE_GATE.

    python scripts/exploratory_benchmark.py [--labels PATH] [--out DIR]

Scores the production verdict function (app.assurance.verify_requirement_against_evidence,
the same function the API calls) against a draft label CSV that an AI produced
without a human reviewer. The result says how often the engine agrees with the
draft, not how accurate it is. It never reads the design key, never writes to
labels/, and its report cannot be used as a release gate.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
INDEP = ROOT / "evals" / "independent"
DEFAULT_LABELS = INDEP / "ai_drafts" / "benchmark_handoff" / "VeriSprint_reviewer_a_AI_draft.csv"
VERDICTS = {"verified", "partial", "contradicted", "missing", "inconclusive", "unverifiable"}
BANNER = "AI_DRAFT_ONLY / NOT_RELEASE_GATE"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def validate(path: Path, case_ids: list[str]) -> tuple[dict[str, dict], list[str]]:
    errors: list[str] = []
    rows: dict[str, dict] = {}
    with path.open(newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != ["case_id", "verdict", "critical", "notes"]:
            errors.append(f"header is {reader.fieldnames}, expected case_id,verdict,critical,notes")
        for n, r in enumerate(reader, start=2):
            cid, v, c = (r.get("case_id") or "").strip(), (r.get("verdict") or "").strip().lower(), (r.get("critical") or "").strip().lower()
            if cid not in case_ids:
                errors.append(f"line {n}: unknown case_id {cid!r}")
            elif cid in rows:
                errors.append(f"line {n}: duplicate {cid}")
            elif v not in VERDICTS:
                errors.append(f"line {n}: {cid}: bad verdict {v!r}")
            elif c not in ("y", "n"):
                errors.append(f"line {n}: {cid}: bad critical flag {c!r}")
            else:
                rows[cid] = {"verdict": v, "critical": c == "y"}
    errors += [f"missing case {c}" for c in case_ids if c not in rows]
    return rows, errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--repeats", type=int, default=20)
    args = ap.parse_args()

    bench = _load("bench", ROOT / "scripts" / "benchmark.py")
    ie = _load("independent_eval", ROOT / "scripts" / "independent_eval.py")
    cases = ie.load_cases(INDEP)
    ids = [c["id"] for c in cases]
    labels, errors = validate(args.labels, ids)
    if errors:
        print("LABEL FILE INVALID:\n  " + "\n  ".join(errors))
        return 1
    # Official labels must stay untouched by this run.
    rows, cited, valid, lat, errs = [], 0, 0, [], []
    for case in cases:
        req, commits, evidence, tickets, findings = bench._case_inputs(case)
        try:
            times = []
            for _ in range(args.repeats):
                t0 = time.perf_counter()
                res = bench.verify_requirement_against_evidence(req, commits, evidence, tickets, findings)
                times.append((time.perf_counter() - t0) * 1000)
        except Exception as exc:  # reported separately, never counted as a verdict
            errs.append({"id": case["id"], "error": f"{type(exc).__name__}: {exc}"})
            continue
        lat.append(statistics.median(times))
        known = {str(e.id) for e in evidence}
        cited += len(res.evidence_item_ids)
        valid += sum(1 for i in res.evidence_item_ids if i in known)
        lab = labels[case["id"]]
        rows.append({"id": case["id"], "split": case["split"], "expected": lab["verdict"], "predicted": res.status,
                     "critical": lab["critical"]})
    out = {
        "status": BANNER,
        "label_source": str(args.labels.relative_to(ROOT)),
        "engine": "app.assurance.verify_requirement_against_evidence (production, rule-based, no model calls)",
        "cases": len(cases), "scored": len(rows), "run_errors": errs,
        "all": bench._score(rows),
        "tuning": bench._score([r for r in rows if r["split"] == "tuning"]),
        "heldout": bench._score([r for r in rows if r["split"] == "heldout"]),
        "citations": {"cited": cited, "valid": valid, "valid_rate": round(valid / cited, 4) if cited else None},
        "latency_ms_per_case": {"repeats": args.repeats, "p50": round(bench.percentile(lat, .5), 4),
                                "p95": round(bench.percentile(lat, .95), 4), "max": round(max(lat), 4)},
        "cost_usd": 0.0,
        "mismatches": [r for r in rows if r["expected"] != r["predicted"]],
        "meta": {"date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
                 "sha": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip(),
                 "command": "python scripts/exploratory_benchmark.py " + " ".join(sys.argv[1:])},
    }
    text = json.dumps(out, indent=2, default=str)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "exploratory-ai-draft.json").write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
