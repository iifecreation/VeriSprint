"""
Reports engine (Sections 4 Phase 2/3, 5.2, 5.3, 5.8): sprint rollups, investor
updates, onboarding docs, and Client Proof-of-Work Portal reports. Every
generation is queued (LLM drafting can take a few seconds) — the row is
created with status="generating" immediately, and a worker fills it in.
"""
import json
import re
import secrets
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit_for_user
from app.auth import rbac_matrix
from app.auth.dependencies import (
    ensure_workspace_access, get_internal_user, get_repo_for_user, require_feature_flag, require_role,
)
from app.db.models import ClientPortalLink, Repo, ReportDocument, ReportType, Sprint, User
from app.db.session import get_db
from app.assurance_report import export_document, render_csv, render_markdown
from app.queue.client import enqueue
from app.report_pdf import render_pdf
from app.report_shares import create_share, report_meta
from app.schemas import (
    ReportShareIn,
    ReportShareOut,
    GenerateCustomReportRequest,
    GenerateReportRequest,
    ReportDocumentOut,
    ReportSectionOption,
    ReportTemplateOption,
)
from app.workers.reports import REPORT_TEMPLATES
from app.billing_access import require_active_access

# Report *generation* is a read/derivation open to every internal role
# (rbac_matrix "reports_dashboards" — MANAGER's documented job is reports).
# The client-portal variant is the one exception: it mints a public share
# link, a security-relevant configuration action ("client_portal"), so
# it's admin-only like the rest of the structure column.
_admin = require_role(*rbac_matrix.write_roles("client_portal"))

_share_roles = require_role(*rbac_matrix.write_roles("milestone_decisions"))

router = APIRouter(prefix="/reports", tags=["reports"], dependencies=[Depends(require_active_access)])

# Report Builder's real, deterministically-computed sections (see
# app/workers/reports.py's `generate_custom_report`) — each one pulls from
# an existing, already-shipped feature's own data, never a new metric
# invented just for this list.
CUSTOM_REPORT_SECTIONS: list[ReportSectionOption] = [
    ReportSectionOption(
        key="shipped_activity", label="Shipped Activity",
        description="Real commits and their evidence-backed summaries in the selected period.",
    ),
    ReportSectionOption(
        key="cost_capitalization", label="Cost Capitalization",
        description="Capitalizable new development vs. non-capitalizable maintenance split, same as the Cost Capitalization report.",
    ),
    ReportSectionOption(
        key="ai_contribution", label="AI Contribution",
        description="Self-disclosed AI-assisted commit percentage, same signal as the AI Contribution Tracker.",
    ),
    ReportSectionOption(
        key="ai_tool_cost", label="AI Tool Spend",
        description="Current active AI coding tool subscriptions and their normalized monthly cost.",
    ),
    ReportSectionOption(
        key="engineering_health", label="Engineering Health",
        description="Git Efficiency Metrics (cycle time, PR size, rework rate, CFR, MTTR) with benchmark bands, same as the /insights panel.",
    ),
    ReportSectionOption(
        key="investment_profile", label="Investment Profile",
        description="New Value / Feature Enhancements / Developer Experience / Keeping the Lights On split, same as the /insights panel.",
    ),
    ReportSectionOption(
        key="delivery_risk", label="Delivery Predictability",
        description="Planning & Capacity Accuracy and the delivery-risk quadrant for sprints overlapping this period.",
    ),
    ReportSectionOption(
        key="goals_progress", label="Goals Progress",
        description="Active Team Goals (org-level and cascading) with real progress and off-track flags.",
    ),
]
_VALID_SECTION_KEYS = {s.key for s in CUSTOM_REPORT_SECTIONS}


async def _repo_for_payload(payload: GenerateReportRequest, user: User, db: AsyncSession) -> Repo:
    repo = await db.get(Repo, payload.repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repo not found")
    ensure_workspace_access(user, repo.workspace_id)
    return repo


@router.get("", response_model=list[ReportDocumentOut])
async def list_reports(
    report_type: str | None = None, repo: Repo = Depends(get_repo_for_user), db: AsyncSession = Depends(get_db)
) -> list[ReportDocument]:
    stmt = select(ReportDocument).where(ReportDocument.repo_id == repo.id).order_by(ReportDocument.created_at.desc())
    if report_type is not None:
        stmt = stmt.where(ReportDocument.report_type == report_type)
    result = await db.execute(stmt.limit(200))
    return list(result.scalars().all())


@router.get("/{report_id}", response_model=ReportDocumentOut)
async def get_report(
    report_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> ReportDocument:
    report = await db.get(ReportDocument, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    await _report_for_user(db, report_id, user)
    return report


@router.get("/custom/sections", response_model=list[ReportSectionOption], dependencies=[Depends(require_feature_flag("legacy_reports"))])
async def list_custom_report_sections(user: User = Depends(get_internal_user)) -> list[ReportSectionOption]:
    return CUSTOM_REPORT_SECTIONS


@router.get("/custom/templates", response_model=list[ReportTemplateOption], dependencies=[Depends(require_feature_flag("legacy_reports"))])
async def list_report_templates(user: User = Depends(get_internal_user)) -> list[ReportTemplateOption]:
    """Stakeholder-specific presets (Phase 6) — pure convenience over the
    same Report Builder mechanism above: picking one just pre-fills which
    sections POST /reports/custom gets, same generation path either way."""
    return [ReportTemplateOption(key=key, **template) for key, template in REPORT_TEMPLATES.items()]


@router.post("/custom", response_model=ReportDocumentOut, dependencies=[Depends(require_feature_flag("legacy_reports"))])
async def generate_custom_report(
    payload: GenerateCustomReportRequest, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> ReportDocument:
    repo = await db.get(Repo, payload.repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repo not found")
    ensure_workspace_access(user, repo.workspace_id)

    unknown = [s for s in payload.sections if s not in _VALID_SECTION_KEYS]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown section(s): {', '.join(unknown)}")
    if payload.period_end < payload.period_start:
        raise HTTPException(status_code=400, detail="period_end can't be before period_start")

    report = ReportDocument(
        repo_id=payload.repo_id,
        report_type=ReportType.CUSTOM,
        period_start=payload.period_start,
        period_end=payload.period_end,
        title=payload.title or f"Custom Report: {payload.period_start.date()} to {payload.period_end.date()}",
        status="generating",
        custom_sections=payload.sections,
    )
    db.add(report)
    await db.flush()  # populate report.id (client-side uuid4 default) for the audit entry
    await record_audit_for_user(
        db, user=user, action="report.generated", entity_type="report_document", entity_id=str(report.id),
        repo_id=payload.repo_id, after={"report_type": report.report_type.value, "sections": payload.sections},
    )
    await db.commit()
    await db.refresh(report)
    await enqueue("generate_custom_report", str(payload.repo_id), str(report.id))
    return report


@router.post("/sprint-rollup", response_model=ReportDocumentOut, dependencies=[Depends(require_feature_flag("legacy_reports"))])
async def generate_sprint_rollup(
    payload: GenerateReportRequest, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> ReportDocument:
    await _repo_for_payload(payload, user, db)
    if payload.sprint_id is None:
        raise HTTPException(status_code=400, detail="sprint_id is required for a sprint rollup")
    sprint = await db.get(Sprint, payload.sprint_id)
    if sprint is None:
        raise HTTPException(status_code=404, detail="Sprint not found")

    report = ReportDocument(
        repo_id=payload.repo_id,
        report_type=ReportType.SPRINT_ROLLUP,
        period_start=sprint.start_date,
        period_end=sprint.end_date,
        title=payload.title or f"Sprint Rollup: {sprint.name}",
        status="generating",
    )
    db.add(report)
    await db.flush()  # populate report.id (client-side uuid4 default) for the audit entry
    await record_audit_for_user(
        db, user=user, action="report.generated", entity_type="report_document", entity_id=str(report.id),
        repo_id=payload.repo_id, after={"report_type": report.report_type.value, "sprint_id": str(sprint.id)},
    )
    await db.commit()
    await db.refresh(report)
    await enqueue("generate_sprint_rollup", str(payload.repo_id), str(sprint.id), str(report.id))
    return report


@router.post("/investor-update", response_model=ReportDocumentOut, dependencies=[Depends(require_feature_flag("legacy_reports"))])
async def generate_investor_update(
    payload: GenerateReportRequest, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> ReportDocument:
    await _repo_for_payload(payload, user, db)
    if payload.period_start is None or payload.period_end is None:
        raise HTTPException(status_code=400, detail="period_start and period_end are required")

    report = ReportDocument(
        repo_id=payload.repo_id,
        report_type=ReportType.INVESTOR_UPDATE,
        period_start=payload.period_start,
        period_end=payload.period_end,
        title=payload.title or f"Investor Update: {payload.period_start.date()} to {payload.period_end.date()}",
        status="generating",
    )
    db.add(report)
    await db.flush()  # populate report.id (client-side uuid4 default) for the audit entry
    await record_audit_for_user(
        db, user=user, action="report.generated", entity_type="report_document", entity_id=str(report.id),
        repo_id=payload.repo_id, after={"report_type": report.report_type.value},
    )
    await db.commit()
    await db.refresh(report)
    await enqueue("generate_investor_update", str(payload.repo_id), str(report.id))
    return report


@router.post("/client-portal", response_model=ReportDocumentOut, dependencies=[Depends(require_feature_flag("legacy_reports"))])
async def generate_client_portal_report(
    payload: GenerateReportRequest, user: User = Depends(_admin), db: AsyncSession = Depends(get_db)
) -> ReportDocument:
    repo = await _repo_for_payload(payload, user, db)
    if payload.period_start is None or payload.period_end is None:
        raise HTTPException(status_code=400, detail="period_start and period_end are required")

    # Mint the link token now, not on successful generation — the client link
    # must stay stable even if this generation attempt fails (the portal page
    # then just shows "generating"/"failed" at the same URL, not a dead link).
    # `share_token` on the report itself still carries the same value for the
    # frontend's existing /portal/{token} link — ClientPortalLink is the real
    # lookup now (revocable/expirable independent of the report).
    token = secrets.token_urlsafe(24)
    report = ReportDocument(
        repo_id=payload.repo_id,
        report_type=ReportType.CLIENT_PORTAL,
        period_start=payload.period_start,
        period_end=payload.period_end,
        title=payload.title or f"Delivery Summary: {payload.period_start.date()} to {payload.period_end.date()}",
        status="generating",
        share_token=token,
    )
    db.add(report)
    await db.flush()  # populate report.id (client-side uuid4 default) for the FK + audit entry below
    db.add(ClientPortalLink(workspace_id=repo.workspace_id, report_id=report.id, token=token))
    await record_audit_for_user(
        db, user=user, action="report.generated", entity_type="report_document", entity_id=str(report.id),
        repo_id=payload.repo_id, after={"report_type": report.report_type.value},
    )
    await db.commit()
    await db.refresh(report)
    await enqueue("generate_client_portal_report", str(payload.repo_id), str(report.id))
    return report


@router.post("/onboarding-doc", response_model=ReportDocumentOut, dependencies=[Depends(require_feature_flag("legacy_reports"))])
async def generate_onboarding_doc(
    payload: GenerateReportRequest, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> ReportDocument:
    repo = await _repo_for_payload(payload, user, db)

    report = ReportDocument(
        repo_id=payload.repo_id,
        report_type=ReportType.ONBOARDING_DOC,
        title=payload.title or f"Onboarding Guide: {repo.full_name}",
        status="generating",
    )
    db.add(report)
    await db.flush()  # populate report.id (client-side uuid4 default) for the audit entry
    await record_audit_for_user(
        db, user=user, action="report.generated", entity_type="report_document", entity_id=str(report.id),
        repo_id=payload.repo_id, after={"report_type": report.report_type.value},
    )
    await db.commit()
    await db.refresh(report)
    await enqueue("generate_onboarding_doc", str(payload.repo_id), str(report.id))
    return report


# --- Versioned assurance reports (VS-08): exports and shares ---------------

EXPORT_TYPES = {
    "json": "application/json", "csv": "text/csv; charset=utf-8", "md": "text/markdown; charset=utf-8",
    "pdf": "application/pdf",
}


async def _report_for_user(db: AsyncSession, report_id: UUID, user: User) -> ReportDocument:
    report = await db.get(ReportDocument, report_id)
    repo = await db.get(Repo, report.repo_id) if report is not None else None
    if report is None or repo is None:
        raise HTTPException(status_code=404, detail="Report not found")
    ensure_workspace_access(user, repo.workspace_id)
    return report


async def _assurance_report_for_user(db: AsyncSession, report_id: UUID, user: User) -> ReportDocument:
    report = await _report_for_user(db, report_id, user)
    if report.report_type != ReportType.ASSURANCE or report.snapshot_json is None:
        raise HTTPException(status_code=409, detail="Only versioned assurance reports can be exported or shared.")
    return report


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "report"


@router.get("/{report_id}/export")
async def export_report(
    report_id: UUID, format: str = "json", user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> Response:
    """Download a report version. Every format renders the stored snapshot,
    the same one the UI shows (acceptance A21)."""
    if format not in EXPORT_TYPES:
        raise HTTPException(status_code=422, detail=f"format must be one of: {', '.join(EXPORT_TYPES)}")
    report = await _assurance_report_for_user(db, report_id, user)
    snapshot, meta = report.snapshot_json or {}, report_meta(report)
    body: str | bytes
    if format == "json":
        body = json.dumps(export_document(snapshot, meta), indent=2, sort_keys=True)
    elif format == "pdf":
        body = render_pdf(snapshot, meta)
    elif format == "csv":
        body = render_csv(snapshot)
    else:
        body = render_markdown(snapshot, meta)
    filename = f"{_slug(report.title)}-v{report.version}.{format}"
    return Response(content=body, media_type=EXPORT_TYPES[format],
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _share_out(link: ClientPortalLink) -> ReportShareOut:
    return ReportShareOut(id=link.id, scope=link.scope, portal_path=f"/portal/{link.token}", expires_at=link.expires_at,
                          revoked=link.revoked, revoked_at=link.revoked_at, created_at=link.created_at)


@router.get("/{report_id}/shares", response_model=list[ReportShareOut])
async def list_report_shares(
    report_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> list[ReportShareOut]:
    report = await _assurance_report_for_user(db, report_id, user)
    links = (await db.execute(
        select(ClientPortalLink).where(ClientPortalLink.report_id == report.id).order_by(ClientPortalLink.created_at.desc())
    )).scalars().all()
    return [_share_out(link) for link in links]


@router.post("/{report_id}/shares", response_model=ReportShareOut, status_code=201)
async def create_report_share(
    report_id: UUID, body: ReportShareIn, user: User = Depends(_share_roles), db: AsyncSession = Depends(get_db)
) -> ReportShareOut:
    """A scoped, expiring link to one report version. Reviewers and admins only."""
    report = await _assurance_report_for_user(db, report_id, user)
    link = await create_share(db, report, user, scope=body.scope, expires_in_days=body.expires_in_days)
    await db.commit()
    await db.refresh(link)
    return _share_out(link)


@router.delete("/{report_id}/shares/{share_id}", response_model=ReportShareOut)
async def revoke_report_share(
    report_id: UUID, share_id: UUID, user: User = Depends(_share_roles), db: AsyncSession = Depends(get_db)
) -> ReportShareOut:
    report = await _assurance_report_for_user(db, report_id, user)
    link = await db.get(ClientPortalLink, share_id)
    if link is None or link.report_id != report.id:
        raise HTTPException(status_code=404, detail="Share not found")
    if not link.revoked:
        link.revoked = True
        link.revoked_at = datetime.now(timezone.utc)
        await record_audit_for_user(db, user=user, action="report.share_revoked", entity_type="report_document",
                                    entity_id=str(report.id), repo_id=report.repo_id, after={"scope": link.scope})
        await db.commit()
        await db.refresh(link)
    return _share_out(link)
