"""Versioned end-to-end evaluation protocol for verification engine v3 (ADR-0008).

Protocol `v3-e2e-1`. The engine receives exactly what production gives it (requirement,
diff, repository snapshot, claims, executed test results, authorised runtime results) and
nothing else: labels, critical flags, reviewer notes and design keys are loaded *after* the
prediction, by this script, and are never passed to the engine.

Corpora
  dev      evals/v3/dev/cases.json — 24 multi-file cases with repository context, written by the
           engine's designer. Labels (designer_labels.csv) are NOT independent: development only.
  legacy   evals/independent/cases.json — the original 100 synthetic cases under their original
           input boundary (diff text + commit messages + ticket titles; no repository snapshot, so the
           snapshot is marked incomplete). Scored against the AI-draft labels (NOT ground truth).
           Tuning and held-out splits are reported separately; held-out case text is never printed.
  holdout  evals/v3/holdout/ — the fresh, repository-separated, human-labelled blind set. Scored
           only by scripts/v3_release_gate.py, after labels are sealed.

Every report is marked NOT_RELEASE_GATE: none of these corpora is an independent human-reviewed
blind evaluation.

Usage:
    python scripts/benchmark_v3.py --corpus dev
    python scripts/benchmark_v3.py --corpus legacy --out ../../docs/transformation/benchmark
    python scripts/benchmark_v3.py --corpus dev --ai --max-usd 2.00   # spends money; capped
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
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.verification.v3 import ENGINE_STATUS, ENGINE_VERSION
from app.verification.v3.changes import materialise, parse_diff
from app.verification.v3.model import (
    RepoSnapshot,
    RuntimeObservation,
    TestRunResult,
    VerificationBundle,
)
from app.verification.v3.pipeline import EngineOptions, verify

PROTOCOL = "v3-e2e-1"
DEV = ROOT / "evals" / "v3" / "dev"
INDEP = ROOT / "evals" / "independent"
DRAFT_LABELS = INDEP / "ai_drafts" / "benchmark_handoff" / "VeriSprint_reviewer_a_AI_draft.csv"
LEGACY_LABEL_SPACE = {"blocked": "inconclusive"}   # legacy labels have no `blocked`
FAULT_STAGES = ["parse_diff", "materialise", "index", "reachability", "flags", "placeholders", "dependencies",
                "tests", "linking", "provenance", "requirements", "relevance", "call_closure", "api_wiring"]


def _v2_metrics():
    spec = importlib.util.spec_from_file_location("benchmark_v2", ROOT / "scripts" / "benchmark_v2.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


# --- inputs (no labels) ------------------------------------------------------------------------
def dev_bundle(case: dict) -> VerificationBundle:
    r = case["requirement"]
    snap = case.get("snapshot") or {}
    return VerificationBundle(
        title=r["title"], description=r.get("description", ""), category=r.get("category", "general"),
        acceptance_criteria=list(r.get("acceptance_criteria") or []), diff_text=case["diff_text"],
        snapshot=RepoSnapshot(files=dict(snap.get("files") or {}), complete=bool(snap.get("complete"))),
        claims=list(case.get("claims") or []),
        test_runs=[TestRunResult(**t) for t in case.get("test_runs") or []],
        runtime=[RuntimeObservation(**o) for o in case.get("runtime") or []],
        history_nonempty=case.get("history_nonempty", True), diff_complete=case.get("diff_complete", True),
    )


def legacy_bundle(case: dict) -> VerificationBundle:
    """The original benchmark's boundary: diff text and claims only; no repository is available."""
    r = case["requirement"]
    claims = [c.get("message", "") for c in case.get("commits", []) if c.get("message")]
    claims += [t.get("title", "") for t in case.get("tickets", []) if t.get("title")]
    return VerificationBundle(
        title=r["title"], description=r.get("description", ""), category=r.get("category", "general"),
        acceptance_criteria=list(r.get("acceptance_criteria") or []), diff_text=case.get("diff_text", ""),
        snapshot=RepoSnapshot(files={}, complete=False), claims=claims,
        history_nonempty=bool(case.get("commits") or case.get("evidence_items")),
    )


def load_corpus(name: str) -> tuple[list[dict], callable]:
    if name == "dev":
        return json.loads((DEV / "cases.json").read_text()), dev_bundle
    if name == "legacy":
        return json.loads((INDEP / "cases.json").read_text()), legacy_bundle
    raise SystemExit(f"unknown corpus {name}")


# --- labels (loaded after prediction, never given to the engine) ----------------------------------
def load_labels(name: str, ids: list[str]) -> tuple[dict[str, dict], str]:
    path = DEV / "designer_labels.csv" if name == "dev" else DRAFT_LABELS
    source = "designer (not independent)" if name == "dev" else "AI draft (not human ground truth)"
    out: dict[str, dict] = {}
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            if row["case_id"] in ids:
                out[row["case_id"]] = {"verdict": row["verdict"].strip().lower(),
                                       "critical": row["critical"].strip().lower() == "y"}
    return out, source


# --- independent citation re-check ---------------------------------------------------------------
def recheck_citations(bundle: VerificationBundle, verdict) -> tuple[int, int]:
    """Re-validate every citation against the inputs with code separate from the engine's provenance stage:
    the cited line of the post-change file must contain the cited snippet."""
    ws = materialise(parse_diff(bundle.diff_text), bundle.snapshot)
    total = ok = 0
    for cr in verdict.criteria:
        for c in cr.citations:
            total += 1
            fv = ws.files.get(c.path)
            if fv is None or c.line_start < 1:
                continue
            text = "\n".join(fv.line(n) for n in range(c.line_start, c.line_end + 1))
            snippet = (c.snippet or "").strip()
            if snippet and snippet[:80] in text:
                ok += 1
    return ok, total


def run(corpus: str, *, use_ai: bool, max_usd: float, faults: bool) -> dict:
    cases, to_bundle = load_corpus(corpus)
    ids = [c["id"] for c in cases]
    spent = 0.0
    rows, stage_ms, latencies = [], defaultdict(list), []
    cit_ok = cit_total = 0
    satisfied_with_support = satisfied_total = 0
    relevance_counts: Counter[str] = Counter()          # cited implementation lines, by relevance label
    satisfied_relevant = 0
    verified_levels: Counter[str] = Counter()           # evidence level of each `verified` prediction
    ai_calls = ai_in = ai_out = ai_rejected = 0
    ai_errors: Counter[str] = Counter()
    for case in cases:
        bundle = to_bundle(case)
        remaining = max(0.0, max_usd - spent)
        opts = EngineOptions(use_ai=use_ai and remaining > 0, ai_budget_usd=min(0.5, remaining))
        t0 = time.perf_counter()
        v = verify(bundle, opts)
        latencies.append((time.perf_counter() - t0) * 1000)
        for s in v.stages:
            stage_ms[s.name].append(s.ms)
        spent += v.ai.cost_usd
        ai_calls += v.ai.calls
        ai_in += v.ai.input_tokens
        ai_out += v.ai.output_tokens
        ai_rejected += v.ai.rejected_quotes
        ai_errors.update(e.split(":")[0] for e in v.ai.errors)
        ok, total = recheck_citations(bundle, v)
        cit_ok += ok
        cit_total += total
        for cr in v.criteria:
            if cr.status == "satisfied":
                satisfied_total += 1
                satisfied_with_support += any(c.entailment == "supports" and c.valid for c in cr.citations)
                satisfied_relevant += cr.evidence_relevance == "relevant"
            relevance_counts.update(c.relevance or "none" for c in cr.citations if c.role == "implementation")
        if v.status == "verified":
            verified_levels[v.evidence_level] += 1
        rows.append({"id": case["id"], "split": case.get("split", "dev"), "engine_status": v.status,
                     "predicted": LEGACY_LABEL_SPACE.get(v.status, v.status) if corpus == "legacy" else v.status,
                     "confidence": v.confidence, "trace": v.rule_trace, "needs_review": v.needs_human_review,
                     "failed_stages": [s.name for s in v.stages if not s.ok], "ai_cost_usd": round(v.ai.cost_usd, 6)})

    labels, label_source = load_labels(corpus, ids)
    for r in rows:
        lab = labels.get(r["id"])
        r["expected"] = lab["verdict"] if lab else None
        r["critical"] = lab["critical"] if lab else False
    scored = [r for r in rows if r["expected"]]
    m = _v2_metrics()
    if corpus == "dev":
        # dev labels may be `blocked`; the v2 scorer only knows legacy statuses, so extend its list.
        m.STATUSES = [*m.STATUSES, "blocked"]
    splits = {"all": m._score(scored)}
    if corpus == "legacy":
        splits["tuning"] = m._score([r for r in scored if r["split"] == "tuning"])
        splits["heldout"] = m._score([r for r in scored if r["split"] == "heldout"])

    fault_summary = None
    if faults:
        fault_summary = fault_injection(cases, to_bundle)

    return {
        "protocol": PROTOCOL, "engine_version": ENGINE_VERSION, "engine_status": ENGINE_STATUS, "corpus": corpus,
        "release_gate": "NOT_RELEASE_GATE", "label_source": label_source,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": _git_rev(), "cases": len(cases), "labelled": len(scored),
        "metrics": splits,
        "citations": {"independently_valid": cit_ok, "total": cit_total,
                      "rate": round(cit_ok / cit_total, 4) if cit_total else None},
        "entailment": {"satisfied_criteria": satisfied_total, "with_valid_supporting_citation": satisfied_with_support,
                       "with_relevant_evidence": satisfied_relevant},
        # Deterministic relevance labels (relevance.py). Not validated against human relevance judgements yet.
        "relevance": {"implementation_citations": dict(sorted(relevance_counts.items()))},
        "evidence_levels_of_verified": dict(sorted(verified_levels.items())),
        "latency_ms": {"p50": round(statistics.median(latencies), 2), "p95": round(m.percentile(latencies, 0.95), 2),
                       "max": round(max(latencies), 2),
                       "per_stage_p95": {k: round(m.percentile(v, 0.95), 3) for k, v in sorted(stage_ms.items())}},
        "ai": {"enabled": use_ai, "calls": ai_calls, "input_tokens": ai_in, "output_tokens": ai_out,
               "cost_usd": round(spent, 4), "cap_usd": max_usd if use_ai else 0, "rejected_quotes": ai_rejected,
               "errors": dict(ai_errors)},
        "failure_handling": fault_summary,
        "rows": rows,
    }


def fault_injection(cases: list[dict], to_bundle) -> dict:
    """Every stage failure must end in blocked/inconclusive/contradicted, never verified."""
    outcomes: Counter[str] = Counter()
    unsafe: list[str] = []
    for case in cases:
        for stage in FAULT_STAGES:
            v = verify(to_bundle(case), EngineOptions(fault_injection={stage: RuntimeError("injected")}))
            outcomes[v.status] += 1
            if v.status == "verified":
                unsafe.append(f"{case['id']}:{stage}")
    return {"runs": sum(outcomes.values()), "outcomes": dict(outcomes), "verified_under_fault": unsafe}


def _git_rev() -> str | None:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:  # noqa: BLE001 — git metadata is optional in reports
        return None


def markdown(rep: dict) -> str:
    out = [f"# Engine v3 benchmark — corpus `{rep['corpus']}` ({rep['release_gate']})", "",
           (f"- Protocol `{rep['protocol']}`, engine `{rep['engine_version']}` ({rep['engine_status']}), "
            f"commit `{rep['git_commit']}`, generated {rep['generated_at']}"),
           f"- Labels: **{rep['label_source']}** — these numbers are not an independent evaluation.", "",
           "| split | n | agreement | false approvals | critical false approvals | verified precision | abstention |",
           "|---|---|---|---|---|---|---|"]
    for name, s in rep["metrics"].items():
        vp = s["per_class"].get("verified", {}).get("precision")
        out.append(f"| {name} | {s['n']} | {s['accuracy']} | {s['false_approvals']['count']}/{s['false_approvals']['of']} "
                   f"| {s['false_approvals_critical']['count']}/{s['false_approvals_critical']['of']} | {vp} "
                   f"| {s['abstention']['count']}/{s['abstention']['of']} |")
    out += ["", "Per-class (all):", "", "| class | support | predicted | precision | recall | F1 |", "|---|---|---|---|---|---|"]
    for k, pc in rep["metrics"]["all"]["per_class"].items():
        out.append(f"| {k} | {pc['support']} | {pc['predicted']} | {pc['precision']} | {pc['recall']} | {pc['f1']} |")
    c, e, lat, ai = rep["citations"], rep["entailment"], rep["latency_ms"], rep["ai"]
    out += ["", f"- Citations independently re-validated: {c['independently_valid']}/{c['total']} ({c['rate']})",
            (f"- Satisfied criteria with a valid supporting citation: {e['with_valid_supporting_citation']}/"
             f"{e['satisfied_criteria']}; with relevant evidence (relevance.py): "
             f"{e.get('with_relevant_evidence', 0)}/{e['satisfied_criteria']}"),
            ("- Implementation citations by relevance: "
             + ", ".join(f"{k} {n}" for k, n in rep.get("relevance", {}).get("implementation_citations", {}).items())),
            ("- Evidence level of each `verified` prediction: "
             + (", ".join(f"{k} {n}" for k, n in rep.get("evidence_levels_of_verified", {}).items()) or "none")),
            f"- Latency: p50 {lat['p50']} ms, p95 {lat['p95']} ms, max {lat['max']} ms",
            (f"- AI: enabled={ai['enabled']}, calls={ai['calls']}, cost ${ai['cost_usd']} (cap ${ai['cap_usd']}), "
             f"rejected quotes {ai['rejected_quotes']}, errors {ai['errors']}")]
    if rep["failure_handling"]:
        f = rep["failure_handling"]
        out.append(f"- Fault injection: {f['runs']} runs, outcomes {f['outcomes']}, verified under fault: "
                   f"{len(f['verified_under_fault'])}")
    out += ["", "Confusion (expected->predicted): " + ", ".join(f"{k}: {v}" for k, v in
                                                               rep["metrics"]["all"]["confusion"].items())]
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", choices=["dev", "legacy"], default="dev")
    ap.add_argument("--ai", action="store_true", help="enable AI entailment (spends money)")
    ap.add_argument("--max-usd", type=float, default=0.0, help="hard cap on AI spend for the whole run")
    ap.add_argument("--no-faults", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.ai and args.max_usd <= 0:
        raise SystemExit("--ai requires --max-usd > 0")
    rep = run(args.corpus, use_ai=args.ai, max_usd=args.max_usd, faults=not args.no_faults)
    md = markdown(rep)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        stem = f"engine-v3-{args.corpus}{'-ai' if args.ai else ''}"
        public = dict(rep)
        if args.corpus == "legacy":   # never write held-out case details, only aggregates and ids
            public["rows"] = [{k: r[k] for k in ("id", "split", "predicted", "expected", "critical")}
                              for r in rep["rows"]]
        (args.out / f"{stem}.json").write_text(json.dumps(public, indent=2) + "\n")
        (args.out / f"{stem}.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
