"""Phase 5: finding lifecycle and deduplicated alerts (A20), one run and one
charge per revision (A11), and PR checks tied to a head SHA that go stale when
the PR changes (A10)."""
import secrets
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select

from app.auth.security import create_access_token, hash_api_token
from app.db.models import (
    AssuranceAlert, Commit, FindingHistory, PrCheckRun, UsageLedgerEntry, User, UserRole,
)
from app.integrations.object_storage import delete_raw_diff, put_raw_diff
from app.main import app
from app.routers.assurance import audit_assurance_project, create_assurance_project
from app.schemas import AssuranceProjectCreate
from app.workers.assurance import reverify_repo_assurance_projects
from app.workers.ingestion import ingest_pull_request

LEAK = """diff --git a/app/auth.py b/app/auth.py
--- a/app/auth.py
+++ b/app/auth.py
@@ -1,1 +1,2 @@
+SECRET = "sk_live_1234567890abcdef123456"
"""


async def _leaking_commit(db, repo_id, keys: list[str]) -> Commit:
    key = f"test_ledgers/{uuid4().hex}.diff"
    put_raw_diff(key, LEAK)
    keys.append(key)
    c = Commit(repo_id=repo_id, sha=secrets.token_hex(20), author_github_login="dev", message="config",
               committed_at=datetime.now(UTC), raw_diff_object_key=key, touched_file_paths=["app/auth.py"])
    db.add(c)
    await db.commit()
    return c


async def test_finding_resolves_reopens_and_alerts_once_per_episode(db, workspace, repo):
    owner = User(workspace_id=workspace.id, email=f"led-{uuid4().hex[:8]}@example.com", role=UserRole.WORKSPACE_ADMIN)
    repo.slack_channel_id = "C0LEDGER"
    repo_id = repo.id
    db.add(owner)
    await db.commit()
    project = await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="Lifecycle", spec_markdown="- Login"), user=owner, db=db)
    pid = project.id
    await audit_assurance_project(project_id=pid, user=owner, db=db)  # baseline snapshot, no findings
    sent: list[str] = []

    async def fake_post_digest(channel: str, text: str) -> None:
        sent.append(text)

    keys: list[str] = []
    try:
        with patch("app.workers.assurance.post_digest", side_effect=fake_post_digest):
            first = await _leaking_commit(db, repo_id, keys)
            r1 = await reverify_repo_assurance_projects(None, str(repo_id), revision="rev1")
            assert r1["projects_checked"] == 1 and len(sent) == 1 and "New critical finding" in sent[0]

            # A11: the same revision again (duplicate delivery, restarted job) does nothing.
            again = await reverify_repo_assurance_projects(None, str(repo_id), revision="rev1")
            assert again["projects_checked"] == 0 and again["skipped_duplicate"] == 1 and len(sent) == 1
            charges = (await db.execute(select(func.count()).select_from(UsageLedgerEntry).where(
                UsageLedgerEntry.idempotency_key == f"push_reverify:{pid}:rev1"))).scalar()
            assert charges == 1

            # Still present on the next push: no second alert.
            await reverify_repo_assurance_projects(None, str(repo_id), revision="rev2")
            assert len(sent) == 1

            # The leak is removed: the finding resolves.
            await db.execute(delete(Commit).where(Commit.id == first.id))
            await db.commit()
            await reverify_repo_assurance_projects(None, str(repo_id), revision="rev3")
            db.expire_all()
            h = (await db.execute(select(FindingHistory).where(FindingHistory.project_id == pid,
                                                                FindingHistory.category == "security_secret"))).scalar_one()
            assert h.state == "resolved" and h.resolved_at is not None
            h_id = h.id

            # It comes back in a new commit: reopened with the new evidence, alerted once.
            second = await _leaking_commit(db, repo_id, keys)
            second_sha = second.sha
            await reverify_repo_assurance_projects(None, str(repo_id), revision="rev4")
            await reverify_repo_assurance_projects(None, str(repo_id), revision="rev5")
            db.expire_all()
            h = (await db.execute(select(FindingHistory).where(FindingHistory.id == h_id))).scalar_one()
            assert h.state == "open" and h.reopened_count == 1
            assert h.last_evidence_ref and h.last_evidence_ref.startswith(second_sha[:7])
            assert len(sent) == 2 and "Reopened critical finding" in sent[1]

        alerts = (await db.execute(select(AssuranceAlert).where(AssuranceAlert.project_id == pid)
                                   .order_by(AssuranceAlert.created_at))).scalars().all()
        finding_alerts = [a for a in alerts if a.kind.startswith("finding_")]
        assert [a.kind for a in finding_alerts] == ["finding_opened", "finding_reopened"]
        assert all(a.delivered_via == ["slack:C0LEDGER"] for a in finding_alerts)
    finally:
        for k in keys:
            delete_raw_diff(k)


async def test_first_run_sets_a_baseline_without_alerting(db, workspace, repo):
    owner = User(workspace_id=workspace.id, email=f"led-{uuid4().hex[:8]}@example.com", role=UserRole.WORKSPACE_ADMIN)
    repo.slack_channel_id = "C0BASE"
    repo_id = repo.id
    db.add(owner)
    await db.commit()
    await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="Baseline", spec_markdown="- Login"), user=owner, db=db)
    keys: list[str] = []
    sent: list[str] = []

    async def fake_post_digest(channel: str, text: str) -> None:
        sent.append(text)

    try:
        await _leaking_commit(db, repo_id, keys)
        with patch("app.workers.assurance.post_digest", side_effect=fake_post_digest):
            await reverify_repo_assurance_projects(None, str(repo_id), revision="b1")
            await reverify_repo_assurance_projects(None, str(repo_id), revision="b2")
        assert sent == []  # existing findings on the first run are the baseline, not news
    finally:
        for k in keys:
            delete_raw_diff(k)


async def _agent_setup(db, workspace) -> str:
    token = secrets.token_urlsafe(24)
    workspace.mcp_token_hash = hash_api_token(token)
    await db.commit()
    return token


async def test_pr_check_is_tied_to_head_sha_and_goes_stale(db, workspace, repo):
    token = await _agent_setup(db, workspace)
    head1, head2 = secrets.token_hex(20), secrets.token_hex(20)
    body = {"repo_full_name": repo.full_name, "claims": ["Login works"], "diff_text": LEAK, "pr_number": 7}
    hdr = {"X-VeriSprint-Token": token}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        bad = await c.post("/assurance/agent/check", headers=hdr, json={**body, "commit_sha": "HEAD000"})
        assert bad.status_code == 422

        r1 = (await c.post("/assurance/agent/check", headers=hdr, json={**body, "commit_sha": head1})).json()
        assert r1["head_sha"] == head1 and r1["status"] == "current" and r1["reused"] is False
        assert r1["passed"] is False and r1["publish_status"] == "not_published"  # never claims GitHub publishing

        # A11: identical check on the same head is reused, not re-run or re-charged.
        again = (await c.post("/assurance/agent/check", headers=hdr, json={**body, "commit_sha": head1})).json()
        assert again["check_id"] == r1["check_id"] and again["reused"] is True
        charges = (await db.execute(select(func.count()).select_from(UsageLedgerEntry).where(
            UsageLedgerEntry.workspace_id == workspace.id, UsageLedgerEntry.kind == "pr_check"))).scalar()
        assert charges == 1

        # The PR gets new commits (webhook): the earlier result is stale before any re-check.
        payload = {"action": "synchronize", "repository": {"full_name": repo.full_name},
                   "installation": {"id": workspace.github_installation_id},
                   "pull_request": {"number": 7, "title": "Login", "body": "", "user": {"login": "dev"},
                                    "state": "open", "created_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
                                    "head": {"sha": head2}, "additions": 1, "deletions": 0, "changed_files": 1}}
        # Never reach GitHub from tests: the diff fetch and object store are stubbed.
        with patch("app.workers.ingestion.fetch_pull_request_diff", return_value=LEAK), \
             patch("app.workers.ingestion.fetch_pull_request_files", return_value=["app/feature.py"]), \
                patch("app.workers.ingestion.put_raw_diff"), \
                patch("app.workers.ingestion.flush_outbox_events", new=AsyncMock()):
            await ingest_pull_request(None, payload)
        listed = (await c.get("/assurance/agent/checks", headers=hdr,
                              params={"repo_full_name": repo.full_name, "pr_number": 7})).json()
        assert [(x["head_sha"], x["status"], x["superseded_by_sha"]) for x in listed] == [(head1, "stale", head2)]

        r2 = (await c.post("/assurance/agent/check", headers=hdr,
                           json={**body, "diff_text": None, "commit_sha": head2})).json()
        assert r2["head_sha"] == head2 and r2["status"] == "current"
        listed = (await c.get("/assurance/agent/checks", headers=hdr,
                              params={"repo_full_name": repo.full_name, "pr_number": 7})).json()
        assert [(x["head_sha"], x["status"]) for x in listed] == [(head2, "current"), (head1, "stale")]

        # The workspace UI sees the same, scoped to its own members.
        member = User(workspace_id=workspace.id, email=f"pr-{uuid4().hex[:8]}@example.com", role=UserRole.VIEWER)
        db.add(member)
        await db.commit()
        tok = create_access_token(user_id=member.id, workspace_id=workspace.id, role="viewer",
                                  token_version=member.token_version)
        ui = (await c.get(f"/assurance/repos/{repo.id}/pr-checks", headers={"Authorization": f"Bearer {tok}"})).json()
        assert [x["status"] for x in ui] == ["current", "stale"]
    rows = (await db.execute(select(func.count()).select_from(PrCheckRun).where(PrCheckRun.repo_id == repo.id))).scalar()
    assert rows == 2


async def test_pr_checks_are_tenant_scoped(db, workspace, other_workspace, repo):
    await _agent_setup(db, workspace)
    other_token = await _agent_setup(db, other_workspace)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/assurance/agent/checks", headers={"X-VeriSprint-Token": other_token},
                        params={"repo_full_name": repo.full_name, "pr_number": 7})
        assert r.status_code == 404
        outsider = User(workspace_id=other_workspace.id, email=f"o-{uuid4().hex[:8]}@example.com",
                        role=UserRole.WORKSPACE_ADMIN)
        db.add(outsider)
        await db.commit()
        tok = create_access_token(user_id=outsider.id, workspace_id=other_workspace.id, role="workspace_admin",
                                  token_version=outsider.token_version)
        r = await c.get(f"/assurance/repos/{repo.id}/pr-checks", headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code in (403, 404)
