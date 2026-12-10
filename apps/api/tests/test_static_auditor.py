"""Tests for Phase 3a Static Application Auditor."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.db.models import Commit, EvidenceItem, EvidenceKind, PullRequest, User, UserRole
from app.integrations.object_storage import delete_raw_diff, put_raw_diff
from app.routers.assurance import audit_assurance_project, create_assurance_project
from app.schemas import AssuranceProjectCreate
from app.static_auditor import compute_readiness_status, scan_unified_diff


def test_scan_unified_diff_detects_secrets_and_stubs_only_in_production_files():
    diff_text = """diff --git a/app/payments.py b/app/payments.py
--- a/app/payments.py
+++ b/app/payments.py
@@ -1,2 +1,5 @@
+STRIPE_KEY = "sk_live_1234567890abcdef123456"
+def refund_charge(charge_id: str) -> None:
+    raise NotImplementedError
diff --git a/tests/test_payments.py b/tests/test_payments.py
--- a/tests/test_payments.py
+++ b/tests/test_payments.py
@@ -1,1 +1,3 @@
+FAKE_KEY = "sk_live_1234567890abcdef123456"
+def test_stub():
+    raise NotImplementedError
"""

    findings = scan_unified_diff(diff_text, "abcdef1234567890")
    assert len(findings) == 2

    by_category = {f.category: f for f in findings}
    assert "security_secret" in by_category
    assert by_category["security_secret"].severity == "critical"
    assert by_category["security_secret"].file_path == "app/payments.py"
    assert by_category["security_secret"].method == "static_scan"

    assert "placeholder_mock" in by_category
    assert by_category["placeholder_mock"].severity == "high"
    assert by_category["placeholder_mock"].file_path == "app/payments.py"

    assert compute_readiness_status(findings, has_been_audited=True) == "not_ready"
    assert compute_readiness_status([], has_been_audited=True) == "ready_static_only"
    assert compute_readiness_status([], has_been_audited=False) == "not_audited"


async def test_audit_assurance_project_persists_findings_and_enforces_isolation(
    db, workspace, other_workspace, repo
):
    now = datetime.now(UTC)
    owner = User(workspace_id=workspace.id, email="audit-owner@example.com", role=UserRole.WORKSPACE_ADMIN)
    outsider = User(workspace_id=other_workspace.id, email="audit-outsider@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add_all([owner, outsider])
    await db.flush()

    diff_key = f"test_static_audit/{uuid4().hex}.diff"
    diff_content = """diff --git a/src/billing.py b/src/billing.py
--- a/src/billing.py
+++ b/src/billing.py
@@ -1,1 +1,4 @@
+KEY = "sk_live_99998888777766665555"
+def sync_invoices():
+    raise NotImplementedError
"""
    put_raw_diff(diff_key, diff_content)

    try:
        commit = Commit(
            repo_id=repo.id,
            sha="a" * 40,
            author_github_login="dev-ai",
            message="Add billing integration",
            committed_at=now - timedelta(hours=1),
            raw_diff_object_key=diff_key,
            touched_file_paths=["src/billing.py"],
        )
        pr = PullRequest(
            repo_id=repo.id,
            number=42,
            title="AI billing PR",
            author_github_login="dev-ai",
            state="merged",
            opened_at=now - timedelta(hours=3),
            merged_at=now - timedelta(hours=1),
        )
        db.add_all([commit, pr])
        await db.flush()

        db.add_all(
            [
                EvidenceItem(
                    commit_id=commit.id,
                    kind=EvidenceKind.TODO_FOUND,
                    description="TODO: handle webhook retries",
                    file_path="src/billing.py",
                ),
                EvidenceItem(
                    commit_id=commit.id,
                    kind=EvidenceKind.TEST_MISSING,
                    description="No automated tests added for src/billing.py",
                    file_path="src/billing.py",
                ),
            ]
        )
        await db.commit()

        created = await create_assurance_project(
            payload=AssuranceProjectCreate(
                repo_id=repo.id,
                name="Billing Static Audit",
                spec_markdown="- Stripe invoice sync",
            ),
            user=owner,
            db=db,
        )
        assert created.readiness_status == "not_audited"
        assert created.last_audited_at is None

        audited = await audit_assurance_project(project_id=created.id, user=owner, db=db)
        assert audited.last_audited_at is not None
        assert audited.readiness_status == "not_ready"
        assert audited.finding_counts.critical >= 1
        assert audited.finding_counts.high >= 1
        assert audited.finding_counts.medium >= 2

        categories = {f.category for f in audited.findings}
        assert {
            "security_secret",
            "placeholder_mock",
            "dead_code_todo",
            "missing_tests",
            "unreviewed_pr",
        }.issubset(categories)
        assert all(f.method == "static_scan" for f in audited.findings)

        with pytest.raises(HTTPException) as exc:
            await audit_assurance_project(project_id=created.id, user=outsider, db=db)
        assert exc.value.status_code == 403
    finally:
        delete_raw_diff(diff_key)
