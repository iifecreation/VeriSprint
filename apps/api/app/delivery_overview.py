"""
Delivery risk and verification overview (VeriSprint 2.0 §2: general
productivity dashboards consolidate into this).

Built only from verdicts the engine already stores:
- ticket claims: the latest ConfidenceScore per ticket, mapped with the same
  thresholds the requirement verifier uses (app/assurance.py: >=75 verified,
  >=35 partial, otherwise missing), and never "supported" while a drift flag
  on that ticket is open;
- requirement verdicts: the latest RequirementVerification per requirement;
- audit readiness: compute_readiness_status over each project's findings;
- open reconciliation flags and unlinked commits.

Nothing here ranks or measures people: person-level signals (activity-drop
flags, contributor counts, cycle-time bands) are deliberately left out.
Missing data stays missing (None / "not scored"), never a guessed number.
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AssuranceFinding,
    AssuranceProject,
    Commit,
    ConfidenceScore,
    ProjectRequirement,
    ReconciliationFlag,
    ReconciliationFlagType,
    RequirementVerification,
    Ticket,
)
from app.static_auditor import compute_readiness_status

SUPPORTED_MIN = 75  # same cut as app/assurance.py "verified"
PARTIAL_MIN = 35  # same cut as app/assurance.py "partial"
CLAIMED_STATUSES = ("done", "in_review")
ORPHAN_WINDOW_DAYS = 30
MAX_RISK_ITEMS = 25

# Flags that describe delivery, not people. ANOMALY_ACTIVITY_DROP compares a
# person against their own baseline and has no place on this page.
DELIVERY_FLAG_TYPES = (
    ReconciliationFlagType.CLAIMED_NOT_SHIPPED,
    ReconciliationFlagType.LOW_CONFIDENCE,
    ReconciliationFlagType.TICKET_DRIFT,
    ReconciliationFlagType.POSSIBLE_BLOCKER,
    ReconciliationFlagType.SHIPPED_NOT_CLAIMED,
)
_FLAG_SEVERITY = {
    ReconciliationFlagType.CLAIMED_NOT_SHIPPED: "high",
    ReconciliationFlagType.LOW_CONFIDENCE: "medium",
    ReconciliationFlagType.TICKET_DRIFT: "medium",
    ReconciliationFlagType.POSSIBLE_BLOCKER: "medium",
    ReconciliationFlagType.SHIPPED_NOT_CLAIMED: "low",
}
_SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def claim_verdict(score: int | None, has_open_flag: bool) -> str:
    if score is None:
        return "not_scored"
    if score >= SUPPORTED_MIN and not has_open_flag:
        return "supported"
    if score >= PARTIAL_MIN:
        return "partial"
    return "not_supported"


@dataclass
class RiskItem:
    kind: str
    severity: str
    title: str
    detail: str
    href: str


@dataclass
class Overview:
    generated_at: datetime
    claims: dict[str, int]
    requirements: dict[str, int]
    projects: list[dict]
    risks: list[RiskItem]
    risk_total: int
    orphan_commits_30d: int
    open_flags: int
    freshness: dict[str, datetime | None] = field(default_factory=dict)


async def build_overview(db: AsyncSession, repo_id: UUID) -> Overview:
    now = datetime.now(UTC)
    risks: list[RiskItem] = []

    # --- Claims: latest score per ticket ------------------------------------
    latest = (
        select(ConfidenceScore.ticket_id, func.max(ConfidenceScore.computed_at).label("at"))
        .join(Ticket, Ticket.id == ConfidenceScore.ticket_id)
        .where(Ticket.repo_id == repo_id)
        .group_by(ConfidenceScore.ticket_id)
        .subquery()
    )
    score_rows = await db.execute(
        select(ConfidenceScore.ticket_id, ConfidenceScore.score).join(
            latest, (latest.c.ticket_id == ConfidenceScore.ticket_id) & (latest.c.at == ConfidenceScore.computed_at)
        )
    )
    score_by_ticket = {tid: score for tid, score in score_rows.all()}

    flag_filter = or_(
        ReconciliationFlag.repo_id == repo_id,
        ReconciliationFlag.ticket_id.in_(select(Ticket.id).where(Ticket.repo_id == repo_id)),
    )
    open_flags = list(
        (
            await db.execute(
                select(ReconciliationFlag)
                .where(
                    flag_filter,
                    ReconciliationFlag.is_resolved.is_(False),
                    ReconciliationFlag.flag_type.in_(DELIVERY_FLAG_TYPES),
                )
                .order_by(ReconciliationFlag.created_at.desc())
            )
        ).scalars()
    )
    flagged_tickets = {f.ticket_id for f in open_flags if f.ticket_id}

    claims = {"claimed": 0, "supported": 0, "partial": 0, "not_supported": 0, "not_scored": 0}
    tickets = (await db.execute(select(Ticket).where(Ticket.repo_id == repo_id))).scalars().all()
    for t in tickets:
        if t.status not in CLAIMED_STATUSES:
            continue
        claims["claimed"] += 1
        verdict = claim_verdict(score_by_ticket.get(t.id), t.id in flagged_tickets)
        claims[verdict] += 1
        if verdict == "not_supported":
            risks.append(RiskItem("claim", "high", f"{t.key} is marked {t.status.replace('_', ' ')}",
                                  f"Evidence doesn't support the claim (score {score_by_ticket[t.id]}).",
                                  f"/dashboard?ticket={t.key}"))
        elif verdict == "not_scored":
            risks.append(RiskItem("claim", "medium", f"{t.key} is marked {t.status.replace('_', ' ')}",
                                  "No evidence check has run on this claim yet.", f"/dashboard?ticket={t.key}"))

    for f in open_flags:
        risks.append(RiskItem("flag", _FLAG_SEVERITY[f.flag_type], f.flag_type.value.replace("_", " ").capitalize(),
                              f.question, "/dashboard?filter=flagged"))

    # --- Requirements and audits ---------------------------------------------
    requirements = {"total": 0, "verified": 0, "partial": 0, "contradicted": 0, "missing": 0, "inconclusive": 0, "unverifiable": 0, "pending": 0}
    projects_out: list[dict] = []
    projects = (
        await db.execute(select(AssuranceProject).where(AssuranceProject.repo_id == repo_id).order_by(AssuranceProject.name))
    ).scalars().all()
    last_check: datetime | None = None
    for p in projects:
        req_ids = (await db.execute(select(ProjectRequirement.id).where(ProjectRequirement.project_id == p.id, ProjectRequirement.retired_at.is_(None)))).scalars().all()
        p_counts = {"total": len(req_ids), "verified": 0, "partial": 0, "contradicted": 0, "missing": 0, "inconclusive": 0, "unverifiable": 0, "pending": 0}
        if req_ids:
            latest_v = (
                select(RequirementVerification.requirement_id, func.max(RequirementVerification.verified_at).label("at"))
                .where(RequirementVerification.requirement_id.in_(req_ids))
                .group_by(RequirementVerification.requirement_id)
                .subquery()
            )
            rows = (
                await db.execute(
                    select(RequirementVerification.status, RequirementVerification.verified_at).join(
                        latest_v,
                        (latest_v.c.requirement_id == RequirementVerification.requirement_id)
                        & (latest_v.c.at == RequirementVerification.verified_at),
                    )
                )
            ).all()
            for status, at in rows:
                p_counts[status if status in p_counts else "pending"] += 1
                last_check = at if last_check is None or at > last_check else last_check
            p_counts["pending"] += len(req_ids) - len(rows)
        for k in requirements:
            requirements[k] += p_counts[k]

        findings = (await db.execute(select(AssuranceFinding).where(AssuranceFinding.project_id == p.id))).scalars().all()
        readiness = compute_readiness_status(
            findings, has_been_audited=p.last_audited_at is not None, has_runtime_audit=p.last_runtime_audited_at is not None,
        )
        critical = sum(1 for f in findings if f.severity == "critical")
        high = sum(1 for f in findings if f.severity == "high")
        coverage = round(100 * p_counts["verified"] / p_counts["total"], 1) if p_counts["total"] else None
        projects_out.append({
            "id": p.id, "name": p.name, "readiness_status": readiness, "requirements": p_counts,
            "coverage_pct": coverage, "critical_findings": critical, "high_findings": high,
            "last_audited_at": p.last_audited_at, "approval_status": p.approval_status,
        })
        href = f"/assurance?project={p.id}"
        if readiness == "not_ready":
            risks.append(RiskItem("audit", "critical" if critical else "high", f"{p.name}: not ready",
                                  f"{critical} critical and {high} high finding(s) open.", href))
        elif readiness == "needs_review":
            risks.append(RiskItem("audit", "medium", f"{p.name}: needs review", "Open findings need a person to review them.", href))
        elif readiness == "not_audited":
            risks.append(RiskItem("audit", "low", f"{p.name}: never audited", "No audit has run on this project yet.", href))
        if p_counts["contradicted"]:
            risks.append(RiskItem("requirement", "high", f"{p.name}: {p_counts['contradicted']} requirement(s) contradicted",
                                  "The only implementing code found is a stub or placeholder.", href))
        if p_counts["missing"]:
            risks.append(RiskItem("requirement", "high", f"{p.name}: {p_counts['missing']} requirement(s) missing",
                                  "No implementing evidence was found for these requirements.", href))

    # --- Unlinked work --------------------------------------------------------
    orphans = await db.scalar(
        select(func.count()).select_from(Commit).where(
            Commit.repo_id == repo_id, Commit.linked_ticket_key.is_(None),
            Commit.committed_at >= now - timedelta(days=ORPHAN_WINDOW_DAYS),
        )
    ) or 0
    if orphans:
        risks.append(RiskItem("orphan", "low", f"{orphans} commit(s) linked to no ticket",
                              f"Work in the last {ORPHAN_WINDOW_DAYS} days that no claim accounts for.", "/orphan-commits"))

    risks.sort(key=lambda r: _SEVERITY_RANK[r.severity])
    last_score = await db.scalar(
        select(func.max(ConfidenceScore.computed_at)).join(Ticket, Ticket.id == ConfidenceScore.ticket_id)
        .where(Ticket.repo_id == repo_id)
    )
    return Overview(
        generated_at=now,
        claims=claims,
        requirements=requirements,
        projects=projects_out,
        risks=risks[:MAX_RISK_ITEMS],
        risk_total=len(risks),
        orphan_commits_30d=orphans,
        open_flags=len(open_flags),
        freshness={
            "last_commit_at": await db.scalar(select(func.max(Commit.committed_at)).where(Commit.repo_id == repo_id)),
            "last_claim_check_at": last_score,
            "last_requirement_check_at": last_check,
            "last_audit_at": max((p.last_audited_at for p in projects if p.last_audited_at), default=None),
        },
    )
