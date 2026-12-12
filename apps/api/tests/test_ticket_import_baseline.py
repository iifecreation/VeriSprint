"""Ticket import goes through a reviewed draft (A01): live requirements are
carried over untouched, their results survive confirmation, and only the new
tickets are added."""
from sqlalchemy import select

from app.db.models import ProjectRequirement, RequirementBaseline, RequirementVerification, Ticket, User, UserRole
from app.requirements_baseline import _criteria_lines
from app.routers.assurance import add_requirement, create_assurance_project, import_project_tickets
from app.schemas import AssuranceProjectCreate, ImportTicketsRequest, RequirementCreate

from conftest import confirm_draft_baseline, unique_int


def test_ticket_criteria_lines_strip_bullets_and_checkboxes():
    assert _criteria_lines("- one\n* two\n1. three\n2) four\n[x] five\n\n  [ ] six  ") == [
        "one", "two", "three", "four", "five", "six"]
    assert _criteria_lines(None) == []


async def test_import_keeps_live_requirements_and_their_results(db, workspace, repo):
    owner = User(workspace_id=workspace.id, email=f"tib-{unique_int()}@example.com", role=UserRole.OWNER)
    db.add(owner)
    await db.commit()
    project = await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="Ticket draft",
                                       spec_markdown="# Spec\n\n- Refunds call the payment provider\n"), user=owner, db=db)
    pid = project.id
    await confirm_draft_baseline(db, pid, owner)
    manual = await add_requirement(project_id=pid, payload=RequirementCreate(title="Audit log export", description="Admins export the audit log"),
                                   user=owner, db=db)
    live = (await db.execute(select(ProjectRequirement).where(ProjectRequirement.project_id == pid))).scalars().all()
    live_ids = {r.key: r.id for r in live}
    for rid in live_ids.values():
        db.add(RequirementVerification(requirement_id=rid, status="verified", confidence_band="high", score=90, rationale="earlier"))
    db.add(Ticket(repo_id=repo.id, key="PAY-7", title="Payout report", description="Finance downloads payouts",
                  acceptance_criteria="- CSV has merchant and amount\n- Totals match the ledger", status="done", source="jira"))
    await db.commit()

    res = await import_project_tickets(project_id=pid, payload=ImportTicketsRequest(), user=owner, db=db)
    assert res.imported_count == 1
    draft = await db.get(RequirementBaseline, res.baseline_id)
    by_ref = {c.get("source_ref"): c for c in draft.requirements_json}
    assert {c["key"] for c in draft.requirements_json} >= set(live_ids)  # every live requirement carried over
    new = by_ref["TICKET:PAY-7"]
    assert new["acceptance_criteria"] == ["CSV has merchant and amount", "Totals match the ledger"]
    assert new["key"] not in live_ids

    await confirm_draft_baseline(db, pid, owner)
    db.expire_all()
    rows = {r.key: r for r in (await db.execute(select(ProjectRequirement).where(ProjectRequirement.project_id == pid))).scalars()}
    assert all(rows[k].retired_at is None for k in live_ids)
    assert rows[new["key"]].source_ref == "TICKET:PAY-7"
    # Carried-over requirements were unchanged, so no "changed, recheck" result was added, manual one included.
    stale = (await db.execute(select(RequirementVerification).where(
        RequirementVerification.requirement_id.in_(list(live_ids.values())),
        RequirementVerification.status == "not_assessed"))).scalars().all()
    assert stale == [] and manual.key in live_ids
