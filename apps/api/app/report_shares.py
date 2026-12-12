"""Scoped, expiring, revocable share links for assurance reports (VS-08,
02_ENGINE_AND_ARCHITECTURE "POST /reports/:id/shares").

A share is a ClientPortalLink: an unguessable token that opens one report
version, redacted to the link's scope, until it expires or is revoked."""
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.assurance_report import SCHEMA_VERSION, SHARE_SCOPES
from app.audit import record_audit
from app.db.models import ClientPortalLink, Repo, ReportDocument, User

MAX_SHARE_DAYS = 90


def report_meta(report: ReportDocument) -> dict:
    return {
        "title": report.title, "version": report.version, "generated_at": report.period_end.isoformat() if report.period_end else None,
        "input_hash": report.input_hash or "", "schema_version": SCHEMA_VERSION,
    }


async def create_share(db: AsyncSession, report: ReportDocument, user: User, *, scope: str, expires_in_days: int) -> ClientPortalLink:
    if scope not in SHARE_SCOPES:
        raise ValueError(f"scope must be one of {SHARE_SCOPES}")
    if not 1 <= expires_in_days <= MAX_SHARE_DAYS:
        raise ValueError(f"expires_in_days must be 1 to {MAX_SHARE_DAYS}")
    repo = await db.get(Repo, report.repo_id)
    assert repo is not None
    link = ClientPortalLink(
        workspace_id=repo.workspace_id, report_id=report.id, token=secrets.token_urlsafe(24), scope=scope,
        expires_at=datetime.now(UTC) + timedelta(days=expires_in_days), revoked=False, created_by_user_id=user.id,
    )
    db.add(link)
    await db.flush()
    await record_audit(
        db, actor=user.email or user.github_login or str(user.id), action="report.share_created",
        entity_type="report_document", entity_id=str(report.id), workspace_id=repo.workspace_id, repo_id=repo.id,
        after={"version": report.version, "scope": scope, "expires_at": link.expires_at.isoformat() if link.expires_at else None},
    )
    return link
