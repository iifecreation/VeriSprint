"""Phase 2: legacy modules are hidden by server-side flags, and automatic PR
approval is retired outright (findings C2, C3; 01_PRODUCT_REQUIREMENTS §2)."""
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app.auth.security import create_access_token, hash_password
from app.db.models import AdminAccount, FeatureFlag, User, UserRole
from app.db.session import AsyncSessionLocal
from app.feature_flags import RETIRED_FLAGS, is_feature_enabled
from app.main import app
from app.workers import pr_policy as pr_policy_worker

from conftest import unique_int

HIDDEN_ROUTES = {
    "standups": lambda repo: f"/standup?repo_id={repo.id}&day=2026-01-05",
    "roi_report": lambda repo: (
        f"/roi?repo_id={repo.id}&period_start=2026-01-01T00:00:00Z&period_end=2026-02-01T00:00:00Z"
    ),
    "multi_repo_view": lambda repo: f"/work-units?workspace_id={repo.workspace_id}",
}


async def _admin_user(db, workspace) -> User:
    user = User(
        github_id=unique_int(), github_login=f"hm-{unique_int()}", email=f"hm-{unique_int()}@example.com",
        role=UserRole.WORKSPACE_ADMIN, workspace_id=workspace.id,
    )
    db.add(user)
    await db.commit()
    return user


def _bearer(user: User) -> dict[str, str]:
    token = create_access_token(
        user_id=user.id, workspace_id=user.workspace_id, role=user.role.value, token_version=user.token_version,
    )
    return {"Authorization": f"Bearer {token}"}


async def test_every_hidden_module_is_seeded_off(db):
    rows = (await db.execute(select(FeatureFlag))).scalars().all()
    by_key = {f.key: f for f in rows}
    for key in [*HIDDEN_ROUTES, "pulse_surveys", "cost_capitalization", "ai_contribution_tracker"]:
        assert key in by_key, key


@pytest.mark.parametrize("key", list(HIDDEN_ROUTES))
async def test_hidden_module_is_403_until_enabled_for_the_workspace(db, workspace, repo, enable_flag, key):
    user = await _admin_user(db, workspace)
    path = HIDDEN_ROUTES[key](repo)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        off = await client.get(path, headers=_bearer(user))
        assert off.status_code == 403 and key in off.json()["detail"]
        await enable_flag(key, workspace.id)
        on = await client.get(path, headers=_bearer(user))
        assert on.status_code == 200, on.text


async def test_retired_flag_never_resolves_on_even_if_the_row_says_so(db, workspace):
    async with AsyncSessionLocal() as s:
        await s.execute(text("UPDATE feature_flags SET enabled_globally = true WHERE key = 'pr_policy_auto_approve'"))
        await s.commit()
    try:
        assert await is_feature_enabled(db, key="pr_policy_auto_approve", workspace=workspace) is False
    finally:
        async with AsyncSessionLocal() as s:
            await s.execute(text("UPDATE feature_flags SET enabled_globally = false WHERE key = 'pr_policy_auto_approve'"))
            await s.commit()


def test_pr_policy_worker_has_no_approval_path():
    # The GitHub write that approved PRs is gone, not just switched off.
    assert not hasattr(pr_policy_worker, "approve_pull_request")
    import app.integrations.github_client as gh

    assert not hasattr(gh, "approve_pull_request")


@pytest.fixture
async def operator_token():
    async with AsyncSessionLocal() as s:
        a = AdminAccount(email=f"hm-op-{unique_int()}@example.com", password_hash=hash_password("x" * 16))
        s.add(a)
        await s.commit()
        admin_id, email = a.id, a.email
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post("/admin/auth/login", json={"email": email, "password": "x" * 16})
        assert res.status_code == 200, res.text
        token = res.json()["access_token"]
    yield {"Authorization": f"Bearer {token}"}
    async with AsyncSessionLocal() as s:
        await s.execute(text("DELETE FROM refresh_tokens WHERE subject_type = 'admin' AND subject_id = :id"), {"id": admin_id})
        await s.execute(text("DELETE FROM audit_log_entries WHERE actor = :e"), {"e": email})
        await s.execute(text("DELETE FROM admin_accounts WHERE id = :id"), {"id": admin_id})
        await s.commit()


async def test_operator_cannot_turn_on_a_retired_flag(db, operator_token):
    flag = (await db.execute(select(FeatureFlag).where(FeatureFlag.key == "pr_policy_auto_approve"))).scalar_one()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for body in ({"enabled_globally": True}, {"min_plan_tier": "free"}, {"enabled_workspace_ids": ["x"]}):
            res = await client.patch(f"/admin/flags/{flag.id}", headers=operator_token, json=body)
            assert res.status_code == 409 and res.json()["detail"] == RETIRED_FLAGS["pr_policy_auto_approve"]
        # Editing the description is still allowed.
        ok = await client.patch(f"/admin/flags/{flag.id}", headers=operator_token, json={"description": flag.description})
        assert ok.status_code == 200
        # Hidden (not retired) modules can still be turned on by an operator.
        dora = (await db.execute(select(FeatureFlag).where(FeatureFlag.key == "dora_panel"))).scalar_one()
        res = await client.patch(f"/admin/flags/{dora.id}", headers=operator_token, json={"enabled_workspace_ids": []})
        assert res.status_code == 200
