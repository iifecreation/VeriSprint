"""
Client Proof-of-Work Portal (spec Section 5.2): the public, unauthenticated
endpoint a client visits via an unguessable share link — no login sharing
needed, no raw code exposed, white-labeled with the agency's own branding.

Keyed by `ClientPortalLink.token` (Phase 3 competitor-parity task #30's
migration off the bare `ReportDocument.share_token`) — a link is now
independently revocable and can expire without touching the report it
points to. `report.share_token` is still populated at generation time for
backward compatibility but is no longer read here.
"""
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assurance_report import redact, render_markdown
from app.report_pdf import render_pdf
from app.report_shares import report_meta
from app.db.models import ClientPortalLink, Repo, ReportDocument, Workspace
from app.db.session import get_db
from app.schemas import PortalBranding, PublicPortalReportOut, safe_logo_url

# No require_active_access / auth dependency here, by design — see the
# module docstring. A `require_active_access` router-level dependency was
# here previously (the same pattern teams.py/repos.py use to gate paid
# customer features), which made every request to this route require a
# customer Bearer token — defeating the entire point of an unguessable
# share link a client with no VeriSprint account at all is meant to open.
# The ClientPortalLink.token itself is the authorization check.
def _portal_text(report: ReportDocument, link: ClientPortalLink) -> str | None:
    """Assurance reports render from their stored snapshot, redacted to the
    link's scope; older narrative reports show their stored text."""
    if report.status != "ready":
        return None
    if report.snapshot_json is not None:
        return render_markdown(redact(report.snapshot_json, link.scope), report_meta(report))
    return report.summary_text


router = APIRouter(prefix="/portal", tags=["client-portal"])


async def _live_link(db: AsyncSession, token: str) -> ClientPortalLink:
    link = (await db.execute(select(ClientPortalLink).where(ClientPortalLink.token == token))).scalar_one_or_none()
    if link is None or link.revoked:
        raise HTTPException(status_code=404, detail="This portal link is invalid or has been revoked.")
    if link.expires_at is not None and link.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=404, detail="This portal link has expired.")
    return link


@router.get("/{token}/pdf")
async def get_public_portal_pdf(token: str, db: AsyncSession = Depends(get_db)) -> Response:
    """The shared report version as a PDF, redacted to the link's scope.
    Only versioned assurance reports have one."""
    link = await _live_link(db, token)
    report = await db.get(ReportDocument, link.report_id)
    if report is None or report.snapshot_json is None or report.status != "ready":
        raise HTTPException(status_code=404, detail="No PDF is available for this link.")
    body = render_pdf(redact(report.snapshot_json, link.scope), report_meta(report))
    return Response(content=body, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="report-v{report.version}.pdf"'})


@router.get("/{token}", response_model=PublicPortalReportOut)
async def get_public_portal_report(token: str, db: AsyncSession = Depends(get_db)) -> PublicPortalReportOut:
    link = await _live_link(db, token)

    report = await db.get(ReportDocument, link.report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="This portal link is invalid or has expired.")

    repo = await db.get(Repo, report.repo_id)
    workspace = await db.get(Workspace, repo.workspace_id) if repo else None
    branding = (
        _branding(workspace)
        if workspace is not None
        else PortalBranding(name="VeriSprint", logo_url=None, primary_color_hex="#111827")
    )

    return PublicPortalReportOut(
        title=report.title,
        status=report.status,
        summary_text=_portal_text(report, link),
        version=report.version,
        input_hash=report.input_hash,
        pdf_available=report.snapshot_json is not None and report.status == "ready",
        period_start=report.period_start,
        period_end=report.period_end,
        branding=branding,
    )


def _branding(workspace: Workspace) -> PortalBranding:
    """Branding for a public page. Values saved before validation existed are
    re-checked here: an unsafe logo is dropped and a malformed color replaced."""
    try:
        logo = safe_logo_url(workspace.logo_url)
    except ValueError:
        logo = None
    color = workspace.primary_color_hex if re.fullmatch(r"#[0-9a-fA-F]{6}", workspace.primary_color_hex or "") else "#111827"
    return PortalBranding(name=workspace.name, logo_url=logo, primary_color_hex=color)
