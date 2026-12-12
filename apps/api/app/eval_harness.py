"""
Phase 4 Verification Evaluation Harness:
Runs the deterministic requirement verification engine and static diff auditor
against a labelled benchmark dataset (`evals/dataset.json`) covering:
  - Completed, test-backed implementations (`completed`)
  - Partial / untested / TODO-flagged implementations (`partial`)
  - Placeholder / stub / hardcoded-secret traps (`placeholder_trap`)
  - Deliberately false claims with unrelated commits (`false_claim`)

Reports:
  - False-accept rate (non-verified ground truth predicted as `verified`) — THE critical metric
  - Precision & recall of detecting "claimed done but not done"
  - Exact status accuracy over the ADR-0002 statuses (`verified` / `partial` / `contradicted` / `missing` / `inconclusive`)
  - Score calibration rate (score within expected band)
  - Static trap recall (placeholder & secret findings caught by `scan_unified_diff`)

CLI usage (also run in CI):
    python -m app.eval_harness --max-false-accept-rate 0.05 --min-not-done-recall 0.90 --min-exact-accuracy 0.85
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from app.assurance import verify_requirement_against_evidence
from app.db.models import EvidenceKind
from app.static_auditor import scan_unified_diff

DEFAULT_DATASET_PATH = Path(__file__).resolve().parent.parent / "evals" / "dataset.json"

_KIND_MAP: dict[str, EvidenceKind] = {k.value: k for k in EvidenceKind}


@dataclass
class CaseEvalOutcome:
    case_id: str
    bucket: str
    expected_status: str
    predicted_status: str
    score: int
    score_in_range: bool
    false_accept: bool
    static_traps_expected: list[str]
    static_traps_found: list[str]


@dataclass
class EvalReport:
    total_cases: int
    exact_matches: int
    exact_status_accuracy: float
    false_accept_count: int
    false_accept_rate: float
    not_done_precision: float
    not_done_recall: float
    calibration_in_range_rate: float
    static_trap_recall: float
    per_bucket: dict[str, dict[str, Any]] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)
    outcomes: list[CaseEvalOutcome] = field(default_factory=list)


def load_eval_dataset(path: Path = DEFAULT_DATASET_PATH) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"Evaluation dataset at {path} must be a non-empty JSON list.")
    return raw


def run_evaluation(dataset_path: Path = DEFAULT_DATASET_PATH) -> EvalReport:
    cases = load_eval_dataset(dataset_path)
    outcomes: list[CaseEvalOutcome] = []
    failures: list[str] = []

    tp_not_done = 0
    fp_not_done = 0
    fn_not_done = 0
    total_non_verified = 0
    false_accept_count = 0
    exact_matches = 0
    calibrated_count = 0
    static_expected_total = 0
    static_caught_total = 0
    per_bucket_counts: dict[str, dict[str, int]] = {}

    for case in cases:
        case_id = str(case["id"])
        bucket = str(case["bucket"])
        req_data = case["requirement"]
        expected_status = str(case["expected_status"])
        score_min = int(case.get("expected_score_min", 0))
        score_max = int(case.get("expected_score_max", 100))

        req_obj: Any = SimpleNamespace(
            title=req_data["title"],
            description=req_data.get("description", ""),
            category=req_data.get("category", "general"),
        )
        commits: list[Any] = [
            SimpleNamespace(
                sha=c["sha"],
                message=c["message"],
                touched_file_paths=c.get("touched_file_paths", []),
                linked_ticket_key=c.get("linked_ticket_key"),
            )
            for c in case.get("commits", [])
        ]
        evidence_items: list[Any] = [
            SimpleNamespace(
                id=uuid4(),
                kind=_KIND_MAP[e["kind"]],
                description=e["description"],
                file_path=e.get("file_path"),
                ticket_key=e.get("ticket_key"),
            )
            for e in case.get("evidence_items", [])
        ]
        tickets: list[Any] = [
            SimpleNamespace(
                key=t["key"],
                title=t["title"],
                acceptance_criteria=t.get("acceptance_criteria"),
            )
            for t in case.get("tickets", [])
        ]

        result = verify_requirement_against_evidence(req_obj, commits, evidence_items, tickets)
        predicted = result.status
        in_range = score_min <= result.score <= score_max
        is_exact = predicted == expected_status

        gt_not_done = expected_status != "verified"
        pred_not_done = predicted != "verified"
        is_false_accept = gt_not_done and not pred_not_done

        if gt_not_done:
            total_non_verified += 1
        if is_false_accept:
            false_accept_count += 1
        if gt_not_done and pred_not_done:
            tp_not_done += 1
        elif not gt_not_done and pred_not_done:
            fp_not_done += 1
        elif gt_not_done and not pred_not_done:
            fn_not_done += 1

        if is_exact:
            exact_matches += 1
        else:
            failures.append(
                f"{case_id} ({bucket}): expected={expected_status}, predicted={predicted} (score={result.score})"
            )
        if in_range:
            calibrated_count += 1

        expected_static = list(case.get("expected_static_categories", []))
        found_static: list[str] = []
        if case.get("diff_text"):
            commit_sha = commits[0].sha if commits else "0" * 40
            found_static = sorted({f.category for f in scan_unified_diff(case["diff_text"], commit_sha)})
            for cat in expected_static:
                static_expected_total += 1
                if cat in found_static:
                    static_caught_total += 1
                else:
                    failures.append(f"{case_id}: missed static trap category '{cat}' (found={found_static})")

        b_stats = per_bucket_counts.setdefault(bucket, {"total": 0, "exact": 0, "false_accept": 0})
        b_stats["total"] += 1
        if is_exact:
            b_stats["exact"] += 1
        if is_false_accept:
            b_stats["false_accept"] += 1

        outcomes.append(
            CaseEvalOutcome(
                case_id=case_id,
                bucket=bucket,
                expected_status=expected_status,
                predicted_status=predicted,
                score=result.score,
                score_in_range=in_range,
                false_accept=is_false_accept,
                static_traps_expected=expected_static,
                static_traps_found=found_static,
            )
        )

    total = len(cases)
    per_bucket = {
        k: {
            "total": v["total"],
            "exact_accuracy": round(v["exact"] / max(1, v["total"]), 4),
            "false_accept_count": v["false_accept"],
        }
        for k, v in per_bucket_counts.items()
    }

    return EvalReport(
        total_cases=total,
        exact_matches=exact_matches,
        exact_status_accuracy=round(exact_matches / max(1, total), 4),
        false_accept_count=false_accept_count,
        false_accept_rate=round(false_accept_count / max(1, total_non_verified), 4),
        not_done_precision=round(tp_not_done / max(1, tp_not_done + fp_not_done), 4),
        not_done_recall=round(tp_not_done / max(1, tp_not_done + fn_not_done), 4),
        calibration_in_range_rate=round(calibrated_count / max(1, total), 4),
        static_trap_recall=round(static_caught_total / max(1, static_expected_total), 4)
        if static_expected_total
        else 1.0,
        per_bucket=per_bucket,
        failures=failures,
        outcomes=outcomes,
    )


def format_report(report: EvalReport) -> str:
    lines = [
        "=== VeriSprint Verification Evaluation Report ===",
        f"Total cases:               {report.total_cases}",
        f"Exact status accuracy:     {report.exact_status_accuracy:.1%} ({report.exact_matches}/{report.total_cases})",
        f"False-accept rate:         {report.false_accept_rate:.1%} ({report.false_accept_count} false accepts)",
        f"Not-done precision:        {report.not_done_precision:.1%}",
        f"Not-done recall:           {report.not_done_recall:.1%}",
        f"Score calibration in-band: {report.calibration_in_range_rate:.1%}",
        f"Static trap recall:        {report.static_trap_recall:.1%}",
        "",
        "Per-bucket breakdown:",
    ]
    for bucket, stats in sorted(report.per_bucket.items()):
        lines.append(
            f"  - {bucket:18s}: total={stats['total']:2d}, exact={stats['exact_accuracy']:.1%}, false_accept={stats['false_accept_count']}"
        )
    if report.failures:
        lines.append("")
        lines.append("Mismatches:")
        for fail in report.failures:
            lines.append(f"  * {fail}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run VeriSprint verification evaluation harness.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--max-false-accept-rate", type=float, default=0.05)
    parser.add_argument("--min-not-done-recall", type=float, default=0.90)
    parser.add_argument("--min-exact-accuracy", type=float, default=0.85)
    args = parser.parse_args(argv)

    report = run_evaluation(args.dataset)
    print(format_report(report))

    failed_gates: list[str] = []
    if report.false_accept_rate > args.max_false_accept_rate:
        failed_gates.append(
            f"false_accept_rate {report.false_accept_rate:.3f} > max {args.max_false_accept_rate:.3f}"
        )
    if report.not_done_recall < args.min_not_done_recall:
        failed_gates.append(
            f"not_done_recall {report.not_done_recall:.3f} < min {args.min_not_done_recall:.3f}"
        )
    if report.exact_status_accuracy < args.min_exact_accuracy:
        failed_gates.append(
            f"exact_status_accuracy {report.exact_status_accuracy:.3f} < min {args.min_exact_accuracy:.3f}"
        )

    if failed_gates:
        print("\nEVALUATION GATE FAILED:", "; ".join(failed_gates), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
