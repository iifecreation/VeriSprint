"""Tests for 12-dimension Application Auditor, HTML surface probe, and Contractor Milestone Sign-Off."""
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException

from app.db.models import User, UserRole
from app.routers.assurance import (
    create_assurance_project,
    publish_assurance_client_report,
    record_milestone_decision,
)
from app.runtime_auditor import run_runtime_staging_audit
from app.schemas import AssuranceProjectCreate, AssuranceReportRequest, MilestoneDecisionRequest
from app.static_auditor import build_audit_dimensions_scorecard, scan_unified_diff


def test_extended_static_auditor_covers_ui_db_security_env_payment_and_12_dimensions():
    diff = """diff --git a/apps/web/src/Button.tsx b/apps/web/src/Button.tsx
+++ b/apps/web/src/Button.tsx
+<button onClick={() => {}}>Pay</button>
+<a href="#">Docs</a>
diff --git a/apps/api/app/store.py b/apps/api/app/store.py
+++ b/apps/api/app/store.py
+FAKE_DB = {}
+JWT_SECRET = "changeme"
+DEBUG = True
+STRIPE_TEST = "sk_test_1234567890abcdef"
+cursor.execute(f"SELECT * FROM users WHERE id = {uid}")
"""
    findings = scan_unified_diff(diff, "1234567890")
    cats = {f.category for f in findings}
    assert {
        "dead_ui_action",
        "database_persistence",
        "env_config",
        "deployment_readiness",
        "payment_integration",
        "security_vulnerability",
    }.issubset(cats)

    scorecard = build_audit_dimensions_scorecard(findings, has_static_audit=True, has_runtime_audit=False)
    assert len(scorecard) == 12
    by_key = {d.key: d for d in scorecard}
    assert by_key["database_persistence"].status == "fail"
    assert by_key["security_vulnerabilities"].status == "fail"
    assert by_key["payment_integrations"].status == "fail"
    assert by_key["buttons_forms"].status == "warning"
    assert by_key["frontend_pages"].status == "not_checked"


async def test_runtime_auditor_inspects_rendered_links_forms_and_buttons():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/":
            return httpx.Response(
                200,
                text=(
                    '<html><body>'
                    '<a href="/broken-page">Broken</a>'
                    '<a href="#">Dead Link</a>'
                    '<form action="#"><button>Submit</button></form>'
                    '</body></html>'
                ),
                headers={
                    "content-type": "text/html",
                    "x-content-type-options": "nosniff",
                    "x-frame-options": "DENY",
                    "strict-transport-security": "max-age=31536000",
                },
            )
        if request.url.path == "/broken-page":
            return httpx.Response(404, text="Not Found")
        if request.url.path == "/health":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(401, json={"detail": "Unauthorized"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        res = await run_runtime_staging_audit(
            "https://staging.example.com",
            client=client,
            resolve_host=lambda _h, _p: ["93.184.216.34"],
        )

    assert res.links_discovered == 1
    assert res.forms_discovered == 1
    assert res.buttons_discovered == 1
    cats = {f.category for f in res.findings}
    assert {"dead_ui_action", "runtime_dead_form", "runtime_broken_route"}.issubset(cats)


async def test_contractor_milestone_signoff_and_enriched_client_report(db, workspace, other_workspace, repo):
    suffix = uuid4().hex[:8]
    owner = User(workspace_id=workspace.id, email=f"ms-owner-{suffix}@example.com", role=UserRole.WORKSPACE_ADMIN)
    outsider = User(
        workspace_id=other_workspace.id, email=f"ms-outsider-{suffix}@example.com", role=UserRole.WORKSPACE_ADMIN
    )
    db.add_all([owner, outsider])
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(
            repo_id=repo.id,
            name="Checkout Milestone",
            contractor_name="Acme Agency",
            milestone_name="Milestone 2 — Billing",
            contract_value_usd=5000.0,
            milestone_amount_usd=1500.0,
            spec_markdown="- Stripe checkout\n- Automated refunds",
        ),
        user=owner,
        db=db,
    )
    assert created.approval_status == "pending_review"
    assert created.contractor_name == "Acme Agency"
    assert created.milestone_amount_usd == 1500.0
    assert len(created.audit_dimensions) == 12

    decided = await record_milestone_decision(
        project_id=created.id,
        payload=MilestoneDecisionRequest(
            decision="changes_requested",
            notes="Automated refunds still missing tests; hold $1,500 release until verified.",
        ),
        user=owner,
        db=db,
    )
    assert decided.approval_status == "changes_requested"
    assert decided.approved_by_email == owner.email
    assert decided.approved_at is not None

    report = await publish_assurance_client_report(
        project_id=created.id,
        payload=AssuranceReportRequest(expires_in_days=30),
        user=owner,
        db=db,
    )
    assert "Contractor & Milestone Delivery Sign-Off" in report.summary_markdown
    assert "Acme Agency" in report.summary_markdown
    assert "$1,500.00" in report.summary_markdown
    assert "12-Dimension Application Audit Scorecard" in report.summary_markdown

    with pytest.raises(HTTPException) as exc:
        await record_milestone_decision(
            project_id=created.id,
            payload=MilestoneDecisionRequest(decision="approved", notes="unauthorized"),
            user=outsider,
            db=db,
        )
    assert exc.value.status_code == 403
