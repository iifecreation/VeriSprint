"""Isolated runtime runner API (ADR-0009).

Request, cancel and read runtime jobs, and confirm which URLs are test
environments. This router only records requests; the arq worker hands them to
the separate runner fleet. Nothing here executes customer code, and with no
runner configured every request is refused with 503. All results are advisory.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit_for_user
from app.auth import rbac_matrix
from app.auth.dependencies import ensure_workspace_access, get_internal_user, require_role
from app.billing_access import require_active_access
from app.db.models import (
    AssuranceProject,
    ProjectRequirement,
    Repo,
    RuntimeJob,
    RuntimeJobArtifact,
    RuntimeJobEvent,
    RuntimeTestTarget,
    User,
)
from app.db.session import get_db
from app.queue.outbox import flush_outbox_events, queue_job
from app.runtime_auditor import StagingUrlError, validate_staging_url
from app.runtime_runner import states as S
from app.runtime_runner.driver import driver_configured
from app.runtime_runner.egress import EgressError, egress_allowlist
from app.runtime_runner.limits import LimitError, resolve_limits

router = APIRouter(prefix="/runtime", tags=["runtime-runner"], dependencies=[Depends(require_active_access)])

_job_writer = require_role(*rbac_matrix.write_roles("runtime_jobs"))
_target_writer = require_role(*rbac_matrix.write_roles("runtime_test_targets"))

MAX_ACTIVE_JOBS_PER_WORKSPACE = 5
READ_ONLY_METHODS = ("GET", "HEAD", "OPTIONS")
# Overridable in tests; None = real DNS resolution (SSRF check on the resolved addresses).
_resolve_host: Callable[[str, int], list[str]] | None = None
_PATH = re.compile(r"^/(?!/)[^\s\x00-\x1f\x7f]{0,511}$")
_ARG = re.compile(r"^[^\x00-\x1f\x7f]{1,256}$")


# ---------------------------------------------------------------- schemas
class TargetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields (e.g. a raw target_url) are refused
    label: str = Field(min_length=1, max_length=120)
    base_url: str = Field(min_length=1, max_length=512)
    confirm_test_environment: bool = False


class TargetOut(BaseModel):
    id: UUID
    label: str
    base_url: str
    confirmed_by_user_id: UUID | None
    confirmed_at: datetime
    revoked_at: datetime | None


def _check_path(v: str) -> str:
    if not _PATH.match(v):
        raise ValueError("path must start with a single '/' and contain no whitespace or control characters")
    return v


class HttpCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields (e.g. a raw target_url) are refused
    # Which requirement (of the job's project) and which of its acceptance criteria this check is evidence for.
    # Without requirement_id the result is recorded on the job but is not evidence for any verdict.
    requirement_id: UUID | None = None
    criterion_index: int | None = Field(default=None, ge=0, le=500)
    method: Literal["GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"] = "GET"
    path: str
    expect_status: int = Field(ge=100, le=599)
    expect_body_contains: str | None = Field(default=None, max_length=500)
    json_body: dict[str, Any] | None = None

    @field_validator("path")
    @classmethod
    def _path(cls, v: str) -> str:
        return _check_path(v)


class BrowserCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields (e.g. a raw target_url) are refused
    requirement_id: UUID | None = None
    criterion_index: int | None = Field(default=None, ge=0, le=500)
    path: str
    expect_text: str | None = Field(default=None, max_length=500)

    @field_validator("path")
    @classmethod
    def _path(cls, v: str) -> str:
        return _check_path(v)


class JobIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields (e.g. a raw target_url) are refused
    repo_id: UUID
    project_id: UUID | None = None
    commit_sha: str = Field(pattern=r"^[0-9a-f]{40}([0-9a-f]{24})?$")
    target_kind: Literal["tests", "http", "browser"]
    target_id: UUID | None = None
    confirm_test_environment: bool = False
    registries: list[str] = Field(default_factory=list, max_length=9)
    services: list[Literal["postgres", "redis", "mysql"]] = Field(default_factory=list, max_length=3)
    test_command: list[str] | None = Field(default=None, min_length=1, max_length=32)
    http_checks: list[HttpCheckIn] = Field(default_factory=list, max_length=50)
    browser_checks: list[BrowserCheckIn] = Field(default_factory=list, max_length=20)
    limits: dict[str, int] | None = None

    @field_validator("test_command")
    @classmethod
    def _cmd(cls, v: list[str] | None) -> list[str] | None:
        if v is not None and not all(_ARG.match(a) for a in v):
            raise ValueError("test_command arguments must be 1-256 printable characters")
        return v


async def _validate_check_links(db: AsyncSession, payload: JobIn) -> None:
    """A check linked to a requirement must name one of the job's project, and a criterion it really has.

    Criterion numbers are only stable for requirements with written acceptance criteria; for the others the
    engine derives criteria itself, so a check may only be evidence for the requirement as a whole."""
    checks: list[HttpCheckIn | BrowserCheckIn] = [*payload.http_checks, *payload.browser_checks]
    linked = [c for c in checks if c.requirement_id is not None]
    if not linked:
        return
    if payload.project_id is None:
        raise HTTPException(status_code=422, detail="Checks linked to a requirement need the job's project_id.")
    for c in linked:
        req = await db.get(ProjectRequirement, c.requirement_id)
        if req is None or req.project_id != payload.project_id or req.retired_at is not None:
            raise HTTPException(status_code=422, detail="A check names a requirement that is not an active "
                                                        "requirement of this project.")
        criteria = [x for x in (req.acceptance_criteria or []) if str(x).strip()]
        if c.criterion_index is not None and c.criterion_index >= len(criteria):
            raise HTTPException(status_code=422, detail=(
                f"criterion_index {c.criterion_index} is out of range: requirement {req.key} has "
                f"{len(criteria)} written acceptance criteria." + (
                    " Without written criteria, link the check to the whole requirement (criterion_index null)."
                    if not criteria else "")))


class ArtifactOut(BaseModel):
    kind: str
    name: str
    sha256: str
    size_bytes: int
    content_type: str


class EventOut(BaseModel):
    actor: str
    event: str
    from_state: str | None
    to_state: str | None
    detail: dict[str, Any]
    created_at: datetime


class JobSummary(BaseModel):
    id: UUID
    repo_id: UUID
    project_id: UUID | None
    commit_sha: str
    target_kind: str
    state: str
    cleanup_status: str
    created_at: datetime
    finished_at: datetime | None


class JobOut(JobSummary):
    workspace_id: UUID
    requested_by_user_id: UUID | None
    target_id: UUID | None
    target_url: str | None
    target_authorized: bool
    limits: dict[str, int]
    egress_allowlist: list[str]
    secret_names: list[str]
    failure_reason: str | None
    dispatched_at: datetime | None
    started_at: datetime | None
    deadline_at: datetime | None
    cleaned_up_at: datetime | None
    cancel_requested_at: datetime | None
    spec: dict[str, Any]
    artifact_hashes: list[str]
    artifacts: list[ArtifactOut] = []
    test_results: list[dict[str, Any]] = []
    observations: list[dict[str, Any]] = []
    events: list[EventOut] = []


# ---------------------------------------------------------------- helpers
def _target_out(t: RuntimeTestTarget) -> TargetOut:
    return TargetOut(id=t.id, label=t.label, base_url=t.base_url, confirmed_by_user_id=t.confirmed_by_user_id,
                     confirmed_at=t.confirmed_at, revoked_at=t.revoked_at)


def _summary(j: RuntimeJob) -> JobSummary:
    return JobSummary(id=j.id, repo_id=j.repo_id, project_id=j.project_id, commit_sha=j.commit_sha,
                      target_kind=j.target_kind, state=j.state, cleanup_status=j.cleanup_status,
                      created_at=j.created_at, finished_at=j.finished_at)


async def _job_out(db: AsyncSession, j: RuntimeJob) -> JobOut:
    arts = (await db.execute(select(RuntimeJobArtifact).where(RuntimeJobArtifact.job_id == j.id)
                             .order_by(RuntimeJobArtifact.created_at, RuntimeJobArtifact.name))).scalars().all()
    evs = (await db.execute(select(RuntimeJobEvent).where(RuntimeJobEvent.job_id == j.id)
                            .order_by(RuntimeJobEvent.created_at, RuntimeJobEvent.id))).scalars().all()
    return JobOut(
        **_summary(j).model_dump(), workspace_id=j.workspace_id, requested_by_user_id=j.requested_by_user_id,
        target_id=j.target_id, target_url=j.target_url, target_authorized=j.target_authorized,
        limits={"vcpus": j.vcpus, "memory_mb": j.memory_mb, "disk_mb": j.disk_mb,
                "wall_clock_seconds": j.wall_clock_seconds},
        egress_allowlist=list(j.egress_allowlist or []), secret_names=list(j.secret_names or []),
        failure_reason=j.failure_reason, dispatched_at=j.dispatched_at, started_at=j.started_at,
        deadline_at=j.deadline_at, cleaned_up_at=j.cleaned_up_at, cancel_requested_at=j.cancel_requested_at,
        spec=j.spec_json or {}, artifact_hashes=list(j.artifact_hashes or []),
        artifacts=[ArtifactOut(kind=a.kind, name=a.name, sha256=a.sha256, size_bytes=a.size_bytes,
                               content_type=a.content_type) for a in arts],
        test_results=list(j.test_results_json or []), observations=list(j.observations_json or []),
        events=[EventOut(actor=e.actor, event=e.event, from_state=e.from_state, to_state=e.to_state,
                         detail=e.detail_json or {}, created_at=e.created_at) for e in evs],
    )


async def _job_for_user(db: AsyncSession, job_id: UUID, user: User, *, lock: bool = False) -> RuntimeJob:
    stmt = select(RuntimeJob).where(RuntimeJob.id == job_id)
    if lock:
        stmt = stmt.with_for_update()
    job = (await db.execute(stmt)).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail="Runtime job not found")
    ensure_workspace_access(user, job.workspace_id)
    return job


# ---------------------------------------------------------------- test targets
@router.post("/targets", response_model=TargetOut, status_code=201)
async def confirm_test_target(payload: TargetIn, user: User = Depends(_target_writer),
                              db: AsyncSession = Depends(get_db)) -> TargetOut:
    if not payload.confirm_test_environment:
        raise HTTPException(status_code=422, detail="Confirm that this URL is a test environment, not production "
                                                    "(confirm_test_environment=true).")
    try:
        url = validate_staging_url(payload.base_url, resolve_host=_resolve_host)
    except StagingUrlError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    target = RuntimeTestTarget(workspace_id=user.workspace_id, label=payload.label.strip(), base_url=url,
                               confirmed_by_user_id=user.id)
    db.add(target)
    await db.flush()
    await record_audit_for_user(db, user=user, action="runtime.test_target_confirmed", entity_type="runtime_test_target",
                                entity_id=str(target.id), after={"base_url": url})
    await db.commit()
    await db.refresh(target)
    return _target_out(target)


@router.get("/targets", response_model=list[TargetOut])
async def list_test_targets(include_revoked: bool = False, user: User = Depends(get_internal_user),
                            db: AsyncSession = Depends(get_db)) -> list[TargetOut]:
    stmt = select(RuntimeTestTarget).where(RuntimeTestTarget.workspace_id == user.workspace_id)
    if not include_revoked:
        stmt = stmt.where(RuntimeTestTarget.revoked_at.is_(None))
    rows = (await db.execute(stmt.order_by(RuntimeTestTarget.confirmed_at.desc()))).scalars().all()
    return [_target_out(t) for t in rows]


@router.delete("/targets/{target_id}", response_model=TargetOut)
async def revoke_test_target(target_id: UUID, user: User = Depends(_target_writer),
                             db: AsyncSession = Depends(get_db)) -> TargetOut:
    target = await db.get(RuntimeTestTarget, target_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Test target not found")
    ensure_workspace_access(user, target.workspace_id)
    if target.revoked_at is None:
        target.revoked_at, target.revoked_by_user_id = datetime.now(UTC), user.id
        await record_audit_for_user(db, user=user, action="runtime.test_target_revoked",
                                    entity_type="runtime_test_target", entity_id=str(target.id))
        await db.commit()
        await db.refresh(target)
    return _target_out(target)


# ---------------------------------------------------------------- jobs
@router.post("/jobs", response_model=JobOut, status_code=201)
async def request_runtime_job(payload: JobIn, user: User = Depends(_job_writer),
                              db: AsyncSession = Depends(get_db)) -> JobOut:
    if not driver_configured():
        raise HTTPException(status_code=503, detail="No isolated runner is configured, so runtime jobs are blocked. "
                                                    "Customer code is never run on the API host.")
    repo = await db.get(Repo, payload.repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repo not found")
    ensure_workspace_access(user, repo.workspace_id)
    if payload.project_id is not None:
        project = await db.get(AssuranceProject, payload.project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Assurance project not found")
        ensure_workspace_access(user, project.workspace_id)
        if project.repo_id != repo.id:
            raise HTTPException(status_code=422, detail="The assurance project belongs to a different repository.")

    kind = payload.target_kind
    if kind == "tests":
        if payload.http_checks or payload.browser_checks or payload.target_id:
            raise HTTPException(status_code=422, detail="A tests job runs the repository's own suite; it takes no "
                                                        "target or HTTP/browser checks.")
    elif kind == "http" and (not payload.http_checks or payload.browser_checks):
        raise HTTPException(status_code=422, detail="An http job needs http_checks and no browser_checks.")
    elif kind == "browser" and (not payload.browser_checks or payload.http_checks):
        raise HTTPException(status_code=422, detail="A browser job needs browser_checks and no http_checks.")

    await _validate_check_links(db, payload)

    target: RuntimeTestTarget | None = None
    authorized = False
    if kind in ("http", "browser"):
        if not payload.confirm_test_environment:
            raise HTTPException(status_code=422, detail="Refused: HTTP and browser checks only run against a "
                                                        "confirmed test environment (confirm_test_environment=true).")
        if payload.target_id is not None:
            target = await db.get(RuntimeTestTarget, payload.target_id)
            if target is None:
                raise HTTPException(status_code=404, detail="Test target not found")
            ensure_workspace_access(user, target.workspace_id)
            if target.revoked_at is not None:
                raise HTTPException(status_code=422, detail="Refused: this test target was revoked.")
            unsafe = [c.method for c in payload.http_checks if c.method not in READ_ONLY_METHODS or c.json_body]
            if unsafe:
                raise HTTPException(status_code=422, detail="Refused: only GET, HEAD and OPTIONS without a body may be "
                                                            "sent to an external test environment. State-changing "
                                                            "checks run against the app started inside the sandbox.")
        authorized = True

    try:
        limits = resolve_limits(payload.limits)
        allow = egress_allowlist(payload.registries, target.base_url if target else None)
    except (LimitError, EgressError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    active = (await db.execute(select(func.count()).select_from(RuntimeJob).where(
        RuntimeJob.workspace_id == repo.workspace_id, RuntimeJob.state.in_((S.QUEUED, *S.ACTIVE))))).scalar_one()
    if active >= MAX_ACTIVE_JOBS_PER_WORKSPACE:
        raise HTTPException(status_code=429, detail=f"This workspace already has {active} runtime jobs in progress.")

    job = RuntimeJob(
        workspace_id=repo.workspace_id, repo_id=repo.id, project_id=payload.project_id, requested_by_user_id=user.id,
        commit_sha=payload.commit_sha, target_kind=kind, target_id=target.id if target else None,
        target_url=target.base_url if target else None, target_authorized=authorized, state=S.QUEUED,
        spec_json={"registries": sorted(set(payload.registries)), "services": sorted(set(payload.services)),
                   "test_command": payload.test_command,
                   "http_checks": [c.model_dump(mode="json") for c in payload.http_checks],
                   "browser_checks": [c.model_dump(mode="json") for c in payload.browser_checks]},
        vcpus=limits.vcpus, memory_mb=limits.memory_mb, disk_mb=limits.disk_mb,
        wall_clock_seconds=limits.wall_clock_seconds, egress_allowlist=allow, secret_names=[],
        cleanup_status="not_needed", cleanup_attempts=0, artifact_hashes=[], test_results_json=[],
        observations_json=[],
    )
    db.add(job)
    await db.flush()
    S.log_event(db, job, actor=f"user:{user.id}", event="requested", to_state=S.QUEUED,
                detail={"target_kind": kind, "target_authorized": authorized, "limits": limits.as_dict()})
    await record_audit_for_user(db, user=user, action="runtime.job_requested", entity_type="runtime_job",
                                entity_id=str(job.id), repo_id=repo.id,
                                after={"commit_sha": job.commit_sha, "target_kind": kind,
                                       "target_id": str(job.target_id) if job.target_id else None})
    event = queue_job(db, "run_runtime_job", str(job.id))
    await db.commit()
    await flush_outbox_events(db, [event])
    await db.refresh(job)
    return await _job_out(db, job)


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
async def cancel_runtime_job(job_id: UUID, user: User = Depends(_job_writer),
                             db: AsyncSession = Depends(get_db)) -> JobOut:
    job = await _job_for_user(db, job_id, user, lock=True)
    if job.state in S.TERMINAL:
        raise HTTPException(status_code=409, detail=f"The job already finished ({job.state}).")
    if job.state != S.CANCELLING:
        now = datetime.now(UTC)
        job.cancel_requested_at, job.cancel_requested_by_user_id = now, user.id
        # A queued job never reached the fleet, so it is cancelled at once;
        # otherwise the worker stops it on the fleet and tears it down.
        to = S.CANCELLED if job.state == S.QUEUED else S.CANCELLING
        S.transition(db, job, to, actor=f"user:{user.id}", reason="Cancelled on request.", now=now)
        await record_audit_for_user(db, user=user, action="runtime.job_cancelled", entity_type="runtime_job",
                                    entity_id=str(job.id), repo_id=job.repo_id, after={"state": to})
        await db.commit()
        await db.refresh(job)
    return await _job_out(db, job)


@router.get("/jobs/{job_id}", response_model=JobOut)
async def get_runtime_job(job_id: UUID, user: User = Depends(get_internal_user),
                          db: AsyncSession = Depends(get_db)) -> JobOut:
    return await _job_out(db, await _job_for_user(db, job_id, user))


@router.get("/jobs", response_model=list[JobSummary])
async def list_runtime_jobs(repo_id: UUID | None = None, limit: int = Query(default=50, ge=1, le=200),
                            user: User = Depends(get_internal_user),
                            db: AsyncSession = Depends(get_db)) -> list[JobSummary]:
    stmt = select(RuntimeJob).where(RuntimeJob.workspace_id == user.workspace_id)
    if repo_id is not None:
        stmt = stmt.where(RuntimeJob.repo_id == repo_id)
    rows = (await db.execute(stmt.order_by(RuntimeJob.created_at.desc()).limit(limit))).scalars().all()
    return [_summary(j) for j in rows]
