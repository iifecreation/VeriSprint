"""A06: with credentials missing, every path says it is blocked or
inconclusive. None reports success or returns made-up data."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.integrations.llm_client import LLMIncompleteResponse
from httpx import ASGITransport, AsyncClient

from app.assurance import count_unanalysed, verify_requirement_against_evidence
from app.auth.security import create_access_token
from app.config import get_settings
from app.db.models import Commit, EvidenceItem, User, UserRole
from app.integrations.object_storage import delete_raw_diff, put_raw_diff
from app.main import app
from app.routers.assurance import create_assurance_project, verify_assurance_project
from app.schemas import AssuranceProjectCreate
from app.workers import analysis as analysis_worker

from conftest import confirm_draft_baseline, unique_int

BLANK = {"stripe_secret_key": "", "stripe_webhook_secret": "", "slack_bot_token": "", "slack_signing_secret": "",
         "jira_api_token": "", "jira_base_url": "", "linear_api_key": "", "resend_api_key": ""}


@pytest.fixture
def no_credentials(monkeypatch):
    s = get_settings()  # one cached object shared by every integration module
    for k, v in BLANK.items():
        monkeypatch.setattr(s, k, v)
    return s


async def _client_for(db, workspace, role=UserRole.OWNER):
    user = User(workspace_id=workspace.id, email=f"a06-{unique_int()}@example.com", role=role)
    db.add(user)
    await db.commit()
    token = create_access_token(user_id=user.id, workspace_id=workspace.id, role=user.role.value,
                                token_version=user.token_version)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test",
                       headers={"Authorization": f"Bearer {token}"}), user


async def test_integrations_without_credentials_answer_503_or_501(db, workspace, repo, no_credentials):
    client, _ = await _client_for(db, workspace)
    async with client as c:
        for provider in ("jira", "linear"):
            r = await c.post("/tickets/sync", json={"repo_id": str(repo.id), "provider": provider, "project_key": "ENG"})
            assert r.status_code == 503, (provider, r.text)
            assert "isn't available" in r.json()["detail"] and "_KEY" not in r.json()["detail"], r.text
        r = await c.post("/billing/checkout", json={"plan_tier": "team", "success_url": "http://localhost/ok",
                                                    "cancel_url": "http://localhost/no", "provider": "stripe"})
        # Either no Stripe price or no Stripe key: blocked either way, never a checkout link.
        assert r.status_code == 503 and "isn't available" in r.json()["detail"] and "url" not in r.json()
        assert "STRIPE" not in r.json()["detail"]
        r = await c.post("/slack/events", json={"type": "url_verification", "challenge": "x"})
        assert r.status_code == 501 and r.json()["detail"].startswith("Slack isn't available")
        assert "SLACK_" not in r.json()["detail"]


async def test_password_reset_without_email_provider_says_so(db, workspace, no_credentials, monkeypatch):
    sent = []
    monkeypatch.setattr("app.routers.auth.send_email", lambda **kw: sent.append(kw))
    client, user = await _client_for(db, workspace)
    async with client as c:
        for email in (user.email, f"nobody-{unique_int()}@example.com"):  # same answer, account or not
            r = await c.post("/auth/request-password-reset", json={"email": email})
            assert r.status_code == 503 and "isn't available" in r.json()["detail"]
        assert sent == []
        monkeypatch.setattr(no_credentials, "resend_api_key", "re_test_configured")
        r = await c.post("/auth/request-password-reset", json={"email": user.email})
        assert r.status_code == 200 and len(sent) == 1


def test_unanalysed_commits_turn_missing_into_inconclusive():
    req = SimpleNamespace(title="Stripe refunds for orders", description="Refund orders through Stripe", acceptance_criteria=[])
    commits = [SimpleNamespace(sha="a" * 40, message="Bump deps", touched_file_paths=["deps.lock"], linked_ticket_key=None)]
    assert verify_requirement_against_evidence(req, commits, [], []).status == "missing"
    res = verify_requirement_against_evidence(req, commits, [], [], unanalysed_commits=1)
    assert res.status == "inconclusive" and res.confidence_band == "low"
    assert "weren't analysed" in res.gaps[0]

    now = datetime.now(UTC)
    rows = [SimpleNamespace(status="failed", created_at=now), SimpleNamespace(status="ingested", created_at=now),
            SimpleNamespace(status="ingested", created_at=now - timedelta(hours=2)),
            SimpleNamespace(status="analyzed", created_at=now - timedelta(hours=2))]
    assert count_unanalysed(rows) == 2  # failed + stuck; a fresh commit is still in the queue


@pytest.mark.parametrize("failure", [
    RuntimeError("ANTHROPIC_API_KEY is not configured"),
    # R01: a truncated or refused answer fails the commit the same way: no
    # partial evidence is stored and nothing is reported as done.
    LLMIncompleteResponse("Claude hit max_tokens before finishing the response"),
])
async def test_analysis_without_ai_provider_leaves_requirements_inconclusive(db, workspace, repo, monkeypatch, failure):
    def no_provider(message, diff):
        raise failure

    monkeypatch.setattr(analysis_worker, "analyze_commit_diff", no_provider)
    owner = User(workspace_id=workspace.id, email=f"a06b-{unique_int()}@example.com", role=UserRole.OWNER)
    db.add(owner)
    await db.commit()
    project = await create_assurance_project(payload=AssuranceProjectCreate(
        repo_id=repo.id, name="No AI provider", spec_markdown="# Spec\n\n- Stripe refunds for orders\n"), user=owner, db=db)
    pid = project.id
    await confirm_draft_baseline(db, pid, owner)

    key = f"test/a06/{uuid4().hex}.diff"
    put_raw_diff(key, "diff --git a/app/refunds.py b/app/refunds.py\n+++ b/app/refunds.py\n@@ -0,0 +1 @@\n+refund = 1\n")
    try:
        commit = Commit(repo_id=repo.id, sha="a06" + uuid4().hex[:37], author_github_login="dev", message="Work",
                        committed_at=datetime.now(UTC), raw_diff_object_key=key, touched_file_paths=["app/refunds.py"])
        db.add(commit)
        await db.commit()
        cid = commit.id
        with pytest.raises(RuntimeError):
            await analysis_worker._record_diff_analysis(
                db, repo_id=repo.id, message="Work", raw_diff_object_key=key, existing_ticket_key=None,
                target=commit, commit_id=cid)
        refreshed = await db.get(Commit, cid)
        assert refreshed.status == "failed"
        from sqlalchemy import func, select
        assert (await db.execute(select(func.count()).select_from(EvidenceItem).where(EvidenceItem.commit_id == cid))).scalar() == 0

        detail = await verify_assurance_project(project_id=pid, user=owner, db=db)
        result = detail.requirements[0].latest_verification
        assert result.status == "inconclusive", result
        assert any("weren't analysed" in g for g in result.gaps)
    finally:
        delete_raw_diff(key)
