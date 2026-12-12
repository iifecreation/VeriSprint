"""A18: when the monthly budget runs out mid-run the run stops between work
items, keeps what it finished, leaves the rest with their previous results,
records the cost that was actually incurred, and the next run is refused."""
import asyncio
from datetime import UTC, datetime
from itertools import count

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.cost_accounting import BudgetMeter, get_monthly_workspace_usage, get_plan_audit_limits, open_audit_budget
from app.db.models import (
    AssuranceAuditRun, AssuranceFinding, AssuranceProject, ProjectRequirement, RequirementVerification, User, UserRole,
)
from app.db.session import AsyncSessionLocal
from app.routers import assurance as assurance_router
from app.routers.assurance import runtime_audit_assurance_project, verify_assurance_project
from app.runtime_auditor import RuntimeAuditResult, run_runtime_staging_audit
from app.schemas import RuntimeAuditRequest
from app.static_auditor import StaticAuditFinding

from conftest import unique_int


def _ticking_clock(step_seconds: float = 1.0):
    ticks = count()
    return lambda: next(ticks) * step_seconds


def test_meter_stops_before_an_item_that_would_overrun():
    meter = BudgetMeter(remaining_usd=0.0055, clock=_ticking_clock())  # each tick ≈ $0.002 of compute
    assert meter.can_start_item()
    meter.item_done()
    assert not meter.can_start_item()  # $0.004 spent + $0.002 next > $0.0055
    assert "after 1 item(s)" in meter.stopped_reason
    assert not meter.can_start_item()  # stays stopped


async def _project_near_cap(db, workspace, repo, *, remaining: float, n_reqs: int = 4):
    cap = get_plan_audit_limits(workspace.plan_tier).monthly_cost_cap_usd
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Budget run")
    db.add(project)
    await db.flush()
    # Usage earlier this month leaves `remaining` dollars.
    db.add(AssuranceAuditRun(project_id=project.id, workspace_id=workspace.id, repo_id=repo.id, run_type="static_audit",
                             estimated_cost_usd=round(cap - remaining, 6)))
    reqs = []
    for i in range(1, n_reqs + 1):
        r = ProjectRequirement(project_id=project.id, key=f"REQ-{i}", title=f"Stripe refunds part {i}",
                               description=f"Stripe refunds part {i}")
        db.add(r)
        await db.flush()
        db.add(RequirementVerification(requirement_id=r.id, status="verified", confidence_band="high", score=90,
                                       rationale="earlier run", verified_at=datetime(2026, 12, 1, tzinfo=UTC)))
        reqs.append(r)
    user = User(github_id=unique_int(), email=f"b-{unique_int()}@example.com", role=UserRole.OWNER, workspace_id=workspace.id)
    db.add(user)
    await db.commit()
    return project, reqs, user, cap


async def test_verify_stops_mid_run_keeps_results_and_reconciles_usage(db, workspace, repo, monkeypatch):
    monkeypatch.setattr(assurance_router, "_audit_clock", _ticking_clock())
    project, reqs, user, cap = await _project_near_cap(db, workspace, repo, remaining=0.0055)
    ws_id, pid, req_ids = workspace.id, project.id, [r.id for r in reqs]

    detail = await verify_assurance_project(project_id=pid, user=user, db=db)

    run = detail.latest_run
    assert run is not None and run.status == "stopped_budget"
    assert (run.items_planned, run.items_completed) == (4, 1)
    assert "Not checked: REQ-2, REQ-3, REQ-4" in run.stop_reason
    by_key = {r.key: r.latest_verification for r in detail.requirements}
    assert by_key["REQ-1"].rationale != "earlier run"  # checked in this run
    for key in ("REQ-2", "REQ-3", "REQ-4"):
        assert by_key[key].rationale == "earlier run" and by_key[key].status == "verified"  # untouched

    # Usage reflects what actually ran, and the next run is refused.
    _, used = await get_monthly_workspace_usage(db, ws_id)
    assert used == pytest.approx(round(cap - 0.0055, 6) + run.estimated_cost_usd, abs=1e-6)
    # Ticks: start, REQ-1 check, REQ-2 check (stop), final read = 3 s of compute.
    assert run.estimated_cost_usd == pytest.approx(0.006) and run.duration_ms == 3000
    with pytest.raises(HTTPException) as refused:
        await verify_assurance_project(project_id=pid, user=user, db=db)
    assert refused.value.status_code == 429
    count_rows = (await db.execute(select(RequirementVerification).where(
        RequirementVerification.requirement_id.in_(req_ids)))).scalars().all()
    assert len(count_rows) == 5  # four earlier + one from the stopped run


async def test_runtime_probes_stop_and_only_reprobed_routes_are_replaced(db, workspace, repo, monkeypatch):
    monkeypatch.setattr(assurance_router, "_audit_clock", _ticking_clock())
    project, _, user, _ = await _project_near_cap(db, workspace, repo, remaining=0.0055, n_reqs=0)
    pid = project.id
    db.add_all([
        AssuranceFinding(project_id=pid, repo_id=repo.id, severity="high", category="runtime_error", method="runtime_probe",
                         title="Old root failure", description="old", file_path="/"),
        AssuranceFinding(project_id=pid, repo_id=repo.id, severity="medium", category="runtime_broken_route",
                         method="runtime_probe", title="Old admin 404", description="old", file_path="/admin"),
    ])
    await db.commit()

    async def fake_probe_run(url, *, probe_paths, before_probe, after_probe):
        done = []
        for path in ["/", "/health", "/admin", "/settings"]:
            if not before_probe():
                break
            done.append(path)
            after_probe()
        return RuntimeAuditResult(
            base_url="https://staging.example.test", probes_executed=len(done), stopped=True, probed_paths=done,
            probes_planned=4, findings=[StaticAuditFinding(severity="low", category="runtime_error", title="New root note",
                                                           description="new", file_path="/", evidence_ref=None,
                                                           recommendation="", method="runtime_probe")])

    monkeypatch.setattr(assurance_router, "run_runtime_staging_audit", fake_probe_run)
    detail = await runtime_audit_assurance_project(
        project_id=pid, payload=RuntimeAuditRequest(staging_url="https://staging.example.test", confirm_non_production=True),
        user=user, db=db)

    titles = sorted(f.title for f in detail.findings if f.method == "runtime_probe")
    assert titles == ["New root note", "Old admin 404"]  # "/" re-probed and replaced; "/admin" never reached, kept
    run = detail.latest_run
    assert run.status == "stopped_budget" and run.probes_executed == 1 and run.items_completed == 1
    assert "Probed: /." in run.stop_reason


async def test_runtime_auditor_honours_before_probe():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, text="<html><body>ok</body></html>", headers={"content-type": "text/html"})

    allowed = iter([True, True, False])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await run_runtime_staging_audit(
            "https://staging.example.test", client=client, resolve_host=lambda h, p: ["93.184.216.34"],
            before_probe=lambda: next(allowed, False))
    assert result.stopped is True and result.probes_executed == 2 and len(calls) == 2
    assert result.probed_paths == calls


async def test_budget_reservation_serializes_runs_per_workspace(db, workspace):
    ws_id = workspace.id
    async with AsyncSessionLocal() as a, AsyncSessionLocal() as b:
        ws_a = await a.get(type(workspace), ws_id)
        await open_audit_budget(a, ws_a)  # holds the workspace's budget lock
        ws_b = await b.get(type(workspace), ws_id)
        second = asyncio.create_task(open_audit_budget(b, ws_b))
        await asyncio.sleep(0.3)
        assert not second.done()  # waiting for the first run's transaction
        await a.commit()
        await asyncio.wait_for(second, timeout=5)
        await b.commit()


def test_stop_reason_shows_small_amounts():
    meter = BudgetMeter(remaining_usd=0.00004, clock=_ticking_clock(0.03))
    assert not meter.can_start_item()
    assert "($0.00006 used of $0.00004 remaining)" in meter.stopped_reason
