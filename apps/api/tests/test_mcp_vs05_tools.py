"""VS-05: the remaining spec'd MCP tools (list_requirements, list_findings,
get_evidence, request_recheck), scoped to the token's workspace."""
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.auth.security import hash_api_token
from app.continuous import finding_key
from app.db.models import (
    AssuranceFinding, AssuranceProject, AuditLogEntry, Commit, EvidenceItem, EvidenceKind, FindingHistory,
    OutboxEvent, ProjectRequirement, Repo, RequirementVerification, UsageLedgerEntry,
)
from app.mcp_server import get_evidence, list_findings, list_requirements, request_recheck


async def _setup(db, workspace, other_workspace, repo):
    token, other = f"mcp-{uuid4().hex}", f"mcp-o-{uuid4().hex}"
    workspace.mcp_token_hash = hash_api_token(token)
    other_workspace.mcp_token_hash = hash_api_token(other)
    other_repo = Repo(workspace_id=other_workspace.id, github_repo_id=int(uuid4().int % 10**9),
                      full_name=repo.full_name, default_branch="main")  # same name, other tenant
    db.add(other_repo)
    now = datetime.now(UTC)
    commit = Commit(repo_id=repo.id, sha="c" * 40, author_github_login="agent", message="Refunds",
                    committed_at=now - timedelta(minutes=5), raw_diff_object_key="k_vs05", touched_file_paths=["app/refunds.py"])
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Refunds")
    db.add_all([commit, project])
    await db.flush()
    ev = EvidenceItem(commit_id=commit.id, kind=EvidenceKind.SUMMARY, description="Refund endpoint added",
                      file_path="app/refunds.py")
    req = ProjectRequirement(project_id=project.id, key="REQ-1", title="Refunds", description="Refund orders",
                             category="billing", priority="high", acceptance_criteria=["Refund is idempotent"])
    db.add_all([ev, req])
    await db.flush()
    db.add(RequirementVerification(requirement_id=req.id, status="partial", confidence_band="medium", score=55,
                                   method="static", rationale="No test", evidence_item_ids=[str(ev.id)],
                                   matched_files=["app/refunds.py"], gaps=["No test for idempotency"]))
    open_f = AssuranceFinding(project_id=project.id, repo_id=repo.id, severity="high", category="security",
                              title="Refund lacks auth check", description="d", file_path="app/refunds.py",
                              method="static", recommendation="Require reviewer role")
    db.add(open_f)
    db.add(FindingHistory(project_id=project.id, severity="high", category="security", title="Refund lacks auth check",
                          file_path="app/refunds.py", state="open",
                          fingerprint=finding_key("high", "security", "app/refunds.py", "Refund lacks auth check")))
    db.add(FindingHistory(project_id=project.id, severity="low", category="quality", title="Old TODO",
                          file_path="app/x.py", state="resolved", resolved_at=now,
                          fingerprint=finding_key("low", "quality", "app/x.py", "Old TODO")))
    await db.commit()
    return token, other, str(project.id), str(req.id), str(ev.id)


async def test_requirements_findings_and_evidence_are_scoped(db, workspace, other_workspace, repo):
    token, other, pid, rid, evid = await _setup(db, workspace, other_workspace, repo)

    reqs = await list_requirements(token, repo.full_name)
    assert reqs["project_id"] == pid and reqs["total"] == 1
    assert reqs["requirements"][0]["status"] == "partial"
    assert reqs["requirements"][0]["acceptance_criteria"] == ["Refund is idempotent"]

    open_ = await list_findings(token, repo.full_name, pid)
    assert [f["title"] for f in open_["findings"]] == ["Refund lacks auth check"]
    assert open_["findings"][0]["recommendation"] == "Require reviewer role"
    assert {f["state"] for f in (await list_findings(token, repo.full_name, pid, state="all"))["findings"]} == {"open", "resolved"}
    assert (await list_findings(token, repo.full_name, pid, state="resolved"))["total"] == 1
    with pytest.raises(ValueError):
        await list_findings(token, repo.full_name, pid, state="closed")

    ev = await get_evidence(token, repo.full_name, rid)
    assert ev["status"] == "partial" and ev["gaps"] == ["No test for idempotency"]
    assert [e["evidence_id"] for e in ev["evidence"]] == [evid] and ev["evidence"][0]["commit_sha"] == "c" * 40

    # The other tenant has a repo with the same name but can't reach this project, requirement or evidence.
    for call in (lambda: list_requirements(other, repo.full_name, pid), lambda: list_findings(other, repo.full_name, pid),
                 lambda: get_evidence(other, repo.full_name, rid), lambda: request_recheck(other, repo.full_name, pid)):
        with pytest.raises(ValueError):
            await call()
    with pytest.raises(ValueError):
        await list_requirements("not-a-token", repo.full_name)


async def test_request_recheck_queues_once_per_revision(db, workspace, other_workspace, repo, monkeypatch):
    token, _, pid, _, _ = await _setup(db, workspace, other_workspace, repo)
    dispatched = []

    async def fake_flush(_db, events):
        dispatched.extend(events)

    monkeypatch.setattr("app.mcp_server.flush_outbox_events", fake_flush)
    first = await request_recheck(token, repo.full_name, pid)
    assert first["status"] == "queued" and first["revision"] == "c" * 40 and len(dispatched) == 1
    event = await db.get(OutboxEvent, dispatched[0].id)
    assert event.job_name == "reverify_repo_assurance_projects" and event.payload_json["kwargs"]["revision"] == "c" * 40
    audit = (await db.execute(select(AuditLogEntry).where(AuditLogEntry.action == "assurance.recheck_requested",
                                                     AuditLogEntry.entity_id == pid))).scalars().all()
    assert len(audit) == 1

    # Once the job has run for that revision (it records the ledger entry), asking again is a no-op.
    db.add(UsageLedgerEntry(workspace_id=workspace.id, idempotency_key=f"push_reverify:{pid}:{'c' * 40}",
                            kind="push_reverify", units=1, cost_usd=0))
    await db.commit()
    again = await request_recheck(token, repo.full_name, pid)
    assert again["status"] == "already_checked" and again["job_id"] is None and len(dispatched) == 1


async def test_engine_verdicts_are_audited(db, workspace, other_workspace, repo):
    """R12: agent claim verdicts and verdict changes from a project verify are audited."""
    from app.db.models import User, UserRole
    from app.mcp_server import submit_claim
    from app.routers.assurance import verify_assurance_project

    token, _, pid, rid, _ = await _setup(db, workspace, other_workspace, repo)
    claim = await submit_claim(workspace_token=token, repo_full_name=repo.full_name, claim_title="Refund endpoint",
                               claim_description="Refund orders through the refund endpoint", category="billing")
    rows = (await db.execute(select(AuditLogEntry).where(AuditLogEntry.action == "assurance.claim_verified",
                                                         AuditLogEntry.workspace_id == workspace.id))).scalars().all()
    assert len(rows) == 1 and rows[0].actor == "mcp-agent"
    assert rows[0].after_json["status"] == claim["status"] and rows[0].after_json["category"] == "billing"

    owner = User(workspace_id=workspace.id, email=f"r12-{uuid4().hex[:8]}@example.com", role=UserRole.OWNER)
    db.add(owner)
    # A latest verdict the engine never produces, so the next run must record a change for REQ-1.
    db.add(RequirementVerification(requirement_id=UUID(rid), status="not_assessed", confidence_band="low", score=0,
                                   method="baseline_change", rationale="Requirement text changed", evidence_item_ids=[], matched_files=[],
                                   gaps=[]))
    await db.commit()

    async def changes() -> list[dict]:
        entry = (await db.execute(select(AuditLogEntry).where(AuditLogEntry.action == "assurance.project_verified",
                                                              AuditLogEntry.entity_id == pid)
                                  .order_by(AuditLogEntry.created_at.desc()).limit(1))).scalar_one()
        return entry.after_json["verdict_changes"]

    await verify_assurance_project(project_id=UUID(pid), user=owner, db=db)
    first = {c["key"]: c for c in await changes()}
    # A change is listed with where it came from; no change, no entry.
    for c in first.values():
        assert c["from"] != c["to"]
    assert first["REQ-1"]["from"] == "not_assessed" and first["REQ-1"]["to"] != "not_assessed"
    await verify_assurance_project(project_id=UUID(pid), user=owner, db=db)
    assert await changes() == []  # same evidence, same verdicts: nothing changed, nothing listed
