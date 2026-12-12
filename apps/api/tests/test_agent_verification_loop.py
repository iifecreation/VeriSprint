"""Tests for Phase 5 Agent-Facing Verification Loop (MCP tools, agent check endpoint, CLI)."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.auth.security import hash_api_token
from app.cli_verify import main as cli_main
from app.cli_verify import verify_diff_locally
from app.db.models import AssuranceFinding, Commit, EvidenceItem, EvidenceKind
from app.mcp_server import get_verification, list_gaps, submit_claim
from app.routers.assurance import agent_assurance_check
from app.schemas import AgentCheckRequest


async def test_mcp_submit_claim_get_verification_and_list_gaps(db, workspace, other_workspace, repo):
    token = f"mcp-test-{uuid4().hex}"
    other_token = f"mcp-other-{uuid4().hex}"
    workspace.mcp_token_hash = hash_api_token(token)
    other_workspace.mcp_token_hash = hash_api_token(other_token)

    now = datetime.now(UTC)
    commit = Commit(
        repo_id=repo.id,
        sha="b" * 40,
        author_github_login="agent-bot",
        message="Implement Stripe checkout webhook persistence and unit tests",
        committed_at=now - timedelta(hours=1),
        raw_diff_object_key="k_mcp",
        touched_file_paths=["app/routers/billing.py", "tests/test_billing.py"],
    )
    db.add(commit)
    await db.flush()
    db.add_all(
        [
            EvidenceItem(
                commit_id=commit.id,
                kind=EvidenceKind.SUMMARY,
                description="Implemented Stripe checkout webhook persistence in billing router.",
                file_path="app/routers/billing.py",
            ),
            EvidenceItem(
                commit_id=commit.id,
                kind=EvidenceKind.TEST_ADDED,
                description="Added automated tests for Stripe checkout webhook persistence.",
                file_path="tests/test_billing.py",
            ),
        ]
    )
    await db.commit()

    # 1. Verified high-risk billing claim -> verified, but human approval still required for billing
    verified = await submit_claim(
        workspace_token=token,
        repo_full_name=repo.full_name,
        claim_title="Stripe checkout webhook persistence",
        claim_description="Persist Stripe checkout webhook status updates with automated tests",
        category="billing",
    )
    assert verified["status"] == "verified"
    assert verified["score"] >= 75
    assert verified["requires_human_approval"] is True
    assert "app/routers/billing.py" in verified["matched_files"]

    # 2. Missing false claim -> returns structured gaps
    missing = await submit_claim(
        workspace_token=token,
        repo_full_name=repo.full_name,
        claim_title="SAML SCIM automated deprovisioning",
        claim_description="Deprovision workspace users on SCIM DELETE calls",
        category="auth",
    )
    assert missing["status"] == "missing"
    assert missing["score"] == 0
    assert len(missing["gaps"]) >= 1
    assert missing["requires_human_approval"] is True

    # 3. get_verification on single requirement & on project
    req_ver = await get_verification(
        workspace_token=token,
        repo_full_name=repo.full_name,
        requirement_id=missing["requirement_id"],
    )
    assert req_ver["status"] == "missing"
    assert req_ver["key"] == missing["key"]

    proj_ver = await get_verification(
        workspace_token=token,
        repo_full_name=repo.full_name,
        project_id=verified["project_id"],
    )
    assert proj_ver["requirements_count"] == 2

    # Seed a critical static finding on the project to verify list_gaps aggregates both
    from uuid import UUID

    db.add(
        AssuranceFinding(
            project_id=UUID(verified["project_id"]),
            repo_id=repo.id,
            severity="critical",
            category="security_secret",
            title="Live Stripe secret key committed in source",
            description="Matched sk_live_ pattern",
            file_path="app/routers/billing.py",
            evidence_ref="bbbbbbb",
            method="static_scan",
            recommendation="Rotate the key immediately.",
        )
    )
    await db.commit()

    gaps = await list_gaps(
        workspace_token=token,
        repo_full_name=repo.full_name,
        project_id=verified["project_id"],
    )
    assert gaps["total_gaps"] >= 2
    assert gaps["requires_human_approval"] is True
    types = {g["type"] for g in gaps["gaps"]}
    assert types == {"requirement_gap", "audit_finding"}

    # 4. Cross-workspace token cannot read this repo
    with pytest.raises(ValueError, match="No repo named"):
        await get_verification(
            workspace_token=other_token,
            repo_full_name=repo.full_name,
            project_id=verified["project_id"],
        )


async def test_agent_assurance_check_endpoint_validates_token_claims_and_diff(db, workspace, repo):
    token = f"agent-tok-{uuid4().hex}"
    workspace.mcp_token_hash = hash_api_token(token)
    await db.commit()

    with pytest.raises(HTTPException) as missing_tok:
        await agent_assurance_check(
            payload=AgentCheckRequest(repo_full_name=repo.full_name, claims=["Stripe refunds"]),
            x_verisprint_token=None,
            db=db,
        )
    assert missing_tok.value.status_code == 401

    bad_diff = """diff --git a/app/pay.py b/app/pay.py
--- a/app/pay.py
+++ b/app/pay.py
@@ -1,1 +1,3 @@
+SECRET = "sk_live_1234567890abcdef123456"
+def charge():
+    raise NotImplementedError
"""
    blocked = await agent_assurance_check(
        payload=AgentCheckRequest(
            repo_full_name=repo.full_name,
            claims=["Automated Stripe refunds"],
            diff_text=bad_diff,
            commit_sha="1234567",
        ),
        x_verisprint_token=token,
        db=db,
    )
    assert blocked.passed is False
    assert blocked.requires_human_approval is True
    assert len(blocked.diff_findings) == 2
    # No indexed history: absence can't be established (ADR-0002), so not "missing".
    assert blocked.claim_results[0].status == "inconclusive"

    clean = await agent_assurance_check(
        payload=AgentCheckRequest(
            repo_full_name=repo.full_name,
            claims=[],
            diff_text="diff --git a/app/ok.py b/app/ok.py\n+++ b/app/ok.py\n+def add(a, b):\n+    return a + b\n",
        ),
        x_verisprint_token=token,
        db=db,
    )
    assert clean.passed is True
    assert clean.diff_findings == []


def test_cli_verify_exits_nonzero_on_secrets_and_zero_on_clean_diff(tmp_path):
    bad_file = tmp_path / "bad.diff"
    bad_file.write_text(
        "diff --git a/src/app.py b/src/app.py\n+++ b/src/app.py\n+def stub():\n+    raise NotImplementedError\n",
        encoding="utf-8",
    )
    assert cli_main(["--diff-file", str(bad_file), "--json"]) == 1

    clean_file = tmp_path / "clean.diff"
    clean_file.write_text(
        "diff --git a/src/app.py b/src/app.py\n+++ b/src/app.py\n+def ok() -> int:\n+    return 200\n",
        encoding="utf-8",
    )
    assert cli_main(["--diff-file", str(clean_file)]) == 0
    assert verify_diff_locally(clean_file.read_text(encoding="utf-8"))["passed"] is True
