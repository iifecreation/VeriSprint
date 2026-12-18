"""Engine v3 pilot (ADR-0015): who takes part, isolation from customers, rollback, report and readiness check."""
from __future__ import annotations

import asyncio
import copy
import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app import config as app_config
from app.config import Settings
from app.db.models import (
    AssuranceProject,
    Commit,
    OutboxEvent,
    ProjectRequirement,
    RequirementVerification,
    User,
    UserRole,
    VerdictReview,
    VerificationShadowResult,
    Workspace,
)
from app.verification import pilot
from app.verification.pilot_report import StopRules, build_report, upper_bound
from app.verification.v3 import service as v3_service
from app.verification.v3.integrity import verify_seal
from app.verification.v3.model import RepoSnapshot

ROOT = Path(__file__).resolve().parents[1]
FILES = {"app/views.py": "def register(request):\n    raise NotImplementedError\n"}
DIFF = ("diff --git a/app/views.py b/app/views.py\n--- /dev/null\n+++ b/app/views.py\n@@ -0,0 +1,2 @@\n"
        "+def register(request):\n+    raise NotImplementedError\n")


class _Provider:
    def combined_diff(self, base, head):
        return DIFF

    def snapshot(self, head, touched):
        return RepoSnapshot(files=FILES, complete=True, revision=head)


@pytest.fixture
def configure(monkeypatch):
    base = app_config.get_settings()

    def apply(**update_):
        cfg = base.model_copy(update={"verification_engine_version": "v1", **update_})
        monkeypatch.setattr(app_config, "get_settings", lambda: cfg)
        return cfg
    monkeypatch.setattr(v3_service, "provider_for", lambda *a, **k: _Provider())
    return apply


@pytest.fixture
async def verdicts(db, workspace, repo):
    """Three stored v1 verdicts and the commit they were made from."""
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Pilot")
    db.add(project)
    commit = Commit(repo_id=repo.id, sha=uuid4().hex + "0" * 8, author_github_login="a", message="Implement registration",
                    committed_at=datetime.now(UTC) - timedelta(hours=1), raw_diff_object_key="missing",
                    touched_file_paths=["app/views.py"])
    db.add(commit)
    await db.flush()
    rows = []
    for i in range(3):
        req = ProjectRequirement(project_id=project.id, key=f"REQ-{i}", title="User registration", description="",
                                 acceptance_criteria=["Registering with an email and password creates a user account"])
        db.add(req)
        await db.flush()
        row = RequirementVerification(requirement_id=req.id, workspace_id=workspace.id, status="partial",
                                      confidence_band="low", score=10, method="static_evidence", rationale="r",
                                      engine_version="1.0.0")
        db.add(row)
        rows.append(row)
    await db.commit()
    return rows, [commit]


def _args(workspace, rows, commits):
    return str(workspace.id), [str(r.id) for r in rows], [str(c.id) for c in commits]


async def _shadows(db, workspace):
    return list((await db.execute(select(VerificationShadowResult).where(
        VerificationShadowResult.workspace_id == workspace.id))).scalars())


# --- enrolment ---------------------------------------------------------------------------------------------------
def test_nobody_takes_part_unless_the_switch_is_on_and_the_workspace_is_named(configure):
    me, other = str(uuid4()), str(uuid4())
    on = {"verification_v3_shadow": True, "verification_v3_pilot_workspaces": f" {me.upper()} ,"}
    assert not Settings.model_fields["verification_v3_shadow"].default
    assert Settings.model_fields["verification_v3_pilot_workspaces"].default == ""
    assert pilot.shadow_enabled(me, configure(**on))
    assert not pilot.shadow_enabled(other, configure(**on))
    assert not pilot.shadow_enabled(me, configure(**{**on, "verification_v3_pilot_workspaces": ""}))
    assert not pilot.shadow_enabled(me, configure(**{**on, "verification_v3_shadow": False}))
    assert not pilot.shadow_enabled(me, configure(**on, verification_engine_version="v3"))


@pytest.mark.parametrize("bad", ["*", "all", "acme", f"{uuid4()};{uuid4()}"])
def test_a_wildcard_or_mistyped_workspace_stops_startup(monkeypatch, bad):
    monkeypatch.setenv("VERIFICATION_V3_PILOT_WORKSPACES", bad)
    with pytest.raises(ValueError, match="comma-separated list of workspace ids"):
        Settings(_env_file=None)


async def test_queueing_is_a_no_op_outside_the_pilot_and_transactional_inside(db, workspace, verdicts, configure):
    rows, commits = verdicts
    configure(verification_v3_shadow=True, verification_v3_pilot_workspaces=str(uuid4()))
    assert await pilot.queue_shadow(db, workspace.id, rows, commits) == []
    configure(verification_v3_shadow=True, verification_v3_pilot_workspaces=str(workspace.id))
    [event] = await pilot.queue_shadow(db, workspace.id, rows, commits)
    await db.flush()
    event_id = event.id
    assert event.job_name == pilot.JOB
    await db.rollback()          # the customer's transaction failed: no shadow job may survive it
    assert (await db.execute(select(func.count()).select_from(OutboxEvent).where(OutboxEvent.id == event_id))).scalar() == 0


def test_the_worker_registers_the_job_under_the_queued_name():
    from app.queue.worker import WorkerSettings
    assert pilot.JOB in {getattr(f, "name", getattr(f, "__name__", "")) for f in WorkerSettings.functions}


# --- isolation, failures, rollback ---------------------------------------------------------------------------------
async def test_shadow_run_records_once_and_leaves_the_customer_verdict_alone(db, workspace, verdicts, configure):
    rows, commits = verdicts
    configure(verification_v3_shadow=True, verification_v3_pilot_workspaces=str(workspace.id), verification_v3_use_ai=True)
    args = _args(workspace, rows, commits)
    assert await pilot.run_shadow_verifications(None, *args) == {"status": "done", "recorded": 3, "crashed": 0}
    assert (await pilot.run_shadow_verifications(None, *args))["recorded"] == 0     # a retry adds nothing
    shadows = await _shadows(db, workspace)
    assert {s.primary_verification_id for s in shadows} == {r.id for r in rows}
    assert all(s.status != "verified" and s.ai_cost_usd == 0 and s.primary_status == "partial" for s in shadows)
    for r in rows:
        await db.refresh(r)
        assert r.status == "partial" and r.engine_version == "1.0.0"


async def test_two_copies_of_a_job_never_record_a_verdict_twice(db, workspace, verdicts, configure, monkeypatch):
    rows, commits = verdicts
    real = v3_service.run_v3

    async def slow(*a, **k):       # long enough for the other copy to reach the same verdict
        await asyncio.sleep(0.1)
        return await real(*a, **k)
    monkeypatch.setattr(v3_service, "run_v3", slow)
    configure(verification_v3_shadow=True, verification_v3_pilot_workspaces=str(workspace.id))
    ids = (workspace.id, [r.id for r in rows], [c.id for c in commits])
    await asyncio.gather(pilot._run(*ids), pilot._run(*ids))     # two worker processes: no shared in-process lock
    shadows = await _shadows(db, workspace)
    assert len(shadows) == len({s.primary_verification_id for s in shadows}) == 3


async def test_never_calls_a_model_even_when_ai_is_configured(db, workspace, verdicts, configure, monkeypatch):
    rows, commits = verdicts
    seen = []
    real = v3_service.run_v3

    async def spy(*a, **k):
        seen.append(k["cfg"].use_ai)
        return await real(*a, **k)
    monkeypatch.setattr(v3_service, "run_v3", spy)
    configure(verification_v3_shadow=True, verification_v3_pilot_workspaces=str(workspace.id), verification_v3_use_ai=True)
    await pilot.run_shadow_verifications(None, *_args(workspace, rows, commits))
    assert seen == [False] * 3


async def test_an_engine_crash_is_recorded_as_blocked_not_lost(db, workspace, verdicts, configure, monkeypatch):
    rows, commits = verdicts
    configure(verification_v3_shadow=True, verification_v3_pilot_workspaces=str(workspace.id))

    def boom(*a, **k):
        raise RuntimeError("bug")
    monkeypatch.setattr(v3_service, "verify_requirement_v3", boom)
    assert (await pilot.run_shadow_verifications(None, *_args(workspace, rows, commits)))["crashed"] == 3
    shadows = await _shadows(db, workspace)
    assert [s.status for s in shadows] == ["blocked"] * 3
    assert all(verify_seal(s.details_json)[0] == "valid" for s in shadows)


async def test_switching_the_pilot_off_drops_queued_work_and_keeps_every_verdict(db, workspace, verdicts, configure):
    rows, commits = verdicts
    args = _args(workspace, rows, commits)
    configure(verification_v3_shadow=True, verification_v3_pilot_workspaces=str(workspace.id))
    await pilot.run_shadow_verifications(None, args[0], args[1][:1], args[2])
    before = {s.id for s in await _shadows(db, workspace)}
    for off in ({"verification_v3_shadow": False, "verification_v3_pilot_workspaces": str(workspace.id)},
                {"verification_v3_shadow": True, "verification_v3_pilot_workspaces": ""}):
        configure(**off)
        assert (await pilot.run_shadow_verifications(None, *args))["status"] == "pilot_off"
    assert {s.id for s in await _shadows(db, workspace)} == before and len(before) == 1
    for r in rows:
        await db.refresh(r)
        assert r.status == "partial"


async def test_a_busy_worker_defers_instead_of_taking_a_second_slot(configure, monkeypatch):
    ws, later = str(uuid4()), []
    configure(verification_v3_shadow=True, verification_v3_pilot_workspaces=ws)

    async def fake(name, *a, **k):
        later.append((name, k))
    monkeypatch.setattr(pilot, "enqueue", fake)
    async with pilot._running:
        assert (await pilot.run_shadow_verifications(None, ws, [], []))["status"] == "deferred"
    assert later == [(pilot.JOB, {"_defer_by": pilot.BUSY_RETRY_SECONDS})]


async def test_a_job_naming_another_workspaces_verdicts_reads_nothing(db, workspace, verdicts, configure):
    rows, commits = verdicts
    outsider = Workspace(name="outsider", github_installation_id=uuid4().int % 10**9, account_login=uuid4().hex)
    db.add(outsider)
    await db.commit()
    try:
        configure(verification_v3_shadow=True, verification_v3_pilot_workspaces=str(outsider.id))
        out = await pilot.run_shadow_verifications(None, *_args(outsider, rows, commits))
        assert out == {"status": "nothing_to_do", "recorded": 0}
        assert await _shadows(db, workspace) == [] and await _shadows(db, outsider) == []
    finally:
        await db.delete(outsider)
        await db.commit()


# --- report ---------------------------------------------------------------------------------------------------------
async def _shadow(db, workspace, row, status, **kw):
    s = VerificationShadowResult(workspace_id=workspace.id, requirement_id=row.requirement_id,
                                 primary_verification_id=row.id, engine_version="3.0.0", status=status,
                                 confidence="low", primary_engine_version="1.0.0", primary_status=row.status,
                                 snapshot_complete=True, latency_ms=kw.get("latency_ms", 100),
                                 ai_cost_usd=kw.get("ai", 0.0), details_json=kw.get("details", {}))
    db.add(s)
    await db.commit()
    return s


def _window():
    now = datetime.now(UTC)
    return now - timedelta(days=1), now + timedelta(days=1)


async def test_report_stops_on_one_human_confirmed_false_approval(db, workspace, verdicts):
    rows, _ = verdicts
    user = User(workspace_id=workspace.id, email=f"{uuid4().hex}@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(user)
    await db.flush()
    bad = await _shadow(db, workspace, rows[0], "verified")
    unreviewed = await _shadow(db, workspace, rows[1], "verified")
    quiet = await build_report(db, [workspace.id], *_window())
    assert quiet["outcome"] == "insufficient_data"           # disagreement with v1 alone proves nothing
    assert str(unreviewed.id) in quiet["to_read"]["v3_verified_primary_not_unreviewed"]
    assert quiet["runs"]["lost"] == 1                         # the third verdict never got a shadow result

    db.add(VerdictReview(workspace_id=workspace.id, verification_id=rows[0].id, requirement_id=rows[0].requirement_id,
                         reviewer_user_id=user.id, decision="confirm", original_status="partial", reason="incomplete"))
    await db.commit()
    out = await build_report(db, [workspace.id], *_window())
    assert out["outcome"] == "stop" and out["to_read"]["v3_false_approvals"] == [str(bad.id)]
    assert out["versus_human"]["labels"] == 1
    await db.delete((await db.execute(select(VerdictReview).where(VerdictReview.verification_id == rows[0].id))).scalar_one())
    await db.commit()


async def test_report_stops_on_ai_spend_and_visible_v3_and_never_approves(db, workspace, verdicts):
    rows, _ = verdicts
    await _shadow(db, workspace, rows[0], "partial", ai=0.01)
    db.add(RequirementVerification(requirement_id=rows[1].requirement_id, workspace_id=workspace.id, status="partial",
                                   confidence_band="low", score=0, method="evidence_v3", rationale="r", engine_version="3.0.0"))
    await db.commit()
    out = await build_report(db, [workspace.id], *_window(), StopRules(min_human_labels=0))
    assert out["outcome"] == "stop" and len(out["stop_reasons"]) == 2
    assert "User registration" not in json.dumps(out)         # no requirement text


async def test_report_ignores_other_workspaces(db, workspace, verdicts):
    rows, _ = verdicts
    await _shadow(db, workspace, rows[0], "verified")
    assert (await build_report(db, [uuid4()], *_window()))["runs"]["shadow_results"] == 0


def test_zero_errors_in_few_trials_is_not_reported_as_zero_risk():
    assert upper_bound(0, 0) == 1.0
    assert upper_bound(0, 10) == pytest.approx(0.2589, abs=1e-3)      # 1 - 0.05**(1/10)
    assert upper_bound(0, 300) < 0.01 < upper_bound(0, 200)


# --- readiness ------------------------------------------------------------------------------------------------------
def _preflight():
    spec = importlib.util.spec_from_file_location("pilot_preflight", ROOT / "scripts" / "pilot_preflight.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TEMPLATE = json.loads((ROOT.parents[1] / "docs/transformation/pilot/plan.template.json").read_text())


async def test_preflight_is_not_ready_here_and_changes_nothing(db, workspace, verdicts, configure):
    mod = _preflight()
    before = (await db.execute(select(func.count()).select_from(VerificationShadowResult))).scalar()
    secret = "s" * 40
    out = await mod.collect(configure(verification_seal_key=secret), TEMPLATE, None)
    assert out["result"] == "NOT READY"
    assert out["checks"]["environment"]["status"] == "fail"
    assert all(out["checks"][n]["status"] == "unconfirmed"          # a blank plan passes nothing
               for n in (*mod.CONFIRMATIONS, "participants", "agreements", "enrolment_matches_plan"))
    assert out["checks"]["schema"]["status"] == "pass" and "database" not in out["checks"]
    assert secret not in json.dumps(out)
    assert (await db.execute(select(func.count()).select_from(VerificationShadowResult))).scalar() == before


def test_preflight_needs_every_confirmation_and_exact_enrolment(tmp_path):
    mod = _preflight()
    done = {"by": "owner", "on": "2026-12-01", "evidence": "ticket 1"}
    assert mod.recorded(done, "x")["status"] == "pass"
    assert mod.recorded({**done, "evidence": " "}, "x")["status"] == "unconfirmed"
    assert mod.recorded({**done, "on": "2999-01-01"}, "x")["status"] == "fail"
    a, b = str(uuid4()), str(uuid4())
    plan = copy.deepcopy(TEMPLATE) | {"participants": [{"workspace_id": a, "agreement": done}]}
    assert {c["status"] for c in mod.participant_checks(plan, frozenset({a})).values()} == {"pass"}
    assert mod.participant_checks(plan, frozenset({a, b}))["enrolment_matches_plan"]["status"] == "fail"
    report = tmp_path / "live.json"
    now = datetime.now(UTC)
    for checked_at, status, expected in ((now, "pass", "pass"), (now, "fail", "fail"), (now, "not_tested", "unconfirmed"),
                                         (now - timedelta(days=8), "pass", "fail")):
        report.write_text(json.dumps({"checked_at": checked_at.isoformat(), "checks": {"github_app": {"status": status}}}))
        assert mod.integration_checks(report)["status"] == expected
    assert mod.integration_checks(None)["status"] == "unconfirmed"
