"""
Shared, tenant-safe SQLAlchemy helpers for querying `EvidenceItem`.

Evidence items may originate either from a push-ingested `Commit` or from a
`PullRequestSnapshot`. Every repo-scoped or ticket-scoped query must join both
parent tables and restrict by `repo_id` so neither source is dropped and two
workspaces sharing the same ticket key (e.g. "ENG-123") can never leak across
tenants.
"""
import hashlib
import json
from uuid import UUID

from sqlalchemy import Select, func, or_, select

from app.db.models import Commit, EvidenceItem, EvidenceKind, PullRequestSnapshot


def compute_evidence_hash(
    *,
    commit_id: UUID | None,
    pull_request_snapshot_id: UUID | None,
    ticket_key: str | None,
    kind: EvidenceKind | str,
    description: str,
    file_path: str | None,
    line_range: str | None,
) -> str:
    """Canonical SHA-256 digest of an EvidenceItem's core fields for tamper detection."""
    kind_val = kind.value if isinstance(kind, EvidenceKind) else str(kind)
    canonical = json.dumps(
        {
            "commit_id": str(commit_id) if commit_id else None,
            "pull_request_snapshot_id": str(pull_request_snapshot_id) if pull_request_snapshot_id else None,
            "ticket_key": ticket_key,
            "kind": kind_val,
            "description": description,
            "file_path": file_path,
            "line_range": line_range,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_evidence_item_hash(item: EvidenceItem) -> bool:
    stored = (item.metadata_json or {}).get("integrity_sha256")
    if not isinstance(stored, str):
        return False
    expected = compute_evidence_hash(
        commit_id=item.commit_id,
        pull_request_snapshot_id=item.pull_request_snapshot_id,
        ticket_key=item.ticket_key,
        kind=item.kind,
        description=item.description,
        file_path=item.file_path,
        line_range=item.line_range,
    )
    return stored == expected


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
