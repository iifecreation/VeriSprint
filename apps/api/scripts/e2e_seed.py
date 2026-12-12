"""Seed and clean the data the browser E2E suite (apps/web/e2e) needs.

    python scripts/e2e_seed.py seed  <state.json>
    python scripts/e2e_seed.py clean <state.json>
    python scripts/e2e_seed.py reset-login-limits <state.json>

Creates two workspaces on the database in DATABASE_URL: A with an owner,
viewer, reviewer, developer and client, a repository with one ingested commit
and one project with one requirement; B with its own owner and project (the
other tenant); C, which the suite erases, with an owner, an admin, a project
and a history import that failed partway. Passwords are random per run and are
written only to <state.json>, which must live outside the repository. Refuses
to run unless DATABASE_URL names a database containing "test", so it can
never touch real customer data.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import secrets
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402

from app.auth.security import hash_api_token, hash_password  # noqa: E402
from app.db import models as m  # noqa: E402
from app.db.session import AsyncSessionLocal  # noqa: E402


def _guard() -> None:
    url = os.environ.get("DATABASE_URL", "")
    db_name = url.rsplit("/", 1)[-1].split("?")[0]
    if "test" not in db_name:
        sys.exit(f"Refusing to run: DATABASE_URL database {db_name!r} doesn't look like a test database.")


async def _workspace(db, label: str, now: datetime) -> tuple[m.Workspace, m.Repo]:
    tag = secrets.token_hex(4)
    ws = m.Workspace(name=f"E2E {label}", github_installation_id=700_000_000 + secrets.randbelow(10**8),
                     account_login=f"e2e-{label.lower()}-{tag}", trial_ends_at=now + timedelta(days=14))
    db.add(ws)
    await db.flush()
    repo = m.Repo(workspace_id=ws.id, github_repo_id=700_000_000 + secrets.randbelow(10**8), full_name=f"e2e/{label.lower()}-{tag}")
    db.add(repo)
    await db.flush()
    return ws, repo


def _user(ws: m.Workspace, role: m.UserRole, label: str, pw: str) -> m.User:
    return m.User(email=f"e2e-{label}-{secrets.token_hex(4)}@example.com", password_hash=hash_password(pw),
                  role=role, workspace_id=ws.id, github_login=f"e2e-{label}")


async def _reset_login_limits() -> None:
    """The suite signs in many times from localhost; clear only the local login
    limiter keys so back-to-back runs don't hit 429. Never touches other keys."""
    import redis.asyncio as aioredis

    client = aioredis.from_url(os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
    try:
        for pattern in ("ratelimit:login:ip:127.0.0.1*", "ratelimit:login:ip:::1*", "ratelimit:login:email:e2e-*"):
            async for key in client.scan_iter(match=pattern):
                await client.delete(key)
    finally:
        await client.aclose()


async def seed(state: Path) -> None:
    now = datetime.now(UTC)
    out: dict = {"users": {}}
    async with AsyncSessionLocal() as db:
        ws_a, repo_a = await _workspace(db, "Alpha", now)
        ws_b, repo_b = await _workspace(db, "Beta", now)
        ws_c, repo_c = await _workspace(db, "Gamma", now)
        repo_c.import_status, repo_c.import_error = "failed", "GitHub stopped answering"
        repo_c.import_done, repo_c.import_total = 10, 25
        for key, ws, role in (("owner", ws_a, m.UserRole.OWNER), ("viewer", ws_a, m.UserRole.VIEWER),
                              ("reviewer", ws_a, m.UserRole.REVIEWER), ("developer", ws_a, m.UserRole.DEVELOPER),
                              ("client", ws_a, m.UserRole.CLIENT), ("other_owner", ws_b, m.UserRole.OWNER),
                              ("erase_owner", ws_c, m.UserRole.OWNER), ("erase_admin", ws_c, m.UserRole.WORKSPACE_ADMIN)):
            pw = secrets.token_urlsafe(18)
            u = _user(ws, role, key.replace("_", "-"), pw)
            db.add(u)
            out["users"][key] = {"email": u.email, "password": pw}
        proj_a = m.AssuranceProject(workspace_id=ws_a.id, repo_id=repo_a.id, name="Alpha checkout",
                                    last_audited_at=now - timedelta(minutes=10))
        proj_b = m.AssuranceProject(workspace_id=ws_b.id, repo_id=repo_b.id, name="Beta private project")
        proj_c = m.AssuranceProject(workspace_id=ws_c.id, repo_id=repo_c.id, name="Gamma project")
        db.add_all([proj_a, proj_b, proj_c])
        await db.flush()
        db.add(m.ProjectRequirement(project_id=proj_a.id, key="REQ-1", title="Card payments at checkout",
                                    description="Shoppers pay by card"))
        db.add(m.ProjectRequirement(project_id=proj_b.id, key="REQ-1", title="Beta secret roadmap item",
                                    description="Only Beta may see this"))
        db.add(m.ProjectRequirement(project_id=proj_c.id, key="REQ-1", title="Gamma item", description="Erased"))
        delivery_sha = secrets.token_hex(20)
        db.add(m.Commit(repo_id=repo_a.id, sha=delivery_sha, author_github_login="e2e-developer",
                        message="Card payments at checkout", committed_at=now - timedelta(hours=1),
                        raw_diff_object_key="e2e"))
        await db.commit()
        out["delivery_sha"] = delivery_sha
        agent_token = secrets.token_urlsafe(24)
        ws_a.mcp_token_hash = hash_api_token(agent_token)
        await db.commit()
        out["agent_token"] = agent_token
        stripe_sub, stripe_cus = "sub_e2e_" + secrets.token_hex(6), "cus_e2e_" + secrets.token_hex(6)
        db.add(m.Subscription(workspace_id=ws_a.id, plan_tier=m.WorkspacePlanTier.GROWTH,
                              status=m.SubscriptionStatus.TRIALING, stripe_subscription_id=stripe_sub,
                              stripe_customer_id=stripe_cus))
        await db.commit()
        out["stripe_subscription_id"], out["stripe_customer_id"] = stripe_sub, stripe_cus
        out.update({"workspaces": [str(ws_a.id), str(ws_b.id), str(ws_c.id)], "project_a": str(proj_a.id),
                    "project_b": str(proj_b.id), "repo_a": repo_a.full_name, "repo_c": repo_c.full_name,
                    "workspace_c": str(ws_c.id)})
    await _reset_login_limits()
    state.write_text(json.dumps(out, indent=2))
    os.chmod(state, 0o600)
    print("seeded")


async def clean(state: Path) -> None:
    if not state.exists():
        print("nothing to clean")
        return
    data = json.loads(state.read_text())
    spec = importlib.util.spec_from_file_location("e2e_conftest", ROOT / "tests" / "conftest.py")
    assert spec and spec.loader
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)
    async with AsyncSessionLocal() as db:
        for ws_id in data["workspaces"]:
            w = {"w": ws_id}
            await db.execute(text("DELETE FROM requirement_baselines WHERE workspace_id = :w"), w)
            for stmt in conf._CLEANUP_JOINED_DELETES:
                await db.execute(text(stmt), w)
            for table in conf._CLEANUP_TABLES_BY_REPO:
                await db.execute(text(f"DELETE FROM {table} WHERE repo_id IN (SELECT id FROM repos WHERE workspace_id = :w)"), w)  # noqa: S608 fixed list
            await db.execute(text("UPDATE repos SET service_id = NULL WHERE workspace_id = :w"), w)
            for table in conf._CLEANUP_TABLES_BY_WORKSPACE:
                await db.execute(text(f"DELETE FROM {table} WHERE workspace_id = :w"), w)  # noqa: S608 fixed list
            await db.execute(text("DELETE FROM repos WHERE workspace_id = :w"), w)
            await db.execute(text("DELETE FROM workspaces WHERE id = :w"), w)
        # Payment webhooks the billing E2E sent (not workspace-scoped rows).
        await db.execute(text("DELETE FROM webhook_events WHERE provider = 'stripe' AND event_id LIKE 'evt_e2e_%'"))
        await db.commit()
        left = (await db.execute(text("SELECT count(*) FROM workspaces WHERE id = ANY(CAST(:ids AS uuid[]))"),
                                 {"ids": data["workspaces"]})).scalar()
    state.unlink()
    print(f"cleaned ({left} workspaces left)")


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("seed", "clean", "reset-login-limits"):
        print(__doc__)
        return 2
    _guard()
    state = Path(sys.argv[2]).resolve()
    if ROOT.parent.parent in state.parents:
        sys.exit("The state file holds passwords: put it outside the repository.")
    action = {"seed": lambda: seed(state), "clean": lambda: clean(state), "reset-login-limits": _reset_login_limits}
    asyncio.run(action[sys.argv[1]]())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
