"""Tests for Phase 6 Per-Audit Cost Caps, Size Limits, and Continuous Regression Diffs."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.cost_accounting import get_plan_audit_limits
from app.db.models import AssuranceAuditRun, Commit, EvidenceItem, EvidenceKind, User, UserRole, WorkspacePlanTier
from app.regression_diff import compute_regression_diff
from app.routers.assurance import (
    audit_assurance_project,
    create_assurance_project,
    get_assurance_project_regressions,
    verify_assurance_project,
)
from app.schemas import AssuranceProjectCreate

from conftest import confirm_draft_baseline


def test_compute_regression_diff_detects_readiness_drop_requirement_regression_and_new_findings():
    prev = SimpleNamespace(
        readiness_status="ready_static_only",
        coverage_pct=100.0,
        requirement_statuses_json={"REQ-1": "verified", "REQ-2": "verified"},
        finding_keys_json=[],
    )
    curr = SimpleNamespace(
        readiness_status="not_ready",
        coverage_pct=50.0,
        requirement_statuses_json={"REQ-1": "verified", "REQ-2": "partial"},
        finding_keys_json=["critical:security_secret:app/pay.py:Live Stripe key"],
    )
    diff = compute_regression_diff(prev, curr)
    assert diff.has_previous_snapshot is True
    assert diff.has_regression is True
    assert diff.readiness_regressed is True
    assert diff.coverage_delta_pct == -50.0
    assert len(diff.regressed_requirements) == 1
    assert diff.regressed_requirements[0].key == "REQ-2"
    assert len(diff.new_findings) == 1
    assert "Regression detected" in diff.summary


async def test_audit_enforces_monthly_cost_cap_per_plan(db, workspace, repo):
    workspace.plan_tier = WorkspacePlanTier.FREE
    owner = User(workspace_id=workspace.id, email="cap-owner@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(owner)
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(
            repo_id=repo.id,
            name="Budget Cap Project",
            spec_markdown="- User login",
        ),
        user=owner,
        db=db,
    )

    limits = get_plan_audit_limits(WorkspacePlanTier.FREE)
    # Seed a run that hits the FREE monthly cost cap
    db.add(
        AssuranceAuditRun(
            project_id=created.id,
            workspace_id=workspace.id,
            repo_id=repo.id,
            run_type="static_audit",
            duration_ms=100,
            estimated_cost_usd=limits.monthly_cost_cap_usd,
        )
    )
    await db.commit()

    with pytest.raises(HTTPException) as exc:
        await audit_assurance_project(project_id=created.id, user=owner, db=db)
    assert exc.value.status_code == 429
    assert "compute cap" in exc.value.detail.lower()

    # Upgrading plan lifts the cap
    workspace.plan_tier = WorkspacePlanTier.AGENCY
    await db.commit()
    res = await audit_assurance_project(project_id=created.id, user=owner, db=db)
    assert res.cost_summary.plan_tier == "agency"
    assert res.cost_summary.monthly_runs_limit == get_plan_audit_limits(WorkspacePlanTier.AGENCY).max_monthly_audit_runs


async def test_continuous_snapshots_detect_newly_introduced_todo_regression(db, workspace, repo):
    owner = User(workspace_id=workspace.id, email="reg-owner@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(owner)
    await db.flush()

    now = datetime.now(UTC)
    c1 = Commit(
        repo_id=repo.id,
        sha="c" * 40,
        author_github_login="alice",
        message="Implement email login endpoint and automated tests",
        committed_at=now - timedelta(hours=2),
        raw_diff_object_key="k_reg_1",
        touched_file_paths=["app/routers/login.py", "tests/test_login.py"],
    )
    db.add(c1)
    await db.flush()
    db.add_all(
        [
            EvidenceItem(
                commit_id=c1.id,
                kind=EvidenceKind.SUMMARY,
                description="Implemented email login endpoint.",
                file_path="app/routers/login.py",
            ),
            EvidenceItem(
                commit_id=c1.id,
                kind=EvidenceKind.TEST_ADDED,
                description="Added automated tests for email login endpoint.",
                file_path="tests/test_login.py",
            ),
        ]
    )
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(
            repo_id=repo.id,
            name="Continuous Regression Audit",
            spec_markdown="- Email login endpoint",
        ),
        user=owner,
        db=db,
    )

    await confirm_draft_baseline(db, created.id, owner)
    # First verification: clean baseline (verified)
    first = await verify_assurance_project(project_id=created.id, user=owner, db=db)
    assert first.latest_regression is not None
    assert first.latest_regression.has_previous_snapshot is False
    assert first.requirements[0].latest_verification is not None
    assert first.requirements[0].latest_verification.status == "verified"

    # Second commit introduces a TODO regression on the same file
    db.add(
        EvidenceItem(
            commit_id=c1.id,
            kind=EvidenceKind.TODO_FOUND,
            description="TODO: replace broken email login validation stub",
            file_path="app/routers/login.py",
        )
    )
    await db.commit()

    second = await verify_assurance_project(project_id=created.id, user=owner, db=db)
    assert second.latest_regression is not None
    assert second.latest_regression.has_previous_snapshot is True
    assert second.latest_regression.has_regression is True
    assert second.latest_regression.coverage_delta_pct < 0
    assert any(r.key == "REQ-1" for r in second.latest_regression.regressed_requirements)

    reg_endpoint = await get_assurance_project_regressions(project_id=created.id, user=owner, db=db)
    assert reg_endpoint is not None
    assert reg_endpoint.has_regression is True
