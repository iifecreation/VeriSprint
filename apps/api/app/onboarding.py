"""Onboarding state (VS-01), computed from what actually exists.

Every step's status comes from stored rows (the workspace, its repos and
their imports, projects, requirements, claims, verification results), never
from a flag the UI sets. So the checklist can't claim a step it hasn't seen
happen, and it stays right when someone does the work outside onboarding.

Account creation and email verification aren't steps here: a workspace is
created by the GitHub App install (GitHub verifies who installed it), and
there is no email-first signup yet. See docs/transformation/traceability.md.
"""
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import (
    AssuranceProject,
    Commit,
    ConfidenceScore,
    ProjectRequirement,
    Repo,
    RequirementVerification,
    Ticket,
    Workspace,
    WorkspacePlanTier,
    WorkspaceStatus,
)
from app.delivery_overview import CLAIMED_STATUSES
from app.workers.ingestion import plan_allowed_repo_ids

USE_CASES: dict[str, str] = {
    "verify_claims": "Check that work marked done is really done",
    "audit_requirements": "Audit a delivery against its requirements",
    "client_assurance": "Give a client evidence for a milestone",
}


@dataclass
class Step:
    key: str
    label: str
    status: str  # done | todo | in_progress | failed | blocked
    detail: str
    href: str | None = None


@dataclass
class RepoState:
    id: UUID
    full_name: str
    selected: bool
    in_plan: bool
    import_status: str
    import_error: str | None
    import_finished_at: datetime | None
    commit_count: int
    import_done: int = 0
    import_total: int | None = None


@dataclass
class Budget:
    plan_tier: str
    max_repos: int | None  # None: every selected repo
    selected_count: int
    history_days: int
    max_commits_per_repo: int
    confirmed_at: datetime | None


@dataclass
class OnboardingState:
    use_case: str | None
    steps: list[Step]
    repos: list[RepoState]
    budget: Budget
    completed: int
    total: int
    complete: bool
    use_cases: dict[str, str] = field(default_factory=lambda: dict(USE_CASES))


def plan_repo_cap(workspace: Workspace) -> int | None:
    return get_settings().trial_max_repos if workspace.plan_tier == WorkspacePlanTier.FREE else None


async def _exists(db: AsyncSession, stmt) -> bool:
    return (await db.execute(stmt.limit(1))).first() is not None


async def build_onboarding(db: AsyncSession, workspace: Workspace) -> OnboardingState:
    settings = get_settings()
    repos = list(
        (
            await db.execute(
                select(Repo).where(Repo.workspace_id == workspace.id, Repo.is_active.is_(True)).order_by(Repo.created_at, Repo.id)
            )
        ).scalars().all()
    )
    repo_ids = [r.id for r in repos]
    counts: dict[UUID, int] = {}
    if repo_ids:
        rows = (await db.execute(select(Commit.repo_id, func.count()).where(Commit.repo_id.in_(repo_ids)).group_by(Commit.repo_id))).all()
        counts = {r[0]: r[1] for r in rows}
    allowed = await plan_allowed_repo_ids(db, workspace)
    repo_states = [
        RepoState(
            id=r.id, full_name=r.full_name, selected=r.analysis_enabled,
            in_plan=r.analysis_enabled and (allowed is None or r.id in allowed),
            import_status=r.import_status, import_error=r.import_error,
            import_finished_at=r.import_finished_at, commit_count=counts.get(r.id, 0),
            import_done=r.import_done or 0, import_total=r.import_total,
        )
        for r in repos
    ]
    selected = [r for r in repo_states if r.selected]
    cap = plan_repo_cap(workspace)
    budget = Budget(
        plan_tier=workspace.plan_tier.value, max_repos=cap, selected_count=len(selected),
        history_days=settings.backfill_days, max_commits_per_repo=settings.backfill_max_commits,
        confirmed_at=workspace.import_confirmed_at,
    )

    steps: list[Step] = []

    steps.append(Step("use_case", "Choose what you want to verify",
                      "done" if workspace.use_case else "todo",
                      USE_CASES.get(workspace.use_case or "", "Pick a starting point; you can do all three later.")))

    if workspace.status != WorkspaceStatus.ACTIVE:
        gh = Step("github", "Connect GitHub", "blocked",
                  "The GitHub App is uninstalled or suspended for this workspace. Reinstall it to continue.", "/github/install")
    elif not repos:
        gh = Step("github", "Connect GitHub", "todo",
                  "The GitHub App is installed but can't see any repositories yet. Give it access to at least one.",
                  "/github/install")
    else:
        gh = Step("github", "Connect GitHub", "done", f"Installed on {workspace.account_login}; {len(repos)} repositor"
                  f"{'y' if len(repos) == 1 else 'ies'} visible.")
    steps.append(gh)

    if not selected:
        sel = Step("repos", "Select repositories", "todo", "Choose at least one repository to analyse.")
    elif cap is not None and len(selected) > cap:
        sel = Step("repos", "Select repositories", "todo",
                   f"{len(selected)} selected, but your plan analyses {cap}. Choose which, or upgrade.")
    else:
        sel = Step("repos", "Select repositories", "done", f"{len(selected)} selected for analysis.")
    steps.append(sel)

    steps.append(Step("budget", "Confirm the import", "done" if workspace.import_confirmed_at else "todo",
                      f"Up to {settings.backfill_days} days and {settings.backfill_max_commits} commits per repository."
                      if not workspace.import_confirmed_at else "Confirmed."))

    to_import = [r for r in repo_states if r.in_plan]
    statuses = {r.import_status for r in to_import}
    if not workspace.import_confirmed_at or not to_import:
        imp = Step("import", "Import history", "blocked", "Starts once the import is confirmed.")
    elif "failed" in statuses:
        n = sum(1 for r in to_import if r.import_status == "failed")
        imp = Step("import", "Import history", "failed", f"{n} repositor{'y' if n == 1 else 'ies'} failed to import. Retry below.")
    elif statuses <= {"done"}:
        total = sum(r.commit_count for r in to_import)
        imp = Step("import", "Import history", "done", f"{total} commit{'s' if total != 1 else ''} imported.")
    else:
        done_n = sum(1 for r in to_import if r.import_status == "done")
        imp = Step("import", "Import history", "in_progress", f"{done_n} of {len(to_import)} repositories imported.")
    steps.append(imp)

    project_q = select(AssuranceProject.id).where(AssuranceProject.workspace_id == workspace.id)
    has_project = await _exists(db, project_q)
    steps.append(Step("project", "Create your first project", "done" if has_project else "todo",
                      "A project groups a delivery's requirements, audits and reports." if not has_project else "Created.",
                      "/assurance"))

    has_reqs = await _exists(db, select(ProjectRequirement.id).where(ProjectRequirement.project_id.in_(project_q), ProjectRequirement.retired_at.is_(None)))
    workspace_tickets = select(Ticket.id).join(Repo, Ticket.repo_id == Repo.id).where(Repo.workspace_id == workspace.id)
    has_claim = await _exists(db, workspace_tickets.where(Ticket.status.in_(CLAIMED_STATUSES)))
    req_href = "/assurance" if workspace.use_case in ("audit_requirements", "client_assurance") else "/dashboard"
    steps.append(Step("evidence_target", "Add requirements or choose a claim", "done" if has_reqs or has_claim else "todo",
                      ("Requirements added." if has_reqs else "A claim to check is tracked.") if has_reqs or has_claim
                      else "Upload a requirements document, or mark a ticket done or in review to check it.", req_href))

    verified = await _exists(
        db, select(RequirementVerification.id).join(ProjectRequirement, RequirementVerification.requirement_id == ProjectRequirement.id)
        .where(ProjectRequirement.project_id.in_(project_q))
    ) or await _exists(db, select(ConfidenceScore.id).where(ConfidenceScore.ticket_id.in_(workspace_tickets)))
    steps.append(Step("verify", "Run your first verification", "done" if verified else "todo",
                      "A verification result is stored." if verified else "Check the requirements or claim against the code.",
                      req_href))

    completed = sum(1 for s in steps if s.status == "done")
    return OnboardingState(
        use_case=workspace.use_case, steps=steps, repos=repo_states, budget=budget,
        completed=completed, total=len(steps), complete=completed == len(steps),
    )
