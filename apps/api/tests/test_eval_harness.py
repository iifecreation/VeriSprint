"""Tests for Phase 4 Verification Evaluation Harness and Per-Audit Cost Accounting."""
from unittest.mock import AsyncMock, patch

from app.cost_accounting import estimate_audit_cost_usd
from app.db.models import User, UserRole
from app.eval_harness import format_report, main, run_evaluation
from app.routers.assurance import (
    audit_assurance_project,
    create_assurance_project,
    list_assurance_audit_runs,
    runtime_audit_assurance_project,
    verify_assurance_project,
)
from app.runtime_auditor import RuntimeAuditResult
from app.schemas import AssuranceProjectCreate, RuntimeAuditRequest

from conftest import confirm_draft_baseline


def test_verification_eval_harness_meets_strict_false_accept_and_recall_gates():
    report = run_evaluation()
    assert report.total_cases >= 30
    assert report.false_accept_count == 0
    assert report.false_accept_rate == 0.0
    assert report.not_done_recall >= 0.95
    assert report.not_done_precision >= 0.90
    assert report.exact_status_accuracy >= 0.90
    assert report.calibration_in_range_rate >= 0.90
    assert report.static_trap_recall == 1.0

    rendered = format_report(report)
    assert "False-accept rate:" in rendered
    assert main(["--max-false-accept-rate", "0.05", "--min-not-done-recall", "0.90", "--min-exact-accuracy", "0.85"]) == 0


def test_estimate_audit_cost_usd_accounts_for_compute_scan_probes_and_tokens():
    deterministic_cost = estimate_audit_cost_usd(duration_ms=500, bytes_scanned=1024 * 1024, probes_executed=6)
    assert deterministic_cost > 0
    assert deterministic_cost < 0.01

    llm_cost = estimate_audit_cost_usd(
        duration_ms=1200,
        llm_input_tokens=10_000,
        llm_output_tokens=2_000,
    )
    # 10k * $3/1M ($0.03) + 2k * $15/1M ($0.03) + compute (~$0.0024) = ~$0.0624
    assert 0.06 <= llm_cost <= 0.07


async def test_assurance_runs_record_cost_accounting_across_all_audit_types(db, workspace, repo):
    owner = User(workspace_id=workspace.id, email="cost-owner@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(owner)
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(
            repo_id=repo.id,
            name="Cost Telemetry Audit",
            staging_url="https://staging.example.com",
            spec_markdown="- User login\n- Audit export",
        ),
        user=owner,
        db=db,
    )
    assert created.cost_summary.total_runs == 0
    await confirm_draft_baseline(db, created.id, owner)

    verified = await verify_assurance_project(project_id=created.id, user=owner, db=db)
    assert verified.cost_summary.total_runs == 1
    assert verified.cost_summary.total_duration_ms >= 1
    assert verified.cost_summary.total_estimated_cost_usd > 0

    audited = await audit_assurance_project(project_id=created.id, user=owner, db=db)
    assert audited.cost_summary.total_runs == 2

    mock_rt = RuntimeAuditResult(base_url="https://staging.example.com", probes_executed=6, findings=[])
    with patch("app.routers.assurance.run_runtime_staging_audit", new=AsyncMock(return_value=mock_rt)):
        probed = await runtime_audit_assurance_project(
            project_id=created.id,
            payload=RuntimeAuditRequest(staging_url="https://staging.example.com", confirm_non_production=True),
            user=owner,
            db=db,
        )
    assert probed.cost_summary.total_runs == 3
    assert probed.cost_summary.last_run_cost_usd is not None

    runs = await list_assurance_audit_runs(project_id=created.id, user=owner, db=db)
    assert len(runs) == 3
    assert {r.run_type for r in runs} == {"requirement_verify", "static_audit", "runtime_probe"}
