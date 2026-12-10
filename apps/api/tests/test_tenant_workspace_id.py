"""Migration M3: tenant tables carry workspace_id, filled by the database from
the parent row, and a write that names a different tenant is rejected."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import update
from sqlalchemy.exc import DBAPIError

from app.db.models import Commit, EvidenceItem, EvidenceKind, Ticket, TicketStatusChange


async def test_children_inherit_their_parents_workspace(db, workspace, repo):
    ticket = Ticket(repo_id=repo.id, key="M3-1", title="t", status="todo")
    commit = Commit(
        repo_id=repo.id, sha="a" * 40, author_github_login="dev", message="m",
        committed_at=datetime.now(timezone.utc), raw_diff_object_key="k",
    )
    db.add_all([ticket, commit])
    await db.flush()
    change = TicketStatusChange(ticket_id=ticket.id, from_status="todo", to_status="done")
    evidence = EvidenceItem(commit_id=commit.id, kind=list(EvidenceKind)[0], description="d")
    db.add_all([change, evidence])
    await db.flush()
    # Read back from the database (FetchedValue), two levels deep.
    assert ticket.workspace_id == commit.workspace_id == workspace.id
    assert change.workspace_id == evidence.workspace_id == workspace.id
    await db.rollback()


async def test_rows_cannot_be_filed_under_another_tenant(db, workspace, other_workspace, repo):
    repo_id, other_id = repo.id, other_workspace.id  # rollback below expires the fixtures
    db.add(Ticket(repo_id=repo_id, key="M3-2", title="t", status="todo", workspace_id=other_id))
    with pytest.raises(DBAPIError, match="does not match its parent"):
        await db.flush()
    await db.rollback()

    ticket = Ticket(repo_id=repo_id, key="M3-3", title="t", status="todo")
    db.add(ticket)
    await db.flush()
    with pytest.raises(DBAPIError, match="does not match its parent"):
        await db.execute(update(Ticket).where(Ticket.id == ticket.id).values(workspace_id=other_id))
    await db.rollback()
