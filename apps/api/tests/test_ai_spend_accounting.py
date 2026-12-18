"""Phase 9 (ADR-0014): AI spend from every path that stores or returns a verdict reaches the workspace's monthly cap."""
from __future__ import annotations

import secrets
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from test_cost_and_performance import _AI, DIFF, REQS

from app.auth.security import hash_api_token
from app.config import get_settings
from app.cost_accounting import get_monthly_workspace_usage, get_plan_audit_limits
from app.db.models import (
    AssuranceAuditRun,
    AssuranceProject,
    Commit,
    ProjectRequirement,
    RequirementVerification,
    UsageLedgerEntry,
    User,
    UserRole,
)
from app.main import app
from app.routers.assurance import verify_assurance_project
from app.verification.v3 import service as v3_service
from app.verification.v3.ai_entailment import JUDGEMENTS
from app.workers.assurance import reverify_repo_assurance_projects

from conftest import unique_int


@pytest.fixture
def ai(monkeypatch):
    """Engine v3 with AI on, against a stub model and no GitHub. Returns the stub."""
    stub = _AI(tin=100_000, tout=5_000)            # $0.50 a call on the default model
    cfg = get_settings()
    for name, value in (("verification_engine_version", "v3"), ("verification_v3_use_ai", True),
                        ("verification_v3_shadow", False), ("verification_v3_ai_budget_usd", 0.45)):
        monkeypatch.setattr(cfg, name, value)
    monkeypatch.setattr(v3_service, "provider_for", lambda *a, **k: None)
    monkeypatch.setattr(v3_service, "get_raw_diff", lambda key: DIFF)
    monkeypatch.setattr("app.verification.v3.pipeline.default_call", stub)
    JUDGEMENTS.clear()
    return stub


async def _project(db, workspace, repo, *, spent: float = 0.0) -> tuple[AssuranceProject, User]:
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="AI spend")
    user = User(github_id=unique_int(), email=f"ai-{unique_int()}@example.com", role=UserRole.OWNER, workspace_id=workspace.id)
    db.add_all([project, user, Commit(repo_id=repo.id, sha=secrets.token_hex(20), author_github_login="dev",
                                      message="discounts", committed_at=datetime.now(UTC), raw_diff_object_key="k",
                                      touched_file_paths=["shop/service.py"], status="analyzed")])
    await db.flush()
    for i in (0, 1):
        db.add(ProjectRequirement(project_id=project.id, key=f"REQ-{i + 1}", title=REQS[i][0], description=REQS[i][0],
                                  acceptance_criteria=REQS[i][1]))
    if spent:
        db.add(AssuranceAuditRun(project_id=project.id, workspace_id=workspace.id, repo_id=repo.id,
                                 run_type="static_audit", estimated_cost_usd=spent))
    await db.commit()
    return project, user


async def test_dashboard_run_records_ai_tokens_and_cost(db, workspace, repo, ai):
    project, user = await _project(db, workspace, repo)
    ws_id, pid = workspace.id, project.id
    await verify_assurance_project(project_id=pid, user=user, db=db)
    run = (await db.execute(select(AssuranceAuditRun).where(AssuranceAuditRun.project_id == pid))).scalar_one()
    details = (await db.execute(select(RequirementVerification.verdict_details_json).join(
        ProjectRequirement, RequirementVerification.requirement_id == ProjectRequirement.id)
        .where(ProjectRequirement.project_id == pid))).scalars().all()
    stored = sum(d["ai"]["cost_usd"] for d in details)
    assert ai.calls == 2 and stored == pytest.approx(1.0)
    assert (run.llm_input_tokens, run.llm_output_tokens) == (200_000, 10_000)
    assert stored <= run.estimated_cost_usd < stored + 0.1            # AI plus a little compute
    assert (await get_monthly_workspace_usage(db, ws_id))[1] == pytest.approx(run.estimated_cost_usd, abs=1e-5)


async def test_no_ai_call_starts_when_the_month_is_nearly_spent(db, workspace, repo, ai):
    cap = get_plan_audit_limits(workspace.plan_tier).monthly_cost_cap_usd
    project, user = await _project(db, workspace, repo, spent=round(cap - 0.05, 6))
    pid = project.id
    detail = await verify_assurance_project(project_id=pid, user=user, db=db)
    assert ai.calls == 0 and detail.latest_run.estimated_cost_usd < 0.05
    assert all(r.latest_verification.status != "verified" for r in detail.requirements)


async def test_push_run_records_ai_once_in_run_and_ledger(db, workspace, repo, ai):
    project, _ = await _project(db, workspace, repo)
    ws_id, pid = workspace.id, project.id
    await reverify_repo_assurance_projects(None, str(repo.id), revision="rev1")
    run = (await db.execute(select(AssuranceAuditRun).where(AssuranceAuditRun.project_id == pid))).scalar_one()
    ledger = (await db.execute(select(UsageLedgerEntry).where(UsageLedgerEntry.project_id == pid))).scalar_one()
    assert run.llm_input_tokens == 200_000 and run.estimated_cost_usd == ledger.cost_usd >= 1.0
    assert (await get_monthly_workspace_usage(db, ws_id))[1] == pytest.approx(run.estimated_cost_usd, abs=1e-5)  # once


@pytest.mark.parametrize("pr_number", [None, 7])
async def test_agent_check_ai_spend_counts_toward_the_monthly_cap(db, workspace, repo, ai, pr_number):
    await _project(db, workspace, repo)
    token = secrets.token_urlsafe(24)
    workspace.mcp_token_hash = hash_api_token(token)
    ws_id, name = workspace.id, repo.full_name
    await db.commit()
    body = {"repo_full_name": name, "commit_sha": "ab" * 20, "claims": ["Customers can archive an order"]}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.post("/assurance/agent/check", headers={"X-VeriSprint-Token": token},
                         json={**body, **({"pr_number": pr_number} if pr_number else {})})
    assert r.status_code == 200, r.text
    assert ai.calls == 1
    entry = (await db.execute(select(UsageLedgerEntry).where(UsageLedgerEntry.workspace_id == ws_id))).scalar_one()
    assert entry.kind == ("pr_check" if pr_number else "agent_check") and entry.cost_usd == pytest.approx(0.5)
    assert (await get_monthly_workspace_usage(db, ws_id)) == (0, 0.5)
