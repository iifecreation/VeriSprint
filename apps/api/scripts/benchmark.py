"""Phase 3 benchmark: engine evaluation and measured costs of one journey.

Part A (no database): runs the verdict engine over the labelled dataset and
reports per-class precision/recall with Wilson 95% intervals, false approvals
and rejections, abstention, citation validity and per-case latency.

Part B (needs DATABASE_URL): runs one repository-to-report journey through the
real API in-process against synthetic data in a throwaway workspace:
baseline upload -> confirm -> verify -> static audit -> report version -> PDF.
Each step is timed (wall and process CPU) over several iterations, and the
cost of every run comes from the assurance_audit_runs rows the API wrote.
Everything it creates is deleted at the end.

    python scripts/benchmark.py --iterations 5 --out ../../docs/transformation/benchmark

No model calls are made: the verify and audit paths are deterministic. Unit
costs are the platform's configured rates (app/cost_accounting.py), not
provider invoices.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.assurance import verify_requirement_against_evidence  # noqa: E402
from app.db.models import EvidenceKind  # noqa: E402
from app.eval_harness import DEFAULT_DATASET_PATH, load_eval_dataset  # noqa: E402

STATUSES = ["verified", "partial", "contradicted", "missing", "inconclusive", "unverifiable"]
ABSTAIN = {"inconclusive", "unverifiable"}
PROPOSED_GATE = {  # 03_QA_SECURITY_ACCEPTANCE.md, "Engine evaluation"
    "min_independent_cases": 100,
    "max_false_approvals_critical_heldout": 0,
    "min_valid_citation_rate": 0.95,
    "min_verified_precision": 0.90,
}


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """Wilson score interval; None when n == 0."""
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


def _case_inputs(case: dict):
    req = SimpleNamespace(title=case["requirement"]["title"], description=case["requirement"].get("description", ""),
                          category=case["requirement"].get("category", "general"),
                          acceptance_criteria=case["requirement"].get("acceptance_criteria"))
    commits = [SimpleNamespace(sha=c["sha"], message=c["message"], touched_file_paths=c.get("touched_file_paths", []),
                               linked_ticket_key=c.get("linked_ticket_key")) for c in case.get("commits", [])]
    kinds = {k.value: k for k in EvidenceKind}
    evidence = [SimpleNamespace(id=uuid4(), kind=kinds[e["kind"]], description=e["description"], file_path=e.get("file_path"),
                                ticket_key=e.get("ticket_key")) for e in case.get("evidence_items", [])]
    tickets = [SimpleNamespace(key=t["key"], title=t["title"], acceptance_criteria=t.get("acceptance_criteria"))
               for t in case.get("tickets", [])]
    findings = [SimpleNamespace(**f) for f in case.get("findings", [])]
    return req, commits, evidence, tickets, findings


def engine_evaluation(dataset_path: Path, repeats: int) -> dict:
    cases = load_eval_dataset(dataset_path)
    confusion: Counter[tuple[str, str]] = Counter()
    latencies_ms: list[float] = []
    cited = valid = 0
    rows = []
    for case in cases:
        req, commits, evidence, tickets, _ = _case_inputs(case)
        known = {str(e.id) for e in evidence}
        times = []
        result = None
        for _ in range(repeats):
            t0 = time.perf_counter()
            result = verify_requirement_against_evidence(req, commits, evidence, tickets)
            times.append((time.perf_counter() - t0) * 1000)
        assert result is not None
        latencies_ms.append(statistics.median(times))
        cited += len(result.evidence_item_ids)
        valid += sum(1 for i in result.evidence_item_ids if i in known)
        confusion[(case["expected_status"], result.status)] += 1
        rows.append({"id": case["id"], "bucket": case["bucket"], "expected": case["expected_status"],
                     "predicted": result.status, "relabelled": "previous_expected_status" in case})

    n = len(cases)
    per_class = {}
    for s in STATUSES:
        tp = confusion[(s, s)]
        pred = sum(v for (e, p), v in confusion.items() if p == s)
        actual = sum(v for (e, p), v in confusion.items() if e == s)
        if not pred and not actual:
            continue
        per_class[s] = {"support": actual, "predicted": pred,
                        "precision": round(tp / pred, 4) if pred else None, "precision_ci95": wilson(tp, pred),
                        "recall": round(tp / actual, 4) if actual else None, "recall_ci95": wilson(tp, actual)}
    not_verified = [r for r in rows if r["expected"] != "verified"]
    verified = [r for r in rows if r["expected"] == "verified"]
    false_approvals = sum(1 for r in not_verified if r["predicted"] == "verified")
    false_rejections = sum(1 for r in verified if r["predicted"] != "verified")
    abstained = sum(1 for r in rows if r["predicted"] in ABSTAIN)
    relabelled = sum(1 for r in rows if r["relabelled"])
    return {
        "dataset": str(dataset_path.relative_to(ROOT)), "cases": n, "author_relabelled_cases": relabelled,
        "independently_labelled": False,
        "buckets": dict(Counter(r["bucket"] for r in rows)),
        "confusion": {f"{e}->{p}": v for (e, p), v in sorted(confusion.items())},
        "per_class": per_class,
        "false_approvals": {"count": false_approvals, "of": len(not_verified),
                            "rate_ci95": wilson(false_approvals, len(not_verified))},
        "false_rejections": {"count": false_rejections, "of": len(verified),
                             "rate_ci95": wilson(false_rejections, len(verified))},
        "abstention": {"count": abstained, "of": n, "rate_ci95": wilson(abstained, n)},
        "citations": {"cited": cited, "valid": valid, "valid_rate": round(valid / cited, 4) if cited else None},
        "latency_ms_per_case": {"repeats": repeats, "p50": round(percentile(latencies_ms, 0.5), 4),
                                "p95": round(percentile(latencies_ms, 0.95), 4), "max": round(max(latencies_ms), 4)},
        "cost_usd_per_case": 0.0,
        "mismatches": [r for r in rows if r["expected"] != r["predicted"]],
    }


# --- Part B: journey ----------------------------------------------------------

AREAS = ["checkout", "refunds", "invoices", "webhooks", "exports", "search", "onboarding", "billing", "audit",
         "roles", "sessions", "uploads", "reports", "alerts", "teams", "settings", "imports", "sharing", "comments",
         "tags", "filters", "avatars", "digests", "quotas", "tokens", "backups", "retention", "payouts", "coupons",
         "receipts"]


def synthetic_spec(n_reqs: int) -> str:
    lines = ["# Synthetic benchmark product", ""]
    for i, area in enumerate(AREAS[:n_reqs]):
        lines += [f"- {area.capitalize()} module {i}: users manage {area} records",
                  f"  - Creating a {area} record persists it", f"  - Listing {area} records is paginated"]
    return "\n".join(lines) + "\n"


async def journey(iterations: int, n_reqs: int, n_noise_commits: int) -> dict:
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import text

    from app.auth.security import create_access_token
    from app.db.models import (
        AssuranceAuditRun, Commit, EvidenceItem, Repo, User, UserRole, Workspace, WorkspacePlanTier,
    )
    from app.db.session import AsyncSessionLocal
    from app.main import app

    spec = importlib.util.spec_from_file_location("bench_conftest", ROOT / "tests" / "conftest.py")
    assert spec and spec.loader
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)

    steps: dict[str, list[tuple[float, float]]] = {}
    run_costs: list[dict] = []
    verified_counts: list[int] = []
    pdf_bytes: list[int] = []
    async with AsyncSessionLocal() as db:
        n = int(time.time() * 1000) % 10**9
        ws = Workspace(name="benchmark-synthetic", github_installation_id=n, account_login=f"bench-{n}",
                       plan_tier=WorkspacePlanTier.ENTERPRISE, trial_ends_at=datetime.now(UTC) + timedelta(days=1))
        db.add(ws)
        await db.flush()
        repo = Repo(workspace_id=ws.id, github_repo_id=n, full_name=f"bench/synthetic-{n}")
        user = User(github_id=n, email=f"bench-{n}@example.com", role=UserRole.OWNER, workspace_id=ws.id)
        db.add_all([repo, user])
        await db.flush()
        now = datetime.now(UTC)
        # Half the areas implemented with tests, a quarter without tests, a
        # quarter a stub only; the rest of history is unrelated noise.
        for i, area in enumerate(AREAS[:n_reqs]):
            c = Commit(repo_id=repo.id, sha=f"{i:040x}", author_github_login="dev", message=f"Work on {area} module",
                       committed_at=now - timedelta(hours=i + 1), raw_diff_object_key=f"bench/{i}",
                       touched_file_paths=[f"app/{area}.py", f"tests/test_{area}.py"])
            db.add(c)
            await db.flush()
            kind = i % 4
            if kind in (0, 1):
                db.add(EvidenceItem(commit_id=c.id, kind=EvidenceKind.SUMMARY, file_path=f"app/{area}.py", metadata_json={},
                                    description=f"Creating a {area} record persists it; listing {area} records is paginated"))
                db.add(EvidenceItem(commit_id=c.id, kind=EvidenceKind.TEST_ADDED, file_path=f"tests/test_{area}.py",
                                    metadata_json={}, description=f"Tests creating and listing {area} records"))
            elif kind == 2:
                db.add(EvidenceItem(commit_id=c.id, kind=EvidenceKind.SUMMARY, file_path=f"app/{area}.py", metadata_json={},
                                    description=f"Creating a {area} record persists it"))
            else:
                db.add(EvidenceItem(commit_id=c.id, kind=EvidenceKind.TODO_FOUND, file_path=f"app/{area}.py",
                                    metadata_json={}, description=f"{area} module handler is a stub"))
        for j in range(n_noise_commits):
            db.add(Commit(repo_id=repo.id, sha=f"f{j:039x}", author_github_login="dev", message=f"Refactor footer styles {j}",
                          committed_at=now - timedelta(days=2, minutes=j), raw_diff_object_key=f"bench/n{j}",
                          touched_file_paths=[f"web/styles/footer{j}.css"]))
        await db.commit()
        ws_id, repo_id = ws.id, repo.id
        token = create_access_token(user_id=user.id, workspace_id=ws.id, role=user.role.value,
                                    token_version=user.token_version)

    h = {"Authorization": f"Bearer {token}"}
    source = synthetic_spec(n_reqs)

    async def timed(name: str, coro):
        c0, w0 = time.process_time(), time.perf_counter()
        r = await coro
        steps.setdefault(name, []).append(((time.perf_counter() - w0) * 1000, (time.process_time() - c0) * 1000))
        if r.status_code >= 400:
            raise RuntimeError(f"{name} failed: {r.status_code} {r.text[:300]}")
        return r

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://bench") as c:
            for it in range(iterations):
                p = (await timed("create_project", c.post("/assurance/projects", headers=h, json={
                    "repo_id": str(repo_id), "name": f"Bench {it}"}))).json()
                b = (await timed("upload_baseline", c.post(f"/assurance/projects/{p['id']}/baselines", headers=h,
                                                           json={"source_text": source, "source_name": "spec.md"}))).json()
                await timed("confirm_baseline", c.post(f"/assurance/baselines/{b['id']}/confirm", headers=h,
                                                       json={"lock_version": b["lock_version"]}))
                v = (await timed("verify", c.post(f"/assurance/projects/{p['id']}/verify", headers=h))).json()
                verified_counts.append(v["coverage"]["verified"])
                await timed("static_audit", c.post(f"/assurance/projects/{p['id']}/audit", headers=h))
                rep = (await timed("report_version", c.post(f"/assurance/projects/{p['id']}/reports", headers=h))).json()
                pdf = await timed("export_pdf", c.get(f"/reports/{rep['id']}/export?format=pdf", headers=h))
                pdf_bytes.append(len(pdf.content))
                await timed("project_detail", c.get(f"/assurance/projects/{p['id']}", headers=h))
                last_coverage = v["coverage"]
        async with AsyncSessionLocal() as db:
            from sqlalchemy import select
            rows = (await db.execute(select(AssuranceAuditRun).where(AssuranceAuditRun.workspace_id == ws_id))).scalars().all()
            for r in rows:
                run_costs.append({"run_type": r.run_type, "duration_ms": r.duration_ms, "cost_usd": r.estimated_cost_usd,
                                  "commits_scanned": r.commits_scanned, "status": r.status})
    finally:
        async with AsyncSessionLocal() as db:
            for stmt in conf._CLEANUP_JOINED_DELETES:
                await db.execute(text(stmt), {"w": ws_id})
            for table in conf._CLEANUP_TABLES_BY_REPO:
                await db.execute(text(f"DELETE FROM {table} WHERE repo_id IN (SELECT id FROM repos WHERE workspace_id = :w)"),  # noqa: S608 fixed internal list
                                 {"w": ws_id})
            await db.execute(text("UPDATE repos SET service_id = NULL WHERE workspace_id = :w"), {"w": ws_id})
            for table in conf._CLEANUP_TABLES_BY_WORKSPACE:
                await db.execute(text(f"DELETE FROM {table} WHERE workspace_id = :w"), {"w": ws_id})  # noqa: S608
            await db.execute(text("DELETE FROM repos WHERE workspace_id = :w"), {"w": ws_id})
            await db.execute(text("DELETE FROM workspaces WHERE id = :w"), {"w": ws_id})
            await db.commit()
            left = (await db.execute(text("SELECT count(*) FROM workspaces WHERE id = :w"), {"w": ws_id})).scalar()

    by_type: dict[str, list[dict]] = {}
    for r in run_costs:
        by_type.setdefault(r["run_type"], []).append(r)
    verify_costs = [r["cost_usd"] for r in by_type.get("requirement_verify", [])]
    journey_cost = sum(r["cost_usd"] for r in run_costs) / max(1, iterations)
    mean_verified = statistics.mean(verified_counts) if verified_counts else 0
    return {
        "synthetic_repo": {"requirements": n_reqs, "criteria_per_requirement": 2, "implemented_commits": n_reqs,
                           "noise_commits": n_noise_commits, "design": "1/2 implemented+tested, 1/4 untested, 1/4 stub"},
        "iterations": iterations,
        "coverage_last_iteration": last_coverage,
        "steps_ms": {k: {"n": len(v), "wall_p50": round(percentile([w for w, _ in v], .5), 1),
                         "wall_p95": round(percentile([w for w, _ in v], .95), 1),
                         "cpu_p50": round(percentile([cpu for _, cpu in v], .5), 1)} for k, v in steps.items()},
        "runs": {k: {"n": len(v), "mean_duration_ms": round(statistics.mean(r["duration_ms"] for r in v), 1),
                     "mean_cost_usd": round(statistics.mean(r["cost_usd"] for r in v), 8)} for k, v in by_type.items()},
        "journey_cost_usd": round(journey_cost, 8),
        "cost_per_verified_requirement_usd": round(statistics.mean(verify_costs) / mean_verified, 8)
        if verify_costs and mean_verified else None,
        "journey_cost_per_verified_requirement_usd": round(journey_cost / mean_verified, 8) if mean_verified else None,
        "pdf_bytes_p50": int(percentile([float(x) for x in pdf_bytes], .5)) if pdf_bytes else None,
        "llm_tokens": 0,
        "cleanup_workspaces_left": left,
    }


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False).stdout.strip()


def render_markdown(res: dict) -> str:
    a, m = res["engine"], res["meta"]
    gate = res["gate"]
    out = [f"# Phase 3 benchmark — {m['date']}", "",
           f"- Commit: `{m['sha']}`{' (uncommitted changes present)' if m['dirty'] else ''}",
           f"- Environment: {m['machine']}; Python {m['python']}; {m['database']}",
           f"- Command: `{m['command']}`", "",
           "## Verdict against the proposed engine gate", "",
           "| Check | Required | Measured | Result |", "|---|---|---|---|"]
    for row in gate:
        out.append(f"| {row['check']} | {row['required']} | {row['measured']} | **{row['result']}** |")
    out += ["", "Zero observed errors on a small sample is not zero risk; read the intervals.", "",
            "## A. Engine evaluation", "",
            f"Dataset `{a['dataset']}`: {a['cases']} cases, buckets {a['buckets']}. "
            f"{a['author_relabelled_cases']} cases were relabelled by the author for ADR-0002; no case was labelled "
            "independently, and there is no held-out split by repository.", "",
            "| Class | Support | Predicted | Precision (95% CI) | Recall (95% CI) |", "|---|---|---|---|---|"]
    for k, v in a["per_class"].items():
        out.append(f"| {k} | {v['support']} | {v['predicted']} | {v['precision']} {v['precision_ci95']} | "
                   f"{v['recall']} {v['recall_ci95']} |")
    fa, fr, ab = a["false_approvals"], a["false_rejections"], a["abstention"]
    out += ["",
            f"- False approvals: {fa['count']}/{fa['of']} (95% CI {fa['rate_ci95']})",
            f"- False rejections: {fr['count']}/{fr['of']} (95% CI {fr['rate_ci95']})",
            f"- Abstention (inconclusive/unverifiable): {ab['count']}/{ab['of']} (95% CI {ab['rate_ci95']})",
            f"- Citations: {a['citations']['valid']}/{a['citations']['cited']} cited evidence IDs exist in the case input",
            f"- Latency per case (median of {a['latency_ms_per_case']['repeats']} runs): p50 "
            f"{a['latency_ms_per_case']['p50']} ms, p95 {a['latency_ms_per_case']['p95']} ms",
            "- Cost per case: $0 in model fees (no model call); compute is in part B.", ""]
    if "journey" in res:
        j = res["journey"]
        out += ["## B. Repository-to-report journey (measured)", "",
                f"Synthetic repository: {j['synthetic_repo']}. {j['iterations']} iterations through the API in-process "
                f"(ASGI, no network hop) against local PostgreSQL. Coverage on the last iteration: {j['coverage_last_iteration']}.",
                "", "| Step | n | Wall p50 ms | Wall p95 ms | CPU p50 ms |", "|---|---|---|---|---|"]
        for k, v in j["steps_ms"].items():
            out.append(f"| {k} | {v['n']} | {v['wall_p50']} | {v['wall_p95']} | {v['cpu_p50']} |")
        out += ["", "| Run type (recorded by the API) | n | Mean duration ms | Mean cost USD |", "|---|---|---|---|"]
        for k, v in j["runs"].items():
            out.append(f"| {k} | {v['n']} | {v['mean_duration_ms']} | {v['mean_cost_usd']} |")
        out += ["",
                f"- Cost of one journey (all recorded runs): ${j['journey_cost_usd']}",
                f"- Verify cost per verified requirement: ${j['cost_per_verified_requirement_usd']}",
                f"- Journey cost per verified requirement: ${j['journey_cost_per_verified_requirement_usd']}",
                f"- PDF size p50: {j['pdf_bytes_p50']} bytes; model tokens: {j['llm_tokens']}",
                f"- Cleanup: {j['cleanup_workspaces_left']} benchmark workspaces left", ""]
    ind = res.get("independent")
    if ind is not None:
        c = ind["labels"]
        out += ["## C. Independent set (human labels)", "",
                f"Labelled {c['final']}/{c['cases']} ({c['two_reviewer']} by two reviewers); {c['disputed']} disputed "
                f"without a resolution; {len(ind['errors'])} label errors.", ""]
        for name in ("heldout", "tuning", "all"):
            sc = ind.get(name)
            if not sc or not sc["n"]:
                continue
            fa, fac = sc["false_approvals"], sc["false_approvals_critical"]
            out += [f"### {name} (n={sc['n']})", "",
                    f"- Agreement with labels: {sc['exact']}/{sc['n']} (95% CI {sc['exact_ci95']})",
                    f"- False approvals: {fa['count']}/{fa['of']} (CI {fa['rate_ci95']}); on critical cases "
                    f"{fac['count']}/{fac['of']} (CI {fac['rate_ci95']})",
                    f"- False rejections: {sc['false_rejections']['count']}/{sc['false_rejections']['of']}; "
                    f"abstention {sc['abstention']['count']}/{sc['abstention']['of']}", "",
                    "| Class | Support | Predicted | Precision (95% CI) | Recall (95% CI) |", "|---|---|---|---|---|"]
            for k, v in sc["per_class"].items():
                out.append(f"| {k} | {v['support']} | {v['predicted']} | {v['precision']} {v['precision_ci95']} | "
                           f"{v['recall']} {v['recall_ci95']} |")
            out.append("")
        if ind.get("by_scenario"):
            out += ["Agreement by drafting scenario: " + ", ".join(
                f"{k} {v['agree']}/{v['of']}" for k, v in ind["by_scenario"].items()), ""]
    out += ["## What these costs are and are not", "",
            "- Costs use the configured unit rates in `app/cost_accounting.py` (compute $0.002/s, scan $0.05/GB, "
            "probe $0.0001, model $3/$15 per M tokens). They are not provider invoices.",
            "- No model is called on these paths. Repo chat is the only model path; its cost was not measured here.",
            "- Runtime probes, sandboxed test execution and browser minutes are not measured: no staging target or "
            "sandbox (A03/A13, ADR-0003).",
            "- One machine, one process, no concurrency: this is not a load test and sets no SLA.", ""]
    return "\n".join(out)


def _score(rows: list[dict]) -> dict:
    """Per-class precision/recall and error counts for rows of {expected, predicted}."""
    confusion = Counter((r["expected"], r["predicted"]) for r in rows)
    per_class = {}
    for s in STATUSES:
        tp = confusion[(s, s)]
        pred = sum(v for (e, p), v in confusion.items() if p == s)
        actual = sum(v for (e, p), v in confusion.items() if e == s)
        if pred or actual:
            per_class[s] = {"support": actual, "predicted": pred,
                            "precision": round(tp / pred, 4) if pred else None, "precision_ci95": wilson(tp, pred),
                            "recall": round(tp / actual, 4) if actual else None, "recall_ci95": wilson(tp, actual)}
    nv = [r for r in rows if r["expected"] != "verified"]
    v = [r for r in rows if r["expected"] == "verified"]
    crit_nv = [r for r in nv if r.get("critical")]
    fa = sum(1 for r in nv if r["predicted"] == "verified")
    fa_crit = sum(1 for r in crit_nv if r["predicted"] == "verified")
    fr = sum(1 for r in v if r["predicted"] != "verified")
    ab = sum(1 for r in rows if r["predicted"] in ABSTAIN)
    exact = sum(1 for r in rows if r["predicted"] == r["expected"])
    return {"n": len(rows), "exact": exact, "exact_ci95": wilson(exact, len(rows)), "per_class": per_class,
            "confusion": {f"{e}->{p}": n for (e, p), n in sorted(confusion.items())},
            "false_approvals": {"count": fa, "of": len(nv), "rate_ci95": wilson(fa, len(nv))},
            "false_approvals_critical": {"count": fa_crit, "of": len(crit_nv), "rate_ci95": wilson(fa_crit, len(crit_nv))},
            "false_rejections": {"count": fr, "of": len(v), "rate_ci95": wilson(fr, len(v))},
            "abstention": {"count": ab, "of": len(rows), "rate_ci95": wilson(ab, len(rows))}}


def independent_evaluation(directory: Path, use_design_key: bool = False) -> dict | None:
    """Score the engine against human labels in evals/independent; None if no case is labelled."""
    spec = importlib.util.spec_from_file_location("independent_eval", Path(__file__).resolve().parent / "independent_eval.py")
    assert spec and spec.loader
    ie = importlib.util.module_from_spec(spec)
    sys.modules["independent_eval"] = ie  # dataclasses look the module up while it loads
    spec.loader.exec_module(ie)
    cases = ie.load_cases(directory)
    labels = ie.load_labels(directory)
    # The design key is the case designer's answer sheet. It only labels the
    # per-scenario breakdown, never the score, and is read only on request.
    key_path = directory / "design-key.json"
    key = json.loads(key_path.read_text()) if use_design_key and key_path.exists() else {}
    rows, cited, valid = [], 0, 0
    for case in cases:
        lab = labels.final.get(case["id"])
        if lab is None:
            continue
        req, commits, evidence, tickets, findings = _case_inputs(case)
        result = verify_requirement_against_evidence(req, commits, evidence, tickets, findings)
        known = {str(e.id) for e in evidence}
        cited += len(result.evidence_item_ids)
        valid += sum(1 for i in result.evidence_item_ids if i in known)
        rows.append({"id": case["id"], "split": case["split"], "expected": lab["verdict"], "predicted": result.status,
                     "critical": lab["critical"], "source": lab["source"],
                     "scenario": key.get(case["id"], {}).get("scenario")})
    if not rows:
        return {"labels": labels.counts, "errors": labels.errors, "scored": 0}
    by_scenario: dict[str, list[int]] = {}
    for r in rows:
        hit = by_scenario.setdefault(r["scenario"] or "unknown", [0, 0])
        hit[0] += r["expected"] == r["predicted"]
        hit[1] += 1
    return {
        "labels": labels.counts, "errors": labels.errors, "disputed": labels.disputed, "scored": len(rows),
        "two_reviewer_scored": sum(1 for r in rows if r["source"] != "single"),
        "all": _score(rows),
        "tuning": _score([r for r in rows if r["split"] == "tuning"]),
        "heldout": _score([r for r in rows if r["split"] == "heldout"]),
        "citations": {"cited": cited, "valid": valid, "valid_rate": round(valid / cited, 4) if cited else None},
        "by_scenario": {k: {"agree": a, "of": n} for k, (a, n) in sorted(by_scenario.items())},
        "mismatches": [r for r in rows if r["expected"] != r["predicted"]],
    }


def build_gate(engine: dict, independent: dict | None = None) -> list[dict]:
    if independent and independent.get("scored"):
        return _independent_gate(independent)
    g = PROPOSED_GATE
    vp = engine["per_class"].get("verified", {})
    cit = engine["citations"]["valid_rate"]
    return [
        {"check": "Independently labelled cases", "required": f">= {g['min_independent_cases']}",
         "measured": f"0 independent ({engine['cases']} author-labelled)", "result": "NOT MET"},
        {"check": "False approvals on critical held-out cases", "required": "0",
         "measured": f"{engine['false_approvals']['count']} on {engine['false_approvals']['of']} non-verified cases; no held-out set",
         "result": "BLOCKED (no held-out set)"},
        {"check": "Valid citations", "required": f">= {g['min_valid_citation_rate']:.0%}",
         "measured": f"{cit:.0%}" if cit is not None else "n/a",
         "result": "MET on this dataset" if cit is not None and cit >= g["min_valid_citation_rate"] else "NOT MET"},
        {"check": "Precision of verified", "required": f">= {g['min_verified_precision']:.0%}",
         "measured": f"{vp.get('precision')} CI {vp.get('precision_ci95')} (n={vp.get('predicted')})",
         "result": "MET on this dataset; not independent" if (vp.get("precision") or 0) >= g["min_verified_precision"] else "NOT MET"},
    ]


def _independent_gate(ind: dict) -> list[dict]:
    g = PROPOSED_GATE
    h = ind["heldout"]
    two = ind["two_reviewer_scored"]
    vp = h["per_class"].get("verified", {})
    fac = h["false_approvals_critical"]
    cit = ind["citations"]["valid_rate"]
    return [
        {"check": "Independently labelled cases", "required": f">= {g['min_independent_cases']} (two reviewers)",
         "measured": f"{two} two-reviewer, {ind['scored'] - two} single-reviewer",
         "result": "MET" if two >= g["min_independent_cases"] else "NOT MET"},
        {"check": "False approvals on critical held-out cases", "required": "0",
         "measured": f"{fac['count']}/{fac['of']} (CI {fac['rate_ci95']})",
         "result": ("NOT MET" if fac["count"] else "MET (zero observed)") if fac["of"] else "BLOCKED (no critical held-out labels)"},
        {"check": "Valid citations", "required": f">= {g['min_valid_citation_rate']:.0%}",
         "measured": f"{cit:.0%}" if cit is not None else "n/a",
         "result": "MET" if cit is not None and cit >= g["min_valid_citation_rate"] else "NOT MET"},
        {"check": "Precision of verified (held-out)", "required": f">= {g['min_verified_precision']:.0%}",
         "measured": f"{vp.get('precision')} CI {vp.get('precision_ci95')} (n={vp.get('predicted', 0)})",
         "result": "MET" if (vp.get("precision") or 0) >= g["min_verified_precision"] else "NOT MET"},
    ]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    ap.add_argument("--independent", type=Path, default=ROOT / "evals" / "independent",
                    help="directory with cases.json and human labels (LABELLING_GUIDE.md)")
    ap.add_argument("--repeats", type=int, default=50, help="engine runs per case for latency")
    ap.add_argument("--iterations", type=int, default=5, help="journey iterations (0 skips part B)")
    ap.add_argument("--requirements", type=int, default=20)
    ap.add_argument("--noise-commits", type=int, default=300)
    ap.add_argument("--out", type=Path, default=None, help="directory for JSON + Markdown results")
    args = ap.parse_args()

    engine = engine_evaluation(args.dataset, args.repeats)
    independent = independent_evaluation(args.independent) if (args.independent / "cases.json").exists() else None
    res: dict = {"engine": engine, "gate": build_gate(engine, independent)}
    if independent is not None:
        res["independent"] = independent
    if args.iterations > 0:
        if not os.environ.get("DATABASE_URL"):
            print("DATABASE_URL is not set: skipping part B (journey).", file=sys.stderr)
        else:
            res["journey"] = asyncio.run(journey(args.iterations, args.requirements, args.noise_commits))
    db = "PostgreSQL (DATABASE_URL)" if "journey" in res else "no database"
    res["meta"] = {
        "date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"), "sha": _git("rev-parse", "--short", "HEAD"),
        "dirty": bool(_git("status", "--porcelain")), "python": platform.python_version(),
        "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs", "database": db,
        "command": "python scripts/benchmark.py " + " ".join(sys.argv[1:]),
    }
    md = render_markdown(res)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y-%m-%d")
        (args.out / f"phase3-{stamp}.json").write_text(json.dumps(res, indent=2, default=str) + "\n")
        (args.out / f"phase3-{stamp}.md").write_text(md + "\n")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
