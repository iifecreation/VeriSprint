"""Tests for Phase 2 Requirement-to-Implementation Verification (Assurance)."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.assurance import extract_requirements_from_spec
from app.db.models import Commit, EvidenceItem, EvidenceKind, Ticket, User, UserRole
from app.routers.assurance import (
    create_assurance_project,
    get_assurance_project,
    import_project_tickets,
    publish_assurance_client_report,
    verify_assurance_project,
)
from app.routers.client_portal import get_public_portal_report
from app.schemas import AssuranceProjectCreate, AssuranceReportRequest, ImportTicketsRequest

from conftest import confirm_draft_baseline


def test_extract_requirements_from_spec_parses_headings_and_checklists():
    spec = """
    # Checkout & Auth PRD
    ## Authentication
    - [ ] User registration: Allow users to register with email and password validation.
    - Role-based permissions — Enforce workspace admin vs developer RBAC checks.

    ## Billing
    1. Automated Stripe refunds: Process subscription refund webhooks and update invoices.
    """
    extracted = extract_requirements_from_spec(spec)
    assert len(extracted) == 3
    assert extracted[0].key == "REQ-1"
    assert extracted[0].title == "User registration"
    assert extracted[0].category == "auth"
    assert extracted[1].category == "auth"
    assert extracted[2].category == "billing"


async def test_assurance_project_verification_distinguishes_verified_partial_and_missing(db, workspace, repo):
    now = datetime.now(UTC)
    user = User(workspace_id=workspace.id, email="assurance@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(user)
    await db.flush()

    c_auth = Commit(
        repo_id=repo.id,
        sha="1" * 40,
        author_github_login="alice",
        message="Implement email password user registration and registration unit tests",
        committed_at=now - timedelta(hours=4),
        raw_diff_object_key="k_auth",
        touched_file_paths=["app/routers/auth.py", "tests/test_registration.py"],
    )
    c_rbac = Commit(
        repo_id=repo.id,
        sha="2" * 40,
        author_github_login="bob",
        message="Add workspace role permissions check",
        committed_at=now - timedelta(hours=2),
        raw_diff_object_key="k_rbac",
        touched_file_paths=["app/auth/permissions.py"],
    )
    db.add_all([c_auth, c_rbac])
    await db.flush()

    db.add_all([
        EvidenceItem(
            commit_id=c_auth.id,
            kind=EvidenceKind.SUMMARY,
            description="Implemented user registration endpoint with email and password validation",
            file_path="app/routers/auth.py",
        ),
        EvidenceItem(
            commit_id=c_auth.id,
            kind=EvidenceKind.TEST_ADDED,
            description="Added automated tests for user registration and password validation",
            file_path="tests/test_registration.py",
        ),
        EvidenceItem(
            commit_id=c_rbac.id,
            kind=EvidenceKind.SUMMARY,
            description="Added role-based permissions middleware for workspace endpoints",
            file_path="app/auth/permissions.py",
        ),
        EvidenceItem(
            commit_id=c_rbac.id,
            kind=EvidenceKind.TODO_FOUND,
            description="TODO: finish role-based permissions enforcement on delete routes",
            file_path="app/auth/permissions.py",
        ),
    ])
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(
            repo_id=repo.id,
            name="MVP Launch Readiness",
            spec_markdown=(
                "- User registration: Email and password validation\n"
                "- Role-based permissions: Enforce workspace permissions\n"
                "- Automated Stripe refunds: Process refund webhooks\n"
            ),
        ),
        user=user,
        db=db,
    )
    # Extraction makes a draft baseline; nothing is live until a reviewer confirms it.
    assert created.coverage.total == 0 and created.baselines[0].status == "draft"
    with pytest.raises(HTTPException) as blocked:
        await verify_assurance_project(project_id=created.id, user=user, db=db)
    assert blocked.value.status_code == 409
    await confirm_draft_baseline(db, created.id, user)
    created = await get_assurance_project(project_id=created.id, user=user, db=db)
    assert created.coverage.total == 3
    assert created.coverage.pending == 3

    verified = await verify_assurance_project(project_id=created.id, user=user, db=db)
    by_title = {r.title: r.latest_verification for r in verified.requirements}

    assert by_title["User registration"] is not None
    assert by_title["User registration"].status == "verified"
    assert by_title["User registration"].score >= 75
    assert by_title["User registration"].method == "static_evidence"

    assert by_title["Role-based permissions"] is not None
    assert by_title["Role-based permissions"].status == "partial"
    assert any("TODO" in g for g in by_title["Role-based permissions"].gaps)

    assert by_title["Automated Stripe refunds"] is not None
    assert by_title["Automated Stripe refunds"].status == "missing"
    assert by_title["Automated Stripe refunds"].score == 0


async def test_assurance_project_enforces_workspace_isolation(db, workspace, other_workspace, repo):
    owner = User(workspace_id=workspace.id, email="owner-a@example.com", role=UserRole.WORKSPACE_ADMIN)
    outsider = User(workspace_id=other_workspace.id, email="outsider-b@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add_all([owner, outsider])
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="Private Audit", spec_markdown="- Auth login"),
        user=owner,
        db=db,
    )

    with pytest.raises(HTTPException) as exc:
        await get_assurance_project(project_id=created.id, user=outsider, db=db)
    assert exc.value.status_code == 403


async def test_publish_assurance_client_report_serves_public_portal_and_isolates_tenants(
    db, workspace, other_workspace, repo
):
    suffix = uuid4().hex[:8]
    owner = User(workspace_id=workspace.id, email=f"rep-owner-{suffix}@example.com", role=UserRole.WORKSPACE_ADMIN)
    outsider = User(
        workspace_id=other_workspace.id, email=f"rep-outsider-{suffix}@example.com", role=UserRole.WORKSPACE_ADMIN
    )
    db.add_all([owner, outsider])
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(
            repo_id=repo.id,
            name="Client Milestone 3",
            spec_markdown="- User login\n- Stripe checkout",
        ),
        user=owner,
        db=db,
    )
    await confirm_draft_baseline(db, created.id, owner)
    await verify_assurance_project(project_id=created.id, user=owner, db=db)

    published = await publish_assurance_client_report(
        project_id=created.id,
        payload=AssuranceReportRequest(expires_in_days=14),
        user=owner,
        db=db,
    )
    assert published.portal_path == f"/portal/{published.share_token}"
    assert "## Executive summary" in published.summary_markdown
    assert "Client Milestone 3" in published.summary_markdown
    assert "No runtime check against a running build has run" in published.summary_markdown

    # Public portal serves the report with workspace branding and no login
    public = await get_public_portal_report(token=published.share_token, db=db)
    assert public.status == "ready"
    assert public.branding.name == workspace.name
    assert public.summary_text is not None
    assert "## Requirements" in public.summary_text

    # Cross-tenant outsider cannot publish a report for another workspace's project
    with pytest.raises(HTTPException) as exc:
        await publish_assurance_client_report(
            project_id=created.id,
            payload=AssuranceReportRequest(expires_in_days=14),
            user=outsider,
            db=db,
        )
    assert exc.value.status_code == 403


async def test_import_project_tickets_imports_jira_linear_dedupes_and_isolates(
    db, workspace, other_workspace, repo
):
    suffix = uuid4().hex[:8]
    owner = User(workspace_id=workspace.id, email=f"imp-owner-{suffix}@example.com", role=UserRole.WORKSPACE_ADMIN)
    outsider = User(
        workspace_id=other_workspace.id, email=f"imp-outsider-{suffix}@example.com", role=UserRole.WORKSPACE_ADMIN
    )
    db.add_all(
        [
            owner,
            outsider,
            Ticket(
                repo_id=repo.id,
                key="ENG-101",
                title="Enforce OIDC SSO login",
                description="Allow enterprise workspaces to sign in via OIDC.",
                acceptance_criteria="Isolate subject IDs by issuer URL.",
                status="in_review",
                source="jira",
            ),
            Ticket(
                repo_id=repo.id,
                key="LIN-42",
                title="Stripe invoice refund webhook",
                description="Update local invoice state when refund webhook arrives.",
                acceptance_criteria="Verify Stripe webhook signature.",
                status="done",
                source="linear",
            ),
        ]
    )
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="Sprint 12 Assurance"),
        user=owner,
        db=db,
    )

    first = await import_project_tickets(
        project_id=created.id,
        payload=ImportTicketsRequest(),
        user=owner,
        db=db,
    )
    assert first.imported_count == 2
    assert first.skipped_count == 0
    # A01: imported tickets wait in a draft; nothing is live until a reviewer confirms.
    assert first.baseline_id is not None
    assert first.project.requirements == []
    draft = next(b for b in first.project.baselines if b.id == first.baseline_id)
    assert draft.status == "draft" and draft.source_kind == "tickets"

    # Importing again while the draft is open adds nothing new.
    pending = await import_project_tickets(project_id=created.id, payload=ImportTicketsRequest(), user=owner, db=db)
    assert (pending.imported_count, pending.skipped_count, pending.baseline_id) == (0, 2, None)

    project_id = created.id
    await confirm_draft_baseline(db, project_id, owner)
    detail = await get_assurance_project(project_id=project_id, user=owner, db=db)
    refs = {r.source_ref: r for r in detail.requirements}
    assert refs["TICKET:ENG-101"].category == "auth"
    assert refs["TICKET:LIN-42"].category == "billing"
    assert refs["TICKET:LIN-42"].acceptance_criteria == ["Verify Stripe webhook signature."]

    # Re-importing skips already-imported tickets cleanly
    second = await import_project_tickets(
        project_id=project_id,
        payload=ImportTicketsRequest(),
        user=owner,
        db=db,
    )
    assert second.imported_count == 0
    assert second.skipped_count == 2

    with pytest.raises(HTTPException) as exc:
        await import_project_tickets(
            project_id=created.id,
            payload=ImportTicketsRequest(),
            user=outsider,
            db=db,
        )
    assert exc.value.status_code == 403
