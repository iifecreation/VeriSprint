"""Findings S2 and S3.

S2: the agent/CI check and MCP tools authenticate with the workspace token
and used to skip the trial paywall and have no rate limit.
S3: interactive API docs and the OpenAPI schema were served in production.
"""
import os
import secrets
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.auth.rate_limit import _client as rate_limit_client
from app.auth.security import hash_api_token
from app.db.models import WorkspacePlanTier
from app.mcp_server import _workspace_for_token
from app.routers import assurance as assurance_router
from app.routers.assurance import agent_assurance_check
from app.schemas import AgentCheckRequest


async def _expire_trial(db, workspace, token: str) -> None:
    workspace.mcp_token_hash = hash_api_token(token)
    workspace.plan_tier = WorkspacePlanTier.FREE
    workspace.trial_ends_at = datetime.now(UTC) - timedelta(days=1)
    await db.commit()


async def test_agent_check_rejects_expired_trial_with_402(db, workspace, repo):
    token = f"agent-{uuid4().hex}"
    await _expire_trial(db, workspace, token)

    with pytest.raises(HTTPException) as exc:
        await agent_assurance_check(
            payload=AgentCheckRequest(repo_full_name=repo.full_name, claims=["Adds login"]),
            x_verisprint_token=token,
            db=db,
        )
    assert exc.value.status_code == 402


async def test_mcp_tools_reject_expired_trial(db, workspace):
    token = f"mcp-{uuid4().hex}"
    await _expire_trial(db, workspace, token)

    with pytest.raises(ValueError, match="trial has ended"):
        await _workspace_for_token(token)


async def test_agent_check_is_rate_limited_per_workspace(db, workspace, repo, monkeypatch):
    token = f"agent-{uuid4().hex}"
    workspace.mcp_token_hash = hash_api_token(token)
    workspace.plan_tier = WorkspacePlanTier.TEAM  # paid: passes the paywall
    await db.commit()
    await rate_limit_client().delete(f"rl:agent_check:{workspace.id}")
    monkeypatch.setattr(assurance_router, "AGENT_CHECK_RATE_LIMIT", 2)

    payload = AgentCheckRequest(repo_full_name=repo.full_name, claims=[])
    for _ in range(2):
        await agent_assurance_check(payload=payload, x_verisprint_token=token, db=db)
    with pytest.raises(HTTPException) as exc:
        await agent_assurance_check(payload=payload, x_verisprint_token=token, db=db)
    assert exc.value.status_code == 429

    await rate_limit_client().delete(f"rl:agent_check:{workspace.id}")


def test_api_docs_are_not_served_in_production():
    """Starts the app in a fresh interpreter with ENV=production (settings
    are read at import time) and checks the docs routes are gone."""
    env = {
        **os.environ,
        "ENV": "production",
        "JWT_SECRET": secrets.token_urlsafe(48),
        "SESSION_SECRET": secrets.token_urlsafe(48),
        "GITHUB_WEBHOOK_SECRET": secrets.token_urlsafe(32),
        "SENTRY_DSN": "",
        # Never connected to here; just not the dev default password.
        "DATABASE_URL": "postgresql+asyncpg://app:not-the-default@localhost:55532/verisprint",
        "API_BASE_URL": "https://api.verisprint.test",
        "WEB_BASE_URL": "https://app.verisprint.test",
        "ADMIN_BASE_URL": "https://admin.verisprint.test",
        "MARKETING_BASE_URL": "https://verisprint.test",
    }
    code = (
        "from fastapi.testclient import TestClient\n"
        "from app.main import app\n"
        "c = TestClient(app)\n"
        "print(c.get('/docs').status_code, c.get('/redoc').status_code, c.get('/openapi.json').status_code)\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], env=env, cwd=Path(__file__).resolve().parents[1],
        capture_output=True, text=True, timeout=120,
    )
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.strip().splitlines()[-1] == "404 404 404"


def test_agent_check_payload_sizes_are_bounded():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        AgentCheckRequest(repo_full_name="org/repo", diff_text="+" * 2_000_001)
    with pytest.raises(ValidationError):
        AgentCheckRequest(repo_full_name="org/repo", claims=["x" * 2001])


async def test_dashboard_paywall_blocks_expired_trial_and_allows_active_or_paid(db, workspace):
    from app.billing_access import require_active_access
    from app.db.models import User, UserRole

    user = User(workspace_id=workspace.id, email=f"pw-{uuid4().hex[:8]}@example.com", role=UserRole.DEVELOPER)
    db.add(user)
    await db.commit()

    assert await require_active_access(user=user, db=db) is user  # fixture: active 30-day trial

    workspace.trial_ends_at = datetime.now(UTC) - timedelta(minutes=1)
    await db.commit()
    with pytest.raises(HTTPException) as exc:
        await require_active_access(user=user, db=db)
    assert exc.value.status_code == 402

    workspace.plan_tier = WorkspacePlanTier.TEAM  # a paid plan restores access
    await db.commit()
    assert await require_active_access(user=user, db=db) is user
