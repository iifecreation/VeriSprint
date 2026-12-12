"""
Tests for workspace erasure (`DELETE /settings/workspace` & `erase_workspace_data`)
and scheduled data retention (`run_retention_cleanup`).
"""
import uuid
from datetime import datetime, timedelta, timezone

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app.auth.security import create_access_token, hash_password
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


def _bearer(user: User, auth_time: int | None = None, impersonated_by=None) -> dict[str, str]:
    token = create_access_token(
        user_id=user.id,
        workspace_id=user.workspace_id,
        role=user.role.value,
        token_version=user.token_version,
        auth_time=auth_time,
        impersonated_by=impersonated_by,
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
        role=UserRole.OWNER,
        password_hash=hash_password("correct horse battery staple"),
        workspace_id=workspace.id,
    )
    developer = User(
        github_id=unique_int(),
        github_login="erase-dev",
        email=f"erase-dev-{unique_int()}@example.com",
        role=UserRole.DEVELOPER,
        workspace_id=workspace.id,
    )
    ws_admin = User(github_id=unique_int(), github_login="erase-wsadmin", email=f"erase-wsadmin-{unique_int()}@example.com",
                    role=UserRole.WORKSPACE_ADMIN, workspace_id=workspace.id)  # GitHub sign-in only, no password
    db.add(ws_admin)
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
        # R10: the old one-click endpoint is retired.
        assert (await client.delete("/settings/workspace?confirm=true", headers=_bearer(admin))).status_code == 410
        good = {"confirm_workspace_name": workspace.name, "password": "correct horse battery staple"}
        url = "/settings/workspace/erase"
        # Only owners: developers and workspace admins are refused.
        assert (await client.post(url, json=good, headers=_bearer(developer))).status_code == 403
        assert (await client.post(url, json=good, headers=_bearer(ws_admin))).status_code == 403
        # Typed name must match, on the server.
        assert (await client.post(url, json={**good, "confirm_workspace_name": "DELETE"}, headers=_bearer(admin))).status_code == 400
        assert (await client.post(url, json={"password": good["password"]}, headers=_bearer(admin))).status_code == 422
        # Re-authentication: the password is checked; a recent sign-in isn't enough for password accounts.
        now = int(datetime.now(timezone.utc).timestamp())
        assert (await client.post(url, json={**good, "password": "wrong"}, headers=_bearer(admin, auth_time=now))).status_code == 403
        assert (await client.post(url, json={**good, "password": None}, headers=_bearer(admin, auth_time=now))).status_code == 403
        # An operator's view-as session can never erase.
        imp = await client.post(url, json=good, headers=_bearer(admin, impersonated_by=uuid.uuid4()))
        assert imp.status_code == 403 and "view-as" in imp.json()["detail"]
        async with AsyncSessionLocal() as audit_db:
            reasons = sorted(e.after_json["reason"] for e in (await audit_db.execute(
                select(AuditLogEntry).where(AuditLogEntry.workspace_id == ws_id,
                                            AuditLogEntry.action == "workspace.erase_denied"))).scalars())
        assert reasons == ["bad_password", "bad_password", "impersonated_session", "name_mismatch"]

        ok_res = await client.post(url, json=good, headers=_bearer(admin))
        assert ok_res.status_code == 200
        body = ok_res.json()
        assert body["erased"] is True
        assert body["repos_deleted"] == 1
        assert body["users_deleted"] == 3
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
        pw = "x" * 16
        assert (await client.post(url, headers=headers, json={"confirm_account_login": "wrong", "password": pw})).status_code == 400
        right = {"confirm_account_login": f"erase-confirm-{n}"}
        # R10: re-authentication is required at the moment of erasure.
        assert (await client.post(url, headers=headers, json=right)).status_code == 422
        assert (await client.post(url, headers=headers, json={**right, "password": "y" * 16})).status_code == 403
        # With MFA on, the password alone isn't enough.
        from app.auth import totp
        from app.auth.secrets_crypto import encrypt_secret
        secret = totp.generate_secret()
        operator.mfa_secret = encrypt_secret(secret)
        operator.mfa_enabled_at = datetime.now(timezone.utc)
        await db.commit()
        assert (await client.post(url, headers=headers, json={**right, "password": pw})).status_code == 403
        assert (await client.post(url, headers=headers, json={**right, "password": pw, "mfa_code": "000000"})).status_code == 403
        await db.refresh(workspace)
        assert workspace.name == f"erase-confirm-{n}"  # untouched
        denied = (await db.execute(select(AuditLogEntry).where(AuditLogEntry.action == "admin.workspace_erase_denied",
                                                               AuditLogEntry.entity_id == str(workspace.id)))).scalars().all()
        assert len(denied) == 3

        ok = await client.post(url, headers=headers, json={**right, "password": pw, "mfa_code": totp.code_at(secret, totp.current_step())})
        assert ok.status_code == 200 and ok.json()["erased"] is True

    # The GitHub installation is released, so a reinstall creates a fresh workspace.
    await db.refresh(workspace)
    assert workspace.account_login == "[erased]"
    assert workspace.github_installation_id == -n


async def test_erasure_for_github_only_owner_needs_a_recent_sign_in(db, workspace):
    """R10: accounts without a password re-authenticate by signing in again;
    the sign-in time survives token refreshes, so refreshing doesn't count."""
    from app.auth.refresh import issue_user_token_pair, rotate_user_refresh_token

    owner = User(github_id=unique_int(), github_login="gh-owner", email=f"gh-owner-{unique_int()}@example.com",
                 role=UserRole.OWNER, workspace_id=workspace.id)
    db.add(owner)
    await db.commit()
    ws_id, name = workspace.id, workspace.name
    url, body = "/settings/workspace/erase", {"confirm_workspace_name": name}
    old = int((datetime.now(timezone.utc) - timedelta(minutes=30)).timestamp())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post(url, json=body, headers=_bearer(owner, auth_time=old))
        assert r.status_code == 403 and "sign in again" in r.json()["detail"]
        assert (await client.post(url, json=body, headers=_bearer(owner))).status_code == 403  # no sign-in time at all

        # A refreshed session keeps the original (old) sign-in time.
        pair = await issue_user_token_pair(db, owner)
        await db.commit()
        from app.auth.security import create_refresh_token, decode_token
        stale = create_refresh_token(user_id=owner.id, token_version=owner.token_version,
                                     jti=decode_token(pair["refresh_token"], expected_type="refresh")["jti"],
                                     family_id=uuid.UUID(decode_token(pair["refresh_token"], expected_type="refresh")["fid"]),
                                     auth_time=old)
        _, refreshed = await rotate_user_refresh_token(db, stale)
        assert decode_token(refreshed["access_token"], expected_type="access")["auth_time"] == old
        assert (await client.post(url, json=body, headers={"Authorization": f"Bearer {refreshed['access_token']}"})).status_code == 403

        # A fresh sign-in works.
        fresh = decode_token(pair["access_token"], expected_type="access")
        assert abs(fresh["auth_time"] - int(datetime.now(timezone.utc).timestamp())) < 60
        ok = await client.post(url, json=body, headers={"Authorization": f"Bearer {pair['access_token']}"})
        assert ok.status_code == 200 and ok.json()["workspace_id"] == str(ws_id)
