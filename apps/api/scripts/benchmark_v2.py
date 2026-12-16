"""Versioned End-to-End Evaluation Protocol for VeriSprint Verification Engine v2.

Preserves v1's benchmark input boundaries in `scripts/benchmark.py` and
`scripts/exploratory_benchmark.py`. This script evaluates `app.verification.pipeline.verify_v2`
using authorized end-to-end inputs (requirement + raw diff + claims), never passing
reviewer labels, design keys, or adjudication notes to the engine.

Usage:
    # Exploratory run against AI-assisted draft labels (NOT_RELEASE_GATE):
    python scripts/benchmark_v2.py --mode exploratory --out ../../docs/transformation/benchmark

    # Official run against human-reviewed labels (requires labels/reviewer_a.csv etc.):
    python scripts/benchmark_v2.py --mode official --out ../../docs/transformation/benchmark
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import statistics
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.verification import ENGINE_VERSION  # noqa: E402
from app.verification.pipeline import verify_v2  # noqa: E402
from app.verification.types import VerificationInput  # noqa: E402

INDEP = ROOT / "evals" / "independent"
DEFAULT_DRAFT_LABELS = INDEP / "ai_drafts" / "benchmark_handoff" / "VeriSprint_reviewer_a_AI_draft.csv"
STATUSES = ["verified", "partial", "contradicted", "missing", "inconclusive", "unverifiable"]
ABSTAIN = {"inconclusive", "unverifiable"}
PROPOSED_GATE = {
    "min_independent_cases": 100,
    "max_false_approvals_critical_heldout": 0,
    "min_valid_citation_rate": 0.95,
    "min_verified_precision": 0.90,
}


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4))


def percentile(values: list[float], q: float) -> float:
    s = sorted(values)
    if not s:
        return 0.0
    k = (len(s) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def _score(rows: list[dict]) -> dict:
    confusion = Counter((r["expected"], r["predicted"]) for r in rows)
    per_class = {}
    for s in STATUSES:
        tp = confusion[(s, s)]
        pred = sum(v for (e, p), v in confusion.items() if p == s)
        actual = sum(v for (e, p), v in confusion.items() if e == s)
        if pred or actual:
            prec = tp / pred if pred else None
            rec = tp / actual if actual else None
            f1 = (2 * prec * rec / (prec + rec)) if (prec is not None and rec is not None and (prec + rec) > 0) else 0.0
            per_class[s] = {
                "support": actual,
                "predicted": pred,
                "precision": round(prec, 4) if prec is not None else None,
                "precision_ci95": wilson(tp, pred),
                "recall": round(rec, 4) if rec is not None else None,
                "recall_ci95": wilson(tp, actual),
                "f1": round(f1, 4),
            }
    nv = [r for r in rows if r["expected"] != "verified"]
    v = [r for r in rows if r["expected"] == "verified"]
    crit_nv = [r for r in nv if r.get("critical")]
    fa = sum(1 for r in nv if r["predicted"] == "verified")
    fa_crit = sum(1 for r in crit_nv if r["predicted"] == "verified")
    fr = sum(1 for r in v if r["predicted"] != "verified")
    ab = sum(1 for r in rows if r["predicted"] in ABSTAIN)
    exact = sum(1 for r in rows if r["predicted"] == r["expected"])
    return {
        "n": len(rows),
        "exact": exact,
        "accuracy": round(exact / len(rows), 4) if rows else None,
        "exact_ci95": wilson(exact, len(rows)),
        "per_class": per_class,
        "confusion": {f"{e}->{p}": n for (e, p), n in sorted(confusion.items())},
        "false_approvals": {"count": fa, "of": len(nv), "rate_ci95": wilson(fa, len(nv))},
        "false_approvals_critical": {"count": fa_crit, "of": len(crit_nv), "rate_ci95": wilson(fa_crit, len(crit_nv))},
        "false_rejections": {"count": fr, "of": len(v), "rate_ci95": wilson(fr, len(v))},
        "abstention": {"count": ab, "of": len(rows), "rate_ci95": wilson(ab, len(rows))},
    }


def _load_draft_labels(path: Path, ids: list[str]) -> tuple[dict[str, dict], list[str]]:
    errors: list[str] = []
    rows: dict[str, dict] = {}
    with path.open(newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != ["case_id", "verdict", "critical", "notes"]:
            errors.append(f"bad header: {reader.fieldnames}")
        for n, r in enumerate(reader, start=2):
            cid = (r.get("case_id") or "").strip()
            ver = (r.get("verdict") or "").strip().lower()
            crit = (r.get("critical") or "").strip().lower()
            if cid not in ids:
                errors.append(f"line {n}: unknown case_id {cid!r}")
            elif cid in rows:
                errors.append(f"line {n}: duplicate {cid}")
            elif ver not in STATUSES:
                errors.append(f"line {n}: bad verdict {ver!r}")
            elif crit not in ("y", "n"):
                errors.append(f"line {n}: bad critical {crit!r}")
            else:
                rows[cid] = {"verdict": ver, "critical": crit == "y", "source": "ai_draft"}
    errors += [f"missing {c}" for c in ids if c not in rows]
    return rows, errors


def _load_official_labels(directory: Path) -> tuple[dict[str, dict], list[str], dict]:
    spec = importlib.util.spec_from_file_location("independent_eval", ROOT / "scripts" / "independent_eval.py")
    assert spec and spec.loader
    ie = importlib.util.module_from_spec(spec)
    sys.modules["independent_eval"] = ie
    spec.loader.exec_module(ie)
    res = ie.load_labels(directory)
    return res.final, res.errors, res.counts


def _build_input(case: dict) -> VerificationInput:
    req = case["requirement"]
    claims = [c.get("message", "") for c in case.get("commits", []) if c.get("message")]
    claims += [t.get("title", "") for t in case.get("tickets", []) if t.get("title")]
    return VerificationInput(
        title=req["title"],
        description=req.get("description", ""),
        category=req.get("category", "general"),
        acceptance_criteria=list(req.get("acceptance_criteria") or []),
        diff_text=case.get("diff_text", ""),
        claims=claims,
        history_nonempty=bool(case.get("commits") or case.get("evidence_items")),
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="VeriSprint v2 E2E benchmark protocol")
    ap.add_argument("--mode", choices=["exploratory", "official"], default="exploratory")
    ap.add_argument("--labels", type=Path, default=DEFAULT_DRAFT_LABELS)
    ap.add_argument("--ai-judge", action="store_true", help="Enable bounded AI semantic judge (makes live LLM calls)")
    ap.add_argument("--workers", type=int, default=1, help="Concurrent workers for --ai-judge runs")
    ap.add_argument("--repeats", type=int, default=5, help="Repeats per case for latency (forced to 1 with --ai-judge)")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    if args.ai_judge:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env", override=False)

    cases = json.loads((INDEP / "cases.json").read_text())
    ids = [c["id"] for c in cases]
    repeats = 1 if args.ai_judge else args.repeats

    if args.mode == "exploratory":
        labels, errors = _load_draft_labels(args.labels, ids)
        status_banner = "AI_DRAFT_ONLY / NOT_RELEASE_GATE"
        label_counts = {"cases": len(ids), "draft": len(labels), "two_reviewer": 0}
    else:
        labels, errors, label_counts = _load_official_labels(INDEP)
        status_banner = "OFFICIAL_INDEPENDENT_EVAL"
        if not labels:
            print("No official human labels found in evals/independent/labels/. Cannot run official benchmark.")
            return 1

    if errors:
        print("LABEL ERRORS:\n  " + "\n  ".join(errors))
        return 1

    rows: list[dict] = []
    run_errors: list[dict] = []
    latencies: list[float] = []
    cited_total = cited_valid = cited_supports = 0
    total_cost_usd = 0.0
    total_in_tok = total_out_tok = 0

    def _eval_one(case: dict):
        lab = labels.get(case["id"])
        if lab is None:
            return None
        inp = _build_input(case)
        try:
            times = []
            verdict = None
            for _ in range(repeats):
                t0 = time.perf_counter()
                verdict = verify_v2(inp, use_ai_judge=args.ai_judge)
                times.append((time.perf_counter() - t0) * 1000)
            assert verdict is not None
            return (case, lab, verdict, statistics.median(times), None)
        except Exception as exc:
            return (case, lab, None, 0.0, f"{type(exc).__name__}: {exc}")

    if args.workers > 1:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            eval_results = list(pool.map(_eval_one, cases))
    else:
        eval_results = [_eval_one(c) for c in cases]

    for item in eval_results:
        if item is None:
            continue
        case, lab, verdict, med_ms, err = item
        if err is not None or verdict is None:
            run_errors.append({"id": case["id"], "error": err})
            continue

        latencies.append(med_ms)
        total_cost_usd += float(verdict.judge_usage.get("cost_usd", 0.0) or 0.0)
        total_in_tok += int(verdict.judge_usage.get("input_tokens", 0) or 0)
        total_out_tok += int(verdict.judge_usage.get("output_tokens", 0) or 0)

        diff_text = case.get("diff_text", "")
        for a in verdict.criteria:
            for cit in a.citations:
                cited_total += 1
                if cit.path in diff_text and (not cit.snippet or cit.snippet[:40] in diff_text):
                    cited_valid += 1
                if cit.supports:
                    cited_supports += 1

        rows.append({
            "id": case["id"],
            "split": case["split"],
            "expected": lab["verdict"],
            "predicted": verdict.status,
            "critical": lab["critical"],
            "rule_trace": verdict.rule_trace,
            "needs_human_review": verdict.needs_human_review,
            "judge_used": verdict.judge_used,
            "judge_error": verdict.judge_usage.get("error"),
        })

    all_s = _score(rows)
    tun_s = _score([r for r in rows if r["split"] == "tuning"])
    hld_s = _score([r for r in rows if r["split"] == "heldout"])

    # Gate evaluation
    two_rev = label_counts.get("two_reviewer", 0)
    h_fac = hld_s["false_approvals_critical"]
    h_vp = hld_s["per_class"].get("verified", {})
    cit_rate = round(cited_valid / cited_total, 4) if cited_total else None
    gate_passed = (
        args.mode == "official"
        and two_rev >= PROPOSED_GATE["min_independent_cases"]
        and h_fac["of"] > 0
        and h_fac["count"] == 0
        and (cit_rate is not None and cit_rate >= PROPOSED_GATE["min_valid_citation_rate"])
        and ((h_vp.get("precision") or 0) >= PROPOSED_GATE["min_verified_precision"])
    )

    out = {
        "status": status_banner,
        "protocol": "v2-e2e-diff",
        "engine_version": ENGINE_VERSION,
        "ai_judge_enabled": args.ai_judge,
        "label_source": str(args.labels.relative_to(ROOT)) if args.mode == "exploratory" else "evals/independent/labels/",
        "label_counts": label_counts,
        "cases": len(cases),
        "scored": len(rows),
        "run_errors": run_errors,
        "all": all_s,
        "tuning": tun_s,
        "heldout": hld_s,
        "citations": {
            "cited": cited_total,
            "valid": cited_valid,
            "valid_rate": cit_rate,
            "entailing_supports": cited_supports,
            "entailment_rate": round(cited_supports / cited_total, 4) if cited_total else None,
        },
        "latency_ms_per_case": {
            "repeats": repeats,
            "p50": round(percentile(latencies, 0.5), 4),
            "p95": round(percentile(latencies, 0.95), 4),
            "max": round(max(latencies), 4) if latencies else 0.0,
        },
        "ai_cost": {
            "total_usd": round(total_cost_usd, 6),
            "input_tokens": total_in_tok,
            "output_tokens": total_out_tok,
        },
        "release_gate_passed": gate_passed,
        "release_gate_note": (
            "NOT_RELEASE_GATE: exploratory AI-draft labels only; human-reviewed blind holdout required."
            if args.mode == "exploratory"
            else ("PASSED" if gate_passed else "FAILED")
        ),
        "meta": {
            "date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
            "sha": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip(),
            "command": "python scripts/benchmark_v2.py " + " ".join(sys.argv[1:]),
        },
    }

    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        if args.mode == "exploratory":
            fname = "exploratory-v2-hybrid-ai-draft.json" if args.ai_judge else "exploratory-v2-ai-draft.json"
        else:
            fname = "official-v2-hybrid-benchmark.json" if args.ai_judge else "official-v2-benchmark.json"
        (args.out / fname).write_text(json.dumps(out, indent=2, default=str) + "\n")

    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
