"""Requirement baselines (Phase 3, VS-02, acceptance A01): exact source kept
with its hash, candidates carry exact excerpts, acceptance criteria and
ambiguity reasons, confirmation is required (by a reviewer or admin, with an
optimistic version), and a new version invalidates only what changed."""
import hashlib

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.auth.security import create_access_token
from app.db.models import (
    AssuranceProject, AuditLogEntry, ProjectRequirement, RequirementVerification, User, UserRole,
)
from app.main import app
from app.requirements_baseline import extract_candidates

from conftest import unique_int

SPEC_V1 = """# Checkout

- Card payments: customers pay by card with Stripe
  - A successful charge creates a paid order
  - A declined card shows the decline reason
- Refunds: admins can refund an order
  Acceptance criteria:
  - Refund reverses the Stripe charge
- Checkout should be fast and user-friendly
- Receipts: email a receipt (format TBD)
"""

SPEC_V2 = """# Checkout

- Card payments: customers pay by card with Stripe
  - A successful charge creates a paid order
  - A declined card shows the decline reason
- Refunds: admins can refund part or all of an order
  Acceptance criteria:
  - Refund reverses the Stripe charge
  - Partial refunds keep the order open
- Receipts: email a PDF receipt within 5 minutes of payment
  - The receipt lists every line item
- Order export: admins download orders as CSV
  - The file has one row per order
"""


def _bearer(u: User) -> dict[str, str]:
    return {"Authorization": "Bearer " + create_access_token(
        user_id=u.id, workspace_id=u.workspace_id, role=u.role.value, token_version=u.token_version)}


def _user(ws, role) -> User:
    n = unique_int()
    return User(github_id=n, github_login=f"bl-{n}", email=f"bl-{n}@example.com", role=role, workspace_id=ws.id)


def test_extractor_keeps_exact_excerpts_criteria_and_ambiguity_reasons():
    cands = {c.title: c for c in extract_candidates(SPEC_V1)}
    assert list(cands) == ["Card payments", "Refunds", "Checkout should be fast and user-friendly", "Receipts"]
    for c in cands.values():
        assert c.source_excerpt in SPEC_V1  # verbatim from the source
    card, refunds = cands["Card payments"], cands["Refunds"]
    assert card.source_ref == "Checkout · L3-L5" and card.ambiguities == []
    assert card.acceptance_criteria == ["A successful charge creates a paid order", "A declined card shows the decline reason"]
    assert refunds.acceptance_criteria == ["Refund reverses the Stripe charge"]
    fast = cands["Checkout should be fast and user-friendly"]
    assert any("No acceptance criteria" in a for a in fast.ambiguities)
    assert any("'fast'" in a for a in fast.ambiguities)
    assert any("TBD" in a for a in cands["Receipts"].ambiguities)


@pytest.fixture
async def env(db, workspace, other_workspace, repo):
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Checkout baseline")
    db.add(project)
    users = {"dev": _user(workspace, UserRole.DEVELOPER), "reviewer": _user(workspace, UserRole.REVIEWER),
             "viewer": _user(workspace, UserRole.VIEWER), "outsider": _user(other_workspace, UserRole.WORKSPACE_ADMIN)}
    db.add_all(users.values())
    await db.commit()
    yield project, users


async def test_upload_review_and_confirm_a_baseline(db, env):
    project, u = env
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        body = {"source_text": SPEC_V1, "source_name": "prd.md"}
        assert (await c.post(f"/assurance/projects/{project.id}/baselines", json=body, headers=_bearer(u["viewer"]))).status_code == 403
        assert (await c.post(f"/assurance/projects/{project.id}/baselines", json=body, headers=_bearer(u["outsider"]))).status_code == 403

        r = await c.post(f"/assurance/projects/{project.id}/baselines", json=body, headers=_bearer(u["dev"]))
        assert r.status_code == 201
        b = r.json()
        assert (b["version"], b["status"], b["source_text"]) == (1, "draft", SPEC_V1)
        assert b["source_sha256"] == hashlib.sha256(SPEC_V1.encode()).hexdigest()
        assert [q["key"] for q in b["requirements"]] == ["REQ-1", "REQ-2", "REQ-3", "REQ-4"]
        assert b["unresolved_count"] == 2
        assert (await c.get(f"/assurance/baselines/{b['id']}", headers=_bearer(u["outsider"]))).status_code == 403

        # Nothing is live and verification is blocked until confirmation.
        detail = (await c.get(f"/assurance/projects/{project.id}", headers=_bearer(u["dev"]))).json()
        assert detail["requirements"] == [] and detail["baselines"][0]["status"] == "draft"
        blocked = await c.post(f"/assurance/projects/{project.id}/verify", headers=_bearer(u["dev"]))
        assert blocked.status_code == 409 and "version 1" in blocked.json()["detail"]

        # Editing a candidate recomputes its flags and bumps the lock version.
        edit = await c.patch(f"/assurance/baselines/{b['id']}/requirements/REQ-3", headers=_bearer(u["dev"]), json={
            "lock_version": b["lock_version"], "title": "Checkout completes quickly",
            "description": "Checkout completes within 3 seconds", "acceptance_criteria": ["p95 checkout under 3s"]})
        assert edit.status_code == 200
        b2 = edit.json()
        assert b2["lock_version"] == b["lock_version"] + 1 and b2["unresolved_count"] == 1
        stale = await c.patch(f"/assurance/baselines/{b['id']}/requirements/REQ-3", headers=_bearer(u["dev"]),
                              json={"lock_version": b["lock_version"], "title": "Other"})
        assert stale.status_code == 409

        confirm = {"lock_version": b2["lock_version"], "accept_as_written": []}
        assert (await c.post(f"/assurance/baselines/{b['id']}/confirm", json=confirm, headers=_bearer(u["dev"]))).status_code == 403
        r = await c.post(f"/assurance/baselines/{b['id']}/confirm", json=confirm, headers=_bearer(u["reviewer"]))
        assert r.status_code == 422 and r.json()["detail"]["keys"] == ["REQ-4"]

        r = await c.post(f"/assurance/baselines/{b['id']}/confirm", headers=_bearer(u["reviewer"]),
                         json={"lock_version": b2["lock_version"], "accept_as_written": ["REQ-4"]})
        assert r.status_code == 200
        out = r.json()
        assert out["added"] == ["REQ-1", "REQ-2", "REQ-3", "REQ-4"] and out["baseline"]["status"] == "confirmed"
        receipts = next(q for q in out["baseline"]["requirements"] if q["key"] == "REQ-4")
        assert receipts["accepted_ambiguity"] is True and receipts["accepted_by"] == u["reviewer"].email
        again = await c.post(f"/assurance/baselines/{b['id']}/confirm", headers=_bearer(u["reviewer"]),
                             json={"lock_version": out["baseline"]["lock_version"]})
        assert again.status_code == 409  # a confirmed version can't change

        detail = (await c.get(f"/assurance/projects/{project.id}", headers=_bearer(u["dev"]))).json()
        card = next(q for q in detail["requirements"] if q["key"] == "REQ-1")
        assert card["acceptance_criteria"] == ["A successful charge creates a paid order", "A declined card shows the decline reason"]
        assert card["source_excerpt"].startswith("- Card payments") and card["baseline_id"] == b["id"]

    actions = (await db.execute(select(AuditLogEntry.action).where(AuditLogEntry.entity_id == b["id"]))).scalars().all()
    assert sorted(actions) == ["assurance.baseline_confirmed", "assurance.baseline_created"]


async def test_new_version_invalidates_only_what_changed(db, env):
    project, u = env
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        b1 = (await c.post(f"/assurance/projects/{project.id}/baselines", json={"source_text": SPEC_V1},
                           headers=_bearer(u["dev"]))).json()
        await c.post(f"/assurance/baselines/{b1['id']}/confirm", headers=_bearer(u["reviewer"]), json={
            "lock_version": b1["lock_version"], "accept_as_written": ["REQ-3", "REQ-4"]})

        rows = {r.key: r for r in (await db.execute(
            select(ProjectRequirement).where(ProjectRequirement.project_id == project.id))).scalars()}
        for key in ("REQ-1", "REQ-2", "REQ-3"):
            db.add(RequirementVerification(requirement_id=rows[key].id, status="verified", confidence_band="high",
                                           score=90, rationale="checked"))
        await db.commit()

        b2 = (await c.post(f"/assurance/projects/{project.id}/baselines", json={"source_text": SPEC_V2},
                           headers=_bearer(u["dev"]))).json()
        assert b2["version"] == 2
        keys = {q["title"]: q["key"] for q in b2["requirements"]}
        assert keys == {"Card payments": "REQ-1", "Refunds": "REQ-2", "Receipts": "REQ-4", "Order export": "REQ-5"}

        r = await c.post(f"/assurance/baselines/{b2['id']}/confirm", headers=_bearer(u["reviewer"]),
                         json={"lock_version": b2["lock_version"]})
        assert r.status_code == 200
        out = r.json()
        assert (out["unchanged"], out["changed"], out["added"], out["retired"]) == (
            ["REQ-1"], ["REQ-2", "REQ-4"], ["REQ-5"], ["REQ-3"])

        detail = (await c.get(f"/assurance/projects/{project.id}", headers=_bearer(u["dev"]))).json()
        status = {q["key"]: (q["latest_verification"] or {}).get("status") for q in detail["requirements"]}
        assert status == {"REQ-1": "verified", "REQ-2": "not_assessed", "REQ-4": None, "REQ-5": None}
        assert [(x["version"], x["status"]) for x in detail["baselines"]] == [(2, "confirmed"), (1, "superseded")]

        old = (await c.get(f"/assurance/baselines/{b1['id']}", headers=_bearer(u["dev"]))).json()
        assert old["source_text"] == SPEC_V1 and len(old["requirements"]) == 4  # history intact

    pid = project.id
    db.expire_all()  # the API changed these rows in its own session
    retired = (await db.execute(select(ProjectRequirement).where(
        ProjectRequirement.project_id == pid, ProjectRequirement.key == "REQ-3"))).scalar_one()
    assert retired.retired_at is not None
    kept = (await db.execute(select(RequirementVerification).where(
        RequirementVerification.requirement_id == retired.id))).scalars().all()
    assert [v.status for v in kept] == ["verified"]
