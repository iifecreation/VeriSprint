"""
Shared, tenant-safe SQLAlchemy helpers for querying `EvidenceItem`.

Evidence items may originate either from a push-ingested `Commit` or from a
`PullRequestSnapshot`. Every repo-scoped or ticket-scoped query must join both
parent tables and restrict by `repo_id` so neither source is dropped and two
workspaces sharing the same ticket key (e.g. "ENG-123") can never leak across
tenants.
"""
from uuid import UUID

from sqlalchemy import Select, func, or_, select

from app.db.models import Commit, EvidenceItem, PullRequestSnapshot


def join_evidence_parents(stmt: Select) -> Select:
    return stmt.outerjoin(Commit, Commit.id == EvidenceItem.commit_id).outerjoin(
        PullRequestSnapshot, PullRequestSnapshot.id == EvidenceItem.pull_request_snapshot_id
    )


def evidence_repo_filter(repo_id: UUID):
    return or_(Commit.repo_id == repo_id, PullRequestSnapshot.repo_id == repo_id)


def select_evidence_for_repo(repo_id: UUID) -> Select:
    return join_evidence_parents(select(EvidenceItem)).where(evidence_repo_filter(repo_id))


def select_evidence_for_ticket(repo_id: UUID, ticket_key: str) -> Select:
    return select_evidence_for_repo(repo_id).where(EvidenceItem.ticket_key == ticket_key)


def count_evidence_for_ticket(repo_id: UUID, ticket_key: str) -> Select:
    return join_evidence_parents(select(func.count()).select_from(EvidenceItem)).where(
        evidence_repo_filter(repo_id),
        EvidenceItem.ticket_key == ticket_key,
    )
