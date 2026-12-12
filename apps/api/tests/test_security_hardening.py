"""
Regression tests for critical & high-severity security and ingestion blockers:
  1. Composite OIDC (issuer, subject) identity across IdPs + long issuer URLs
  2. GitHub OAuth state + PKCE validation (login-CSRF protection)
  3. Refresh-token-family rotation & replay revocation (user + admin)
  4. Production config validation rejecting default/empty secrets & fail-closed webhook sigs
  5. Billing webhook HTTP 500 on failure, WebhookEvent inbox dedupe, and operator replay
  6. Outbox / enqueue-after-commit ordering + PR-snapshot vs real Commit separation
"""
import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi import HTTPException, Request, Response
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.auth.secrets_crypto import decrypt_config_secrets, decrypt_secret, is_encrypted
from app.auth.security import hash_password
from app.config import Settings
from app.db.models import (
    AdminAccount,
    AuditLogEntry,
    Commit,
    ConfidenceScore,
    EvidenceItem,
    EvidenceKind,
    Integration,
    PullRequest,
    PullRequestSnapshot,
    ReconciliationFlag,
    ReconciliationFlagType,
    Repo,
    Ticket,
    User,
    UserRole,
    WebhookEvent,
    WorkspaceSSOConfig,
)
from app.db.session import AsyncSessionLocal
from app.integrations.sso_client import resolve_oidc_config
from app.main import app
from app.routers import auth as auth_router
from app.routers import billing as billing_router
from app.routers import github_app as github_app_router
from app.routers import sso as sso_router
from app.routers.admin import replay_webhook_event
from app.routers.admin_auth import admin_login, admin_refresh
from app.routers.integrations import connect_integration
from app.routers.sso_config import upsert_sso_config
from app.routers.tickets import get_impact_map, list_tickets
from app.schemas import (
    IntegrationConnectRequest,
    LoginRequest,
    RefreshRequest,
    WorkspaceSSOConfigUpsert,
)
from app.workers import analysis as analysis_worker
from app.workers import confidence as confidence_worker
from app.workers import ingestion as ingestion_worker

from conftest import unique_int


def _fake_request(path: str = "/auth/login") -> Request:
    return Request({"type": "http", "method": "POST", "path": path, "headers": [], "client": ("127.0.0.1", 12345)})


# ---------------------------------------------------------------------------
# 1. Composite SSO (issuer, subject) identity
# ---------------------------------------------------------------------------


async def test_sso_isolates_identical_subject_across_different_issuers(
    db, workspace, other_workspace, monkeypatch
):
    issuer_a = "https://login.microsoftonline.com/11111111-2222-3333-4444-555555555555/v2.0"  # > 64 chars
    issuer_b = "https://dev-98765432.okta.com/oauth2/default"
    shared_sub = f"shared-sub-{unique_int()}"

    cfg_a = WorkspaceSSOConfig(
        workspace_id=workspace.id, issuer=issuer_a, client_id="c-a", client_secret="s-a", enabled=True
    )
    cfg_b = WorkspaceSSOConfig(
        workspace_id=other_workspace.id, issuer=issuer_b, client_id="c-b", client_secret="s-b", enabled=True
    )
    db.add_all([cfg_a, cfg_b])
    await db.commit()

    def _fake_build_url(config, state, challenge):
        return f"{config.issuer}/authorize?state={state}"

    monkeypatch.setattr(sso_router, "build_authorize_url", _fake_build_url)

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Login 1: Workspace A / Issuer A
            login_a = await client.get(
                f"/auth/sso/login?workspace={workspace.account_login}", follow_redirects=False
            )
            assert login_a.status_code == 307
            state_a = parse_qs(urlparse(login_a.headers["location"]).query)["state"][0]

            monkeypatch.setattr(
                sso_router,
                "exchange_code_for_claims",
                lambda cfg, code, verifier: {
                    "iss": issuer_a,
                    "sub": shared_sub,
                    "email": f"alice-{unique_int()}@a.example.com",
                    "name": "Alice A",
                },
            )
            cb_a = await client.get(
                f"/auth/sso/callback?code=code-a&state={state_a}",
                follow_redirects=False,
            )
            assert cb_a.status_code == 307

            # Login 2: Workspace B / Issuer B with the exact same `sub`
            login_b = await client.get(
                f"/auth/sso/login?workspace={other_workspace.account_login}", follow_redirects=False
            )
            assert login_b.status_code == 307
            state_b = parse_qs(urlparse(login_b.headers["location"]).query)["state"][0]

            monkeypatch.setattr(
                sso_router,
                "exchange_code_for_claims",
                lambda cfg, code, verifier: {
                    "iss": issuer_b,
                    "sub": shared_sub,
                    "email": f"bob-{unique_int()}@b.example.com",
                    "name": "Bob B",
                },
            )
            cb_b = await client.get(
                f"/auth/sso/callback?code=code-b&state={state_b}",
                follow_redirects=False,
            )
            assert cb_b.status_code == 307

        users_a = (
            await db.execute(select(User).where(User.workspace_id == workspace.id, User.sso_subject == shared_sub))
        ).scalars().all()
        users_b = (
            await db.execute(
                select(User).where(User.workspace_id == other_workspace.id, User.sso_subject == shared_sub)
            )
        ).scalars().all()
        assert len(users_a) == 1
        assert len(users_b) == 1
        assert users_a[0].id != users_b[0].id
        assert users_a[0].sso_provider == issuer_a
        assert users_b[0].sso_provider == issuer_b
    finally:
        await db.execute(
            text("DELETE FROM workspace_sso_configs WHERE workspace_id IN (:a, :b)"),
            {"a": workspace.id, "b": other_workspace.id},
        )
        await db.commit()


# ---------------------------------------------------------------------------
# 2. GitHub OAuth state & PKCE validation
# ---------------------------------------------------------------------------


async def test_github_oauth_requires_and_validates_state_and_pkce(db, monkeypatch):
    captured_token_post: dict = {}

    class _FakeResp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class _FakeHttpxClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            captured_token_post["data"] = kwargs.get("data", {})
            return _FakeResp({"access_token": "gho_test_token"})

        async def get(self, url, **kwargs):
            if url == auth_router.GITHUB_USER_URL:
                return _FakeResp({"id": unique_int(), "login": f"gh-user-{unique_int()}", "name": "GH Tester"})
            return _FakeResp([])

    monkeypatch.setattr(auth_router.httpx, "AsyncClient", _FakeHttpxClient)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as anon_client:
        # Missing cookie -> 400 (use a separate client without the login cookie)
        login_res_for_state = await anon_client.get("/auth/github/login", follow_redirects=False)
        query = parse_qs(urlparse(login_res_for_state.headers["location"]).query)
        assert "state" in query
        assert query.get("code_challenge_method") == ["S256"]
        assert auth_router.GITHUB_OAUTH_STATE_COOKIE in login_res_for_state.cookies

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as fresh_client:
        no_cookie = await fresh_client.get(
            f"/auth/github/callback?code=abc&state={query['state'][0]}", follow_redirects=False
        )
        assert no_cookie.status_code == 400

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        login_res = await client.get("/auth/github/login", follow_redirects=False)
        query2 = parse_qs(urlparse(login_res.headers["location"]).query)

        # Mismatched state -> 400
        bad_state = await client.get(
            "/auth/github/callback?code=abc&state=wrong-state",
            follow_redirects=False,
        )
        assert bad_state.status_code == 400

        # Valid state + cookie -> 307 with tokens and cookie cleared
        ok_res = await client.get(
            f"/auth/github/callback?code=abc&state={query2['state'][0]}",
            follow_redirects=False,
        )
        assert ok_res.status_code == 307
        fragment_str = urlparse(ok_res.headers["location"]).fragment
        assert "access_token=" in fragment_str
        assert "refresh_token=" not in fragment_str
        assert "verisprint_refresh" in ok_res.cookies
        assert "code_verifier" in captured_token_post["data"]

    # Clean up the created unattached user
    fragment = parse_qs(urlparse(ok_res.headers["location"]).fragment)
    from app.auth.security import decode_token

    sub = decode_token(fragment["access_token"][0], expected_type="access")["sub"]
    await db.execute(text("DELETE FROM refresh_tokens WHERE subject_id = :id"), {"id": uuid.UUID(sub)})
    await db.execute(text("DELETE FROM audit_log_entries WHERE actor_user_id = :id"), {"id": uuid.UUID(sub)})
    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": uuid.UUID(sub)})
    await db.commit()


async def test_github_oauth_retries_transient_timeout_and_redirects_on_outage(db, monkeypatch):
    calls = {"user_get": 0}

    class _FakeResp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class _RetryingClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            assert kwargs.get("timeout", 0) >= 15
            return _FakeResp({"access_token": "gho_retry_token"})

        async def get(self, url, **kwargs):
            if url == auth_router.GITHUB_USER_URL:
                calls["user_get"] += 1
                if calls["user_get"] == 1:
                    raise httpx.ReadTimeout("simulated transient timeout")
                return _FakeResp({"id": unique_int(), "login": f"gh-retry-{unique_int()}", "name": "Retry User"})
            return _FakeResp([])

    monkeypatch.setattr(auth_router.httpx, "AsyncClient", _RetryingClient)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        login_res = await client.get("/auth/github/login", follow_redirects=False)
        query = parse_qs(urlparse(login_res.headers["location"]).query)
        ok_res = await client.get(
            f"/auth/github/callback?code=abc&state={query['state'][0]}",
            follow_redirects=False,
        )
        assert ok_res.status_code == 307
        assert calls["user_get"] == 2
        assert "access_token=" in urlparse(ok_res.headers["location"]).fragment

    from app.auth.security import decode_token

    sub = decode_token(parse_qs(urlparse(ok_res.headers["location"]).fragment)["access_token"][0], expected_type="access")["sub"]
    await db.execute(text("DELETE FROM refresh_tokens WHERE subject_id = :id"), {"id": uuid.UUID(sub)})
    await db.execute(text("DELETE FROM audit_log_entries WHERE actor_user_id = :id"), {"id": uuid.UUID(sub)})
    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": uuid.UUID(sub)})
    await db.commit()

    class _AlwaysTimeoutClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            raise httpx.ReadTimeout("github token timeout")

        async def get(self, url, **kwargs):
            return _FakeResp([])

    monkeypatch.setattr(auth_router.httpx, "AsyncClient", _AlwaysTimeoutClient)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        login_res2 = await client.get("/auth/github/login", follow_redirects=False)
        query2 = parse_qs(urlparse(login_res2.headers["location"]).query)
        err_res = await client.get(
            f"/auth/github/callback?code=abc&state={query2['state'][0]}",
            follow_redirects=False,
        )
        assert err_res.status_code == 307
        assert err_res.headers["location"].endswith("/login?error=github_unreachable")


# ---------------------------------------------------------------------------
# 3. Refresh-token-family rotation & replay detection
# ---------------------------------------------------------------------------


async def test_user_refresh_replay_revokes_entire_family(db, workspace):
    email = f"refresh-user-{unique_int()}@example.com"
    user = User(
        email=email,
        password_hash=hash_password("strong-password-123"),
        role=UserRole.DEVELOPER,
        workspace_id=workspace.id,
    )
    db.add(user)
    await db.commit()

    pair1 = await auth_router.login(LoginRequest(email=email, password="strong-password-123"), _fake_request(), Response(), db)
    pair2 = await auth_router.refresh(RefreshRequest(refresh_token=pair1.refresh_token), Response(), db)
    assert pair2.refresh_token != pair1.refresh_token
    pair3 = await auth_router.refresh(RefreshRequest(refresh_token=pair2.refresh_token), Response(), db)

    # Replay of pair1 after its replacement was used: theft, not a retry -> 401
    with pytest.raises(HTTPException) as exc1:
        await auth_router.refresh(RefreshRequest(refresh_token=pair1.refresh_token), Response(), db)
    assert exc1.value.status_code == 401

    # The newest token in the same family must ALSO now be revoked -> 401
    with pytest.raises(HTTPException) as exc2:
        await auth_router.refresh(RefreshRequest(refresh_token=pair3.refresh_token), Response(), db)
    assert exc2.value.status_code == 401


async def test_user_refresh_replay_after_grace_window_revokes_family(db, workspace):
    email = f"refresh-late-{unique_int()}@example.com"
    user = User(email=email, password_hash=hash_password("strong-password-123"), role=UserRole.DEVELOPER,
                workspace_id=workspace.id)
    db.add(user)
    await db.commit()
    pair1 = await auth_router.login(LoginRequest(email=email, password="strong-password-123"), _fake_request(), Response(), db)
    pair2 = await auth_router.refresh(RefreshRequest(refresh_token=pair1.refresh_token), Response(), db)
    await db.execute(text("UPDATE refresh_tokens SET used_at = used_at - interval '21 seconds' "
                          "WHERE subject_id = :id AND used_at IS NOT NULL"), {"id": user.id})
    await db.commit()
    with pytest.raises(HTTPException):
        await auth_router.refresh(RefreshRequest(refresh_token=pair1.refresh_token), Response(), db)
    with pytest.raises(HTTPException):
        await auth_router.refresh(RefreshRequest(refresh_token=pair2.refresh_token), Response(), db)


async def test_user_refresh_retry_within_grace_keeps_one_live_token(db, workspace):
    """A page reload that drops a refresh response must not sign the user out:
    the previous token works once more, and the dropped replacement is revoked."""
    email = f"refresh-retry-{unique_int()}@example.com"
    user = User(email=email, password_hash=hash_password("strong-password-123"), role=UserRole.DEVELOPER,
                workspace_id=workspace.id)
    db.add(user)
    await db.commit()
    pair1 = await auth_router.login(LoginRequest(email=email, password="strong-password-123"), _fake_request(), Response(), db)
    dropped = await auth_router.refresh(RefreshRequest(refresh_token=pair1.refresh_token), Response(), db)
    retried = await auth_router.refresh(RefreshRequest(refresh_token=pair1.refresh_token), Response(), db)
    assert retried.refresh_token not in (pair1.refresh_token, dropped.refresh_token)
    with pytest.raises(HTTPException):  # the dropped replacement no longer works
        await auth_router.refresh(RefreshRequest(refresh_token=dropped.refresh_token), Response(), db)
    nxt = await auth_router.refresh(RefreshRequest(refresh_token=retried.refresh_token), Response(), db)
    assert nxt.access_token


async def test_admin_refresh_replay_revokes_entire_family(db):
    email = f"refresh-admin-{unique_int()}@example.com"
    admin = AdminAccount(email=email, password_hash=hash_password("strong-admin-password-123"))
    db.add(admin)
    await db.commit()

    try:
        pair1 = await admin_login(
            LoginRequest(email=email, password="strong-admin-password-123"),
            _fake_request("/admin/auth/login"),
            Response(),
            db,
        )
        pair2 = await admin_refresh(RefreshRequest(refresh_token=pair1.refresh_token), Response(), db)

        with pytest.raises(HTTPException) as exc1:
            await admin_refresh(RefreshRequest(refresh_token=pair1.refresh_token), Response(), db)
        assert exc1.value.status_code == 401

        with pytest.raises(HTTPException) as exc2:
            await admin_refresh(RefreshRequest(refresh_token=pair2.refresh_token), Response(), db)
        assert exc2.value.status_code == 401
    finally:
        await db.execute(text("DELETE FROM refresh_tokens WHERE subject_id = :id"), {"id": admin.id})
        await db.execute(text("DELETE FROM audit_log_entries WHERE actor = :actor"), {"actor": email})
        await db.execute(text("DELETE FROM admin_accounts WHERE id = :id"), {"id": admin.id})
        await db.commit()


# ---------------------------------------------------------------------------
# 4. Production configuration validation & fail-closed webhook signatures
# ---------------------------------------------------------------------------


# A non-default password: the production check refuses the dev default.
_PROD_DB_URL = "postgresql+asyncpg://app:strong-password@db:5432/verisprint"


def test_production_settings_rejects_default_or_empty_secrets():
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(
            _env_file=None,
            ENV="production",
            DATABASE_URL=_PROD_DB_URL,
            JWT_SECRET="dev-jwt-secret-change-me",
            SESSION_SECRET="b" * 32,
            GITHUB_WEBHOOK_SECRET="gh-secret",
        )

    with pytest.raises(ValueError, match="SESSION_SECRET"):
        Settings(
            _env_file=None,
            ENV="production",
            DATABASE_URL=_PROD_DB_URL,
            JWT_SECRET="a" * 32,
            SESSION_SECRET="dev-secret-change-me",
            GITHUB_WEBHOOK_SECRET="gh-secret",
        )

    with pytest.raises(ValueError, match="GITHUB_WEBHOOK_SECRET"):
        Settings(
            _env_file=None,
            ENV="production",
            DATABASE_URL=_PROD_DB_URL,
            JWT_SECRET="a" * 32,
            SESSION_SECRET="b" * 32,
            GITHUB_WEBHOOK_SECRET="",
        )

    ok = Settings(
        _env_file=None,
        ENV="production",
        DATABASE_URL=_PROD_DB_URL,
        JWT_SECRET="a" * 32,
        SESSION_SECRET="b" * 32,
        GITHUB_WEBHOOK_SECRET="gh-secret",
    )
    assert ok.env == "production"


def test_github_webhook_verify_signature_fails_closed_in_production(monkeypatch):
    prod_settings = Settings(
        _env_file=None,
        ENV="production",
        DATABASE_URL=_PROD_DB_URL,
        JWT_SECRET="a" * 32,
        SESSION_SECRET="b" * 32,
        GITHUB_WEBHOOK_SECRET="gh-secret",
    )
    # Simulate an empty secret in a production-like setting object
    monkeypatch.setattr(
        github_app_router,
        "settings",
        prod_settings.model_copy(update={"github_webhook_secret": ""}),
    )
    with pytest.raises(HTTPException) as exc:
        github_app_router._verify_signature(b"{}", None)
    assert exc.value.status_code == 503


# ---------------------------------------------------------------------------
# 5. Billing webhook 500 on failure, WebhookEvent inbox dedupe, and replay
# ---------------------------------------------------------------------------


async def test_billing_webhook_returns_500_on_error_records_inbox_and_replays(db, workspace, monkeypatch):
    event_id = f"evt_{unique_int()}"
    payload_dict = {
        "id": event_id,
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test_1",
                "client_reference_id": str(workspace.id),
                "customer": "cus_test_1",
                "subscription": "sub_test_1",
            }
        },
    }

    class _FakeEvent:
        id = event_id
        type = "checkout.session.completed"

        class data:
            object = payload_dict["data"]["object"]

    monkeypatch.setattr(billing_router, "construct_webhook_event", lambda payload, sig: _FakeEvent())

    async def _boom(session, obj):
        raise RuntimeError("transient DB error")

    orig_handler = billing_router._handle_checkout_completed
    monkeypatch.setattr(billing_router, "_handle_checkout_completed", _boom)

    admin = AdminAccount(email=f"replay-admin-{unique_int()}@example.com", password_hash=hash_password("pw-12345678"))
    db.add(admin)
    await db.commit()

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            fail_res = await client.post(
                "/billing/webhook",
                content=b'{"id":"' + event_id.encode() + b'","type":"checkout.session.completed"}',
                headers={"stripe-signature": "t=1,v1=sig"},
            )
            assert fail_res.status_code == 500

        failed_row = (
            await db.execute(
                select(WebhookEvent).where(WebhookEvent.provider == "stripe", WebhookEvent.event_id == event_id)
            )
        ).scalar_one()
        assert failed_row.status == "failed"
        assert "transient DB error" in (failed_row.last_error or "")

        # Restore working handler and replay as operator
        monkeypatch.setattr(billing_router, "_handle_checkout_completed", orig_handler)
        replayed = await replay_webhook_event(failed_row.id, admin=admin, db=db)
        assert replayed.status == "processed"

        # Subsequent duplicate delivery short-circuits cleanly
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            dup_res = await client.post(
                "/billing/webhook",
                json=payload_dict,
                headers={"stripe-signature": "t=1,v1=sig"},
            )
            assert dup_res.status_code == 200
            assert dup_res.json().get("duplicate") is True
    finally:
        await db.execute(text("DELETE FROM error_events WHERE source = 'billing'"))
        await db.execute(text("DELETE FROM webhook_events WHERE event_id = :eid"), {"eid": event_id})
        await db.execute(text("DELETE FROM audit_log_entries WHERE actor = :actor"), {"actor": admin.email})
        await db.execute(text("DELETE FROM admin_accounts WHERE id = :id"), {"id": admin.id})
        await db.commit()


# ---------------------------------------------------------------------------
# 6. Outbox enqueue-after-commit + PR snapshots separated from real Commits
# ---------------------------------------------------------------------------


async def test_ingest_push_commits_before_enqueue_and_pr_snapshot_does_not_collide(
    db, workspace, other_workspace, repo, monkeypatch
):
    head_sha = f"{unique_int():040d}"[:40]
    other_repo = Repo(
        workspace_id=other_workspace.id, github_repo_id=unique_int(), full_name=f"other-org/repo-{unique_int()}"
    )
    db.add(other_repo)
    await db.flush()

    ticket = Ticket(repo_id=repo.id, key="ENG-777", title="Own ticket", status="in_progress")
    other_ticket = Ticket(repo_id=other_repo.id, key="ENG-777", title="Other ticket", status="in_progress")
    db.add_all([ticket, other_ticket])
    await db.commit()

    monkeypatch.setattr(ingestion_worker, "put_raw_diff", lambda key, diff: None)
    monkeypatch.setattr(
        ingestion_worker,
        "fetch_commit_details",
        lambda inst_id, full_name, sha: {
            "diff": "+print('real commit')",
            "file_paths": ["src/app.py"],
            "additions": 12,
            "deletions": 2,
        },
    )
    monkeypatch.setattr(ingestion_worker, "fetch_pull_request_files", lambda *a: ["app/feature.py"])
    monkeypatch.setattr(
        ingestion_worker,
        "fetch_pull_request_diff",
        lambda inst_id, full_name, number: "+print('pr diff')",
    )

    observed_visible_in_enqueue: list[bool] = []
    dispatched_jobs: list[tuple[str, tuple]] = []

    async def _checking_enqueue(job_name: str, *args, **kwargs):
        dispatched_jobs.append((job_name, args))
        if job_name == "analyze_commit":
            async with AsyncSessionLocal() as fresh:
                row = await fresh.get(Commit, uuid.UUID(args[0]))
                observed_visible_in_enqueue.append(row is not None)
        elif job_name == "analyze_pull_request_snapshot":
            async with AsyncSessionLocal() as fresh:
                row = await fresh.get(PullRequestSnapshot, uuid.UUID(args[0]))
                observed_visible_in_enqueue.append(row is not None)

    monkeypatch.setattr("app.queue.outbox.enqueue", _checking_enqueue)

    # First: PR opened at head_sha (must create PullRequestSnapshot, NOT a Commit!)
    pr_payload = {
        "action": "opened",
        "installation": {"id": workspace.github_installation_id},
        "repository": {"full_name": repo.full_name},
        "pull_request": {
            "number": 42,
            "title": "ENG-777 Add feature",
            "body": "Implements ENG-777",
            "state": "open",
            "merged": False,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "user": {"login": "alice"},
            "head": {"sha": head_sha},
            "additions": 12,
            "deletions": 2,
            "changed_files": 1,
        },
    }
    await ingestion_worker.ingest_pull_request({}, pr_payload)
    # Redelivery of the same PR head_sha must be idempotent
    await ingestion_worker.ingest_pull_request({}, pr_payload)

    # Next: Push event with the EXACT SAME sha must succeed and keep real Commit metrics
    push_payload = {
        "installation": {"id": workspace.github_installation_id},
        "repository": {"full_name": repo.full_name},
        "commits": [
            {
                "id": head_sha,
                "message": "ENG-777 real push commit",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "author": {"username": "alice"},
                "added": ["src/app.py"],
                "modified": [],
                "removed": [],
            }
        ],
    }
    await ingestion_worker.ingest_push({}, push_payload)

    try:
        # Every job saw its DB row already committed when enqueue fired!
        assert observed_visible_in_enqueue == [True, True]
        assert [j[0] for j in dispatched_jobs] == [
            "analyze_pull_request_snapshot",
            "analyze_commit",
            "classify_code_provenance",
        ]

        snapshots = (
            await db.execute(select(PullRequestSnapshot).where(PullRequestSnapshot.repo_id == repo.id))
        ).scalars().all()
        commits = (await db.execute(select(Commit).where(Commit.repo_id == repo.id))).scalars().all()
        assert len(snapshots) == 1
        assert len(commits) == 1
        assert commits[0].sha == head_sha
        assert commits[0].files_changed == 1
        assert commits[0].additions == 12
        assert commits[0].touched_file_paths == ["src/app.py"]

        # Analyze the PR snapshot and verify evidence flows into confidence + impact map
        # without leaking across workspaces with the same ticket key.
        monkeypatch.setattr(analysis_worker, "get_raw_diff", lambda key: "+diff")
        monkeypatch.setattr(
            analysis_worker,
            "analyze_commit_diff",
            lambda msg, diff: {
                "ticket_key": "ENG-777",
                "summary": "OWN_PR_SNAPSHOT_SUMMARY",
                "evidence_items": [
                    {"kind": "test_added", "description": "OWN_PR_TEST", "file_path": "src/pr_own.py"}
                ],
            },
        )
        await analysis_worker.analyze_pull_request_snapshot({}, str(snapshots[0].id))

        # Foreign PR snapshot with the same ticket key in other_repo
        foreign_pr = PullRequest(
            repo_id=other_repo.id,
            number=99,
            title="ENG-777 Foreign",
            author_github_login="eve",
            state="open",
            opened_at=datetime.now(timezone.utc),
            linked_ticket_key="ENG-777",
        )
        db.add(foreign_pr)
        await db.flush()
        foreign_snap = PullRequestSnapshot(
            repo_id=other_repo.id,
            pull_request_id=foreign_pr.id,
            head_sha=f"{unique_int():040d}"[:40],
            author_github_login="eve",
            title="ENG-777 Foreign",
            raw_diff_object_key="diffs/foreign",
            linked_ticket_key="ENG-777",
            status="analyzed",
        )
        db.add(foreign_snap)
        await db.flush()
        db.add(
            EvidenceItem(
                pull_request_snapshot_id=foreign_snap.id,
                ticket_key="ENG-777",
                kind="risk",
                description="FOREIGN_SECRET_RISK",
                file_path="src/foreign_secret.py",
            )
        )
        await db.commit()

        captured_evidence: list[dict] = []
        monkeypatch.setattr(
            confidence_worker,
            "score_ticket_confidence",
            lambda title, status, ev: (captured_evidence.extend(ev) or {"score": 88, "rationale": "solid"}),
        )
        await confidence_worker.compute_confidence({}, str(ticket.id))
        descriptions = {e["description"] for e in captured_evidence}
        assert "OWN_PR_TEST" in descriptions
        assert "FOREIGN_SECRET_RISK" not in descriptions

        admin_user = User(
            github_id=unique_int(), github_login="impact-tester", role=UserRole.WORKSPACE_ADMIN, workspace_id=workspace.id
        )
        db.add(admin_user)
        await db.commit()
        impact = await get_impact_map(ticket=ticket, db=db)
        assert [entry.file_path for entry in impact] == ["src/pr_own.py"]
    finally:
        await db.execute(text("DELETE FROM outbox_events"))
        await db.commit()


# ---------------------------------------------------------------------------
# 7. Cookie-based /auth/session + /admin/auth/session + cookie logout
# ---------------------------------------------------------------------------


async def test_cookie_session_bootstrap_and_logout_for_user_and_admin(db, workspace):
    email = f"cookie-user-{unique_int()}@example.com"
    user = User(
        email=email,
        password_hash=hash_password("cookie-user-pass-123"),
        role=UserRole.WORKSPACE_ADMIN,
        workspace_id=workspace.id,
    )
    admin_email = f"cookie-admin-{unique_int()}@example.com"
    admin = AdminAccount(email=admin_email, password_hash=hash_password("cookie-admin-pass-123"))
    db.add_all([user, admin])
    await db.commit()

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            login_res = await client.post(
                "/auth/login", json={"email": email, "password": "cookie-user-pass-123"}
            )
            assert login_res.status_code == 200
            assert "verisprint_refresh" in login_res.cookies

            session_res = await client.post("/auth/session")
            assert session_res.status_code == 200
            assert session_res.json()["access_token"]

            logout_res = await client.post("/auth/logout")
            assert logout_res.status_code == 200

            after_logout = await client.post("/auth/session")
            assert after_logout.status_code == 401

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as admin_client:
            a_login = await admin_client.post(
                "/admin/auth/login", json={"email": admin_email, "password": "cookie-admin-pass-123"}
            )
            assert a_login.status_code == 200
            assert "verisprint_admin_refresh" in a_login.cookies

            a_session = await admin_client.post("/admin/auth/session")
            assert a_session.status_code == 200
            assert a_session.json()["access_token"]

            a_logout = await admin_client.post("/admin/auth/logout")
            assert a_logout.status_code == 200

            a_after = await admin_client.post("/admin/auth/session")
            assert a_after.status_code == 401
    finally:
        await db.execute(text("DELETE FROM refresh_tokens WHERE subject_id IN (:u, :a)"), {"u": user.id, "a": admin.id})
        await db.execute(text("DELETE FROM audit_log_entries WHERE actor = :actor"), {"actor": admin_email})
        await db.execute(text("DELETE FROM admin_accounts WHERE id = :id"), {"id": admin.id})
        await db.commit()


# ---------------------------------------------------------------------------
# 8. Stored SSO and integration secrets are encrypted at rest
# ---------------------------------------------------------------------------


async def test_sso_and_integration_secrets_are_encrypted_at_rest(db, workspace, monkeypatch):
    # Saving an issuer resolves its host (SSRF guard); keep the test offline.
    monkeypatch.setattr("app.hardening._default_resolve", lambda host, port: ["93.184.216.34"])
    admin_user = User(
        email=f"crypto-admin-{unique_int()}@example.com",
        role=UserRole.WORKSPACE_ADMIN,
        workspace_id=workspace.id,
    )
    db.add(admin_user)
    await db.commit()

    try:
        await upsert_sso_config(
            WorkspaceSSOConfigUpsert(
                issuer="https://idp.encrypted.example.com",
                client_id="cid-1",
                client_secret="super-secret-oidc-value",
                enabled=True,
            ),
            admin=admin_user,
            db=db,
        )
        stored_sso = (
            await db.execute(select(WorkspaceSSOConfig).where(WorkspaceSSOConfig.workspace_id == workspace.id))
        ).scalar_one()
        assert is_encrypted(stored_sso.client_secret)
        assert "super-secret-oidc-value" not in stored_sso.client_secret
        assert decrypt_secret(stored_sso.client_secret) == "super-secret-oidc-value"

        resolved = await resolve_oidc_config(db, workspace_account_login=workspace.account_login)
        assert resolved.client_secret == "super-secret-oidc-value"

        await connect_integration(
            IntegrationConnectRequest(
                provider="jira",
                config={"base_url": "https://acme.atlassian.net", "api_token": "jira-secret-token"},
            ),
            admin=admin_user,
            db=db,
        )
        stored_int = (
            await db.execute(select(Integration).where(Integration.workspace_id == workspace.id))
        ).scalar_one()
        assert stored_int.config_json["base_url"] == "https://acme.atlassian.net"
        assert is_encrypted(stored_int.config_json["api_token"])
        assert decrypt_config_secrets(stored_int.config_json)["api_token"] == "jira-secret-token"
    finally:
        await db.execute(text("DELETE FROM workspace_sso_configs WHERE workspace_id = :w"), {"w": workspace.id})
        await db.execute(text("DELETE FROM integrations WHERE workspace_id = :w"), {"w": workspace.id})
        await db.commit()


# ---------------------------------------------------------------------------
# 9. Batch ticket listing returns latest score + open flags without N+1
# ---------------------------------------------------------------------------


async def test_list_tickets_batches_latest_score_and_open_flags(db, repo):
    t1 = Ticket(repo_id=repo.id, key="ENG-1", title="First", status="done")
    t2 = Ticket(repo_id=repo.id, key="ENG-2", title="Second", status="in_progress")
    db.add_all([t1, t2])
    await db.flush()

    now = datetime.now(timezone.utc)
    db.add_all([
        ConfidenceScore(ticket_id=t1.id, score=40, rationale="old", computed_at=now.replace(year=2025)),
        ConfidenceScore(ticket_id=t1.id, score=92, rationale="latest", computed_at=now),
        ReconciliationFlag(
            ticket_id=t1.id, repo_id=repo.id, flag_type=ReconciliationFlagType.LOW_CONFIDENCE, question="open?", is_resolved=False
        ),
        ReconciliationFlag(
            ticket_id=t1.id, repo_id=repo.id, flag_type=ReconciliationFlagType.CLAIMED_NOT_SHIPPED, question="closed", is_resolved=True
        ),
    ])
    await db.commit()

    rows = await list_tickets(repo=repo, db=db)
    by_key = {r["key"]: r for r in rows}
    assert by_key["ENG-1"]["confidence"].score == 92
    assert len(by_key["ENG-1"]["flags"]) == 1
    assert by_key["ENG-1"]["flags"][0].question == "open?"
    assert by_key["ENG-2"]["confidence"] is None
    assert by_key["ENG-2"]["flags"] == []


# ---------------------------------------------------------------------------
# 10. Database-level append-only triggers protect evidence & audit logs
# ---------------------------------------------------------------------------


async def test_db_append_only_triggers_block_raw_sql_updates(db, workspace, repo):
    suffix = uuid.uuid4().hex[:8]
    actor = User(
        workspace_id=workspace.id,
        github_id=int.from_bytes(uuid.uuid4().bytes[:4], "big") & 0x7FFFFFFF,
        github_login=f"trig-admin-{suffix}",
        email=f"trig-{suffix}@example.com",
        role=UserRole.WORKSPACE_ADMIN,
    )
    commit = Commit(
        repo_id=repo.id,
        sha="d" * 40,
        author_github_login="dev",
        message="feat: append-only trigger check",
        committed_at=datetime.now(timezone.utc),
        raw_diff_object_key="diffs/trigger.diff",
        linked_ticket_key="ENG-90",
        status="analyzed",
    )
    db.add_all([actor, commit])
    await db.flush()

    item = EvidenceItem(
        commit_id=commit.id,
        ticket_key="ENG-90",
        kind=EvidenceKind.SUMMARY,
        description="Original evidence description",
        metadata_json={},
    )
    entry = AuditLogEntry(
        workspace_id=workspace.id,
        repo_id=repo.id,
        actor_user_id=actor.id,
        actor=actor.email or "admin",
        action="ticket.created",
        entity_type="ticket",
        entity_id="ENG-90",
        after_json={"status": "todo"},
    )
    db.add_all([item, entry])
    await db.flush()
    item_id, entry_id, commit_id, actor_id = item.id, entry.id, commit.id, actor.id
    await db.commit()

    try:
        # Raw SQL UPDATE against evidence_items must fail at the PostgreSQL trigger level.
        with pytest.raises(DBAPIError, match="append-only"):
            await db.execute(
                text("UPDATE evidence_items SET description = 'tampered' WHERE id = :id"),
                {"id": item_id},
            )
        await db.rollback()

        # Raw SQL UPDATE against audit_log_entries content must fail at the PostgreSQL trigger level.
        with pytest.raises(DBAPIError, match="append-only"):
            await db.execute(
                text("UPDATE audit_log_entries SET action = 'tampered' WHERE id = :id"),
                {"id": entry_id},
            )
        await db.rollback()

        # Setting FK references to NULL (used by workspace erasure) must still be permitted.
        await db.execute(
            text("UPDATE audit_log_entries SET repo_id = NULL, actor_user_id = NULL WHERE id = :id"),
            {"id": entry_id},
        )
        await db.commit()
    finally:
        await db.rollback()
        await db.execute(text("DELETE FROM evidence_items WHERE id = :id"), {"id": item_id})
        await db.execute(text("DELETE FROM commits WHERE id = :id"), {"id": commit_id})
        await db.execute(text("DELETE FROM audit_log_entries WHERE id = :id"), {"id": entry_id})
        await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": actor_id})
        await db.commit()
