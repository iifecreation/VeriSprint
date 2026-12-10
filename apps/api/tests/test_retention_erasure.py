"""
Tests for workspace erasure (`DELETE /settings/workspace` & `erase_workspace_data`)
and scheduled data retention (`run_retention_cleanup`).
"""
import uuid
from datetime import datetime, timedelta, timezone

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app.auth.security import create_access_token
from app.db.models import (
    AuditLogEntry,
    Commit,
    ConfidenceScore,
    ContactMessage,
    EvidenceItem,
    OutboxEvent,
    PullRequest,
    PullRequestSnapshot,
    ReconciliationFlag,
    ReconciliationFlagType,
    RefreshToken,
    Repo,
    Ticket,
    User,
    UserRole,
    WebhookEvent,
    WorkspaceStatus,
)
from app.db.session import AsyncSessionLocal
from app.integrations.object_storage import _LOCAL_FALLBACK_DIR, put_raw_diff
from app.main import app
from app.workers.retention import run_retention_cleanup

from conftest import unique_int


def _bearer(user: User) -> dict[str, str]:
    token = create_access_token(
        user_id=user.id,
        workspace_id=user.workspace_id,
        role=user.role.value,
        token_version=user.token_version,
    )
    return {"Authorization": f"Bearer {token}"}


async def test_workspace_erasure_deletes_workspace_data_and_diffs_without_touching_other_tenants(
    db, workspace, other_workspace, repo
):
    other_repo = Repo(
        workspace_id=other_workspace.id, github_repo_id=unique_int(), full_name=f"other-org/repo-{unique_int()}"
    )
    db.add(other_repo)
    await db.flush()

    admin = User(
        github_id=unique_int(),
        github_login="erase-admin",
        email=f"erase-admin-{unique_int()}@example.com",
        role=UserRole.WORKSPACE_ADMIN,
        workspace_id=workspace.id,
    )
    developer = User(
        github_id=unique_int(),
        github_login="erase-dev",
        email=f"erase-dev-{unique_int()}@example.com",
        role=UserRole.DEVELOPER,
        workspace_id=workspace.id,
    )
    diff_key = f"{repo.id}/erase-sha.diff"
    put_raw_diff(diff_key, "+erased diff")
    diff_file = _LOCAL_FALLBACK_DIR / diff_key.replace("/", "__")
    assert diff_file.exists()

    commit = Commit(
        repo_id=repo.id,
        sha=f"{unique_int():040d}"[:40],
        author_github_login="erase-dev",
        message="ENG-10 work",
        committed_at=datetime.now(timezone.utc),
        raw_diff_object_key=diff_key,
        linked_ticket_key="ENG-10",
    )
    pr = PullRequest(
        repo_id=repo.id,
        number=10,
        title="ENG-10 PR",
        author_github_login="erase-dev",
        state="open",
        opened_at=datetime.now(timezone.utc),
        linked_ticket_key="ENG-10",
    )
    ticket = Ticket(repo_id=repo.id, key="ENG-10", title="Erase me", status="done")
    other_ticket = Ticket(repo_id=other_repo.id, key="ENG-10", title="Keep me", status="done")
    db.add_all([admin, developer, commit, pr, ticket, other_ticket])
    await db.flush()

    snap = PullRequestSnapshot(
        repo_id=repo.id,
        pull_request_id=pr.id,
        head_sha=f"{unique_int():040d}"[:40],
        author_github_login="erase-dev",
        title="ENG-10 PR",
        raw_diff_object_key=diff_key,
        linked_ticket_key="ENG-10",
    )
    db.add(snap)
    await db.flush()

    db.add_all([
        EvidenceItem(commit_id=commit.id, ticket_key="ENG-10", kind="summary", description="commit evidence"),
        EvidenceItem(pull_request_snapshot_id=snap.id, ticket_key="ENG-10", kind="summary", description="pr evidence"),
        ConfidenceScore(ticket_id=ticket.id, score=90, rationale="ok"),
        ReconciliationFlag(
            ticket_id=ticket.id, repo_id=repo.id, flag_type=ReconciliationFlagType.LOW_CONFIDENCE, question="q"
        ),
    ])
    await db.commit()

    ws_id = workspace.id
    other_ticket_id = other_ticket.id

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Non-admin blocked
        dev_res = await client.delete("/settings/workspace?confirm=true", headers=_bearer(developer))
        assert dev_res.status_code == 403

        # Missing confirmation rejected
        unconfirmed = await client.delete("/settings/workspace", headers=_bearer(admin))
        assert unconfirmed.status_code == 400

        # Admin confirmed erasure succeeds
        ok_res = await client.delete("/settings/workspace?confirm=true", headers=_bearer(admin))
        assert ok_res.status_code == 200
        body = ok_res.json()
        assert body["erased"] is True
        assert body["repos_deleted"] == 1
        assert body["users_deleted"] == 2
        assert body["evidence_items_deleted"] == 2

    assert not diff_file.exists()
    async with AsyncSessionLocal() as verify_db:
        assert (await verify_db.execute(select(Repo).where(Repo.workspace_id == ws_id))).scalars().all() == []
        assert (await verify_db.execute(select(User).where(User.workspace_id == ws_id))).scalars().all() == []
        assert (await verify_db.execute(select(Ticket).where(Ticket.id == other_ticket_id))).scalar_one_or_none() is not None

        ws_refreshed = await verify_db.get(type(workspace), ws_id)
        assert ws_refreshed is not None
        assert ws_refreshed.status == WorkspaceStatus.CANCELED
        assert ws_refreshed.name == "[erased]"

        audit_rows = (
            await verify_db.execute(
                select(AuditLogEntry).where(
                    AuditLogEntry.workspace_id == ws_id, AuditLogEntry.action == "workspace.erased"
                )
            )
        ).scalars().all()
        assert len(audit_rows) == 1


async def test_run_retention_cleanup_enforces_retention_windows(db):
    now = datetime.now(timezone.utc)
    old_contact = ContactMessage(
        name="Old",
        email="old@example.com",
        reason="other",
        message="old",
        resolved_at=now - timedelta(days=800),
    )
    recent_contact = ContactMessage(
        name="Recent",
        email="recent@example.com",
        reason="other",
        message="recent",
        resolved_at=now - timedelta(days=30),
    )
    unresolved_old_contact = ContactMessage(
        name="Open",
        email="open@example.com",
        reason="other",
        message="open",
        resolved_at=None,
    )
    expired_token = RefreshToken(
        jti=f"old-{unique_int()}",
        family_id=uuid.uuid4(),
        subject_type="user",
        subject_id=uuid.uuid4(),
        expires_at=now - timedelta(days=45),
    )
    active_token = RefreshToken(
        jti=f"cur-{unique_int()}",
        family_id=uuid.uuid4(),
        subject_type="user",
        subject_id=uuid.uuid4(),
        expires_at=now + timedelta(days=20),
    )
    old_outbox = OutboxEvent(
        job_name="analyze_commit",
        payload_json={"args": [], "kwargs": {}},
        status="dispatched",
        dispatched_at=now - timedelta(days=120),
    )
    old_webhook = WebhookEvent(
        provider="stripe",
        event_id=f"old-evt-{unique_int()}",
        event_type="checkout.session.completed",
        payload={},
        status="processed",
        processed_at=now - timedelta(days=120),
    )
    db.add_all([old_contact, recent_contact, unresolved_old_contact, expired_token, active_token, old_outbox, old_webhook])
    await db.flush()
    old_contact_id = old_contact.id
    recent_contact_id = recent_contact.id
    unresolved_old_contact_id = unresolved_old_contact.id
    expired_token_id = expired_token.id
    active_token_id = active_token.id
    old_outbox_id = old_outbox.id
    old_webhook_id = old_webhook.id
    await db.commit()

    try:
        summary = await run_retention_cleanup()
        assert summary["contact_messages_deleted"] >= 1
        assert summary["refresh_tokens_deleted"] >= 1
        assert summary["outbox_events_deleted"] >= 1
        assert summary["webhook_events_deleted"] >= 1

        async with AsyncSessionLocal() as verify_db:
            assert await verify_db.get(ContactMessage, old_contact_id) is None
            assert await verify_db.get(ContactMessage, recent_contact_id) is not None
            assert await verify_db.get(ContactMessage, unresolved_old_contact_id) is not None
            assert await verify_db.get(RefreshToken, expired_token_id) is None
            assert await verify_db.get(RefreshToken, active_token_id) is not None
            assert await verify_db.get(OutboxEvent, old_outbox_id) is None
            assert await verify_db.get(WebhookEvent, old_webhook_id) is None
    finally:
        await db.execute(
            text("DELETE FROM contact_messages WHERE id IN (:a, :b, :c)"),
            {"a": old_contact_id, "b": recent_contact_id, "c": unresolved_old_contact_id},
        )
        await db.execute(text("DELETE FROM refresh_tokens WHERE id = :id"), {"id": active_token_id})
        await db.commit()


async def test_operator_erase_requires_typed_account_name(db):
    """One empty POST used to permanently wipe a customer workspace."""
    from app.auth.security import create_admin_access_token, hash_password
    from app.db.models import AdminAccount, Workspace
    from app.main import app

    n = unique_int()
    operator = AdminAccount(email=f"erase-op-{n}@example.com", password_hash=hash_password("x" * 16))
    workspace = Workspace(name=f"erase-confirm-{n}", account_login=f"erase-confirm-{n}", github_installation_id=n)
    db.add_all([operator, workspace])
    await db.commit()
    headers = {"Authorization": f"Bearer {create_admin_access_token(admin_id=operator.id, token_version=operator.token_version)}"}
    url = f"/admin/workspaces/{workspace.id}/erase"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post(url, headers=headers)).status_code == 422
        assert (await client.post(url, headers=headers, json={"confirm_account_login": "wrong"})).status_code == 400
        await db.refresh(workspace)
        assert workspace.name == f"erase-confirm-{n}"  # untouched

        ok = await client.post(url, headers=headers, json={"confirm_account_login": f"erase-confirm-{n}"})
        assert ok.status_code == 200 and ok.json()["erased"] is True

    # The GitHub installation is released, so a reinstall creates a fresh workspace.
    await db.refresh(workspace)
    assert workspace.account_login == "[erased]"
    assert workspace.github_installation_id == -n
