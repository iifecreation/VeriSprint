"""Tests for Phase 2 Requirement-to-Implementation Verification (Assurance)."""
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException

from app.assurance import extract_requirements_from_spec
from app.db.models import Commit, EvidenceItem, EvidenceKind, User, UserRole
from app.routers.assurance import (
    create_assurance_project,
    get_assurance_project,
    verify_assurance_project,
)
from app.schemas import AssuranceProjectCreate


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
