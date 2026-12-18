"""Drive one runtime job through the runner fleet (ADR-0009).

Runs in the arq worker. It never executes customer code: it builds the job
spec, mints per-job secrets in memory, hands both to a `RunnerDriver`, polls,
honours cancellation and the wall-clock deadline, downloads and re-hashes the
artifacts, parses evidence, and always asks the fleet to tear the job down.
`reap_runtime_jobs` (cron) finishes anything a crashed worker left behind and
retries teardowns that did not complete.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Repo, RuntimeJob, RuntimeJobArtifact, RuntimeTestTarget, Workspace
from app.db.session import AsyncSessionLocal
from app.runtime_runner import states as S
from app.runtime_runner.artifacts import ArtifactStore, get_artifact_store, storage_key
from app.runtime_runner.driver import (
    RUNNER_TERMINAL,
    RunnerDriver,
    RunnerError,
    RunnerHandle,
    RunnerNotConfigured,
    RunnerStatus,
    get_driver,
)
from app.runtime_runner.evidence import StoredArtifact, browser_check_title, build_evidence
from app.runtime_runner.limits import GRACE_SECONDS

logger = logging.getLogger(__name__)

POLL_SECONDS = 5.0
MAX_STATUS_ERRORS = 5
TEARDOWN_TRIES_PER_PASS = 3
MAX_CLEANUP_ATTEMPTS = 50
MAX_ARTIFACTS = 200
MAX_TOTAL_ARTIFACT_BYTES = 250 * 1024 * 1024
QUEUED_TIMEOUT = timedelta(hours=1)
MAX_RUNNER_EVENTS = 1000          # runner events recorded per job; beyond this one "capped" event is logged
MAX_EVENT_DETAIL_BYTES = 4096     # larger details are replaced by a truncated preview
# Credentials that must never reach the audit log, whatever the runner sends back.
_TOKEN = re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b|x-access-token:[^@\s\"]+")


def _redact(text: str) -> str:
    return _TOKEN.sub("[redacted]", text)


def _bounded(detail: dict[str, Any]) -> dict[str, Any]:
    """A runner-supplied event detail, redacted and size-limited, for the append-only audit log."""
    try:
        text = _redact(json.dumps(detail, default=str))
    except (TypeError, ValueError):
        return {"unreadable": True}
    if len(text) > MAX_EVENT_DETAIL_BYTES:
        return {"truncated": True, "bytes": len(text), "preview": text[:1000]}
    out = json.loads(text)
    return out if isinstance(out, dict) else {"value": out}
ORCHESTRATOR = "orchestrator"
REAPER = "reaper"

Clock = Callable[[], datetime]
Sleep = Callable[[float], Awaitable[Any]]
SecretProvider = Callable[[RuntimeJob, Repo, Workspace], Awaitable[dict[str, str]]]
SessionFactory = Callable[[], Any]


def _utcnow() -> datetime:
    return datetime.now(UTC)


async def github_checkout_token(job: RuntimeJob, repo: Repo, workspace: Workspace) -> dict[str, str]:
    """A read-only installation token scoped to this one repository, minted for this job only."""
    from app.config import get_settings
    from app.integrations.github_client import _app_jwt

    s = get_settings()
    if not (s.github_app_id and s.github_app_private_key and workspace.github_installation_id):
        raise RunnerError("The GitHub App is not configured, so no checkout token can be minted.")
    name = repo.full_name.split("/", 1)[-1]
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"https://api.github.com/app/installations/{workspace.github_installation_id}/access_tokens",
            headers={"Authorization": f"Bearer {_app_jwt()}", "Accept": "application/vnd.github+json"},
            json={"repositories": [name], "permissions": {"contents": "read"}},
        )
    if resp.status_code != 201:
        raise RunnerError(f"GitHub refused a checkout token (HTTP {resp.status_code}).")
    return {"REPO_CHECKOUT_TOKEN": resp.json()["token"]}


def _for_fleet(check: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in check.items() if k not in ("requirement_id", "criterion_index")}


def build_spec(job: RuntimeJob, repo: Repo) -> dict[str, Any]:
    """What the fleet receives. No VeriSprint secrets, URLs of internal systems, or customer personal data."""
    spec = job.spec_json or {}
    return {
        "job_id": str(job.id),
        "repo": {"full_name": repo.full_name, "commit_sha": job.commit_sha},
        "target": {"kind": job.target_kind, "url": job.target_url},
        "limits": {"vcpus": job.vcpus, "memory_mb": job.memory_mb, "disk_mb": job.disk_mb,
                   "wall_clock_seconds": job.wall_clock_seconds},
        "egress_allowlist": list(job.egress_allowlist or []),
        "services": list(spec.get("services") or []),
        "test_command": spec.get("test_command"),
        # The fleet gets what to run, not which requirement it is evidence for.
        "http_checks": [_for_fleet(c) for c in spec.get("http_checks") or []],
        "browser_checks": [{**_for_fleet(c), "title": browser_check_title(i)}
                           for i, c in enumerate(spec.get("browser_checks") or [])],
        "deadline": job.deadline_at.isoformat() if job.deadline_at else None,
    }


async def _lock(db: AsyncSession, job_id: UUID) -> RuntimeJob | None:
    return (await db.execute(
        select(RuntimeJob).where(RuntimeJob.id == job_id).with_for_update().execution_options(populate_existing=True)
    )).scalar_one_or_none()


async def _fail_before_dispatch(db: AsyncSession, job: RuntimeJob, reason: str, now: datetime) -> str:
    S.transition(db, job, S.FAILED, actor=ORCHESTRATOR, reason=reason, now=now)
    job.cleanup_status = "not_needed"
    await db.commit()
    return S.FAILED


async def _fail_dispatch_unknown(driver: RunnerDriver, db: AsyncSession, job: RuntimeJob, reason: str,
                                 now: datetime) -> str:
    """The create request may have reached the fleet (a timeout, a lost or unverifiable reply, an error after
    creation): a VM holding this job's checkout token may exist. It is addressed by the id the API chose, its
    reference is recorded first, and it is torn down; the reaper retries until teardown is confirmed."""
    job.runner_job_ref = str(job.id)
    job.cleanup_status = "pending"
    S.transition(db, job, S.FAILED, actor=ORCHESTRATOR, reason=reason, now=now)
    S.log_event(db, job, actor=ORCHESTRATOR, event="dispatch_outcome_unknown",
                detail={"runner_job_ref": job.runner_job_ref})
    await db.commit()
    job = await _lock(db, job.id) or job
    await _teardown(driver, db, job, RunnerHandle(job.runner_job_ref or str(job.id)), actor=ORCHESTRATOR, now=now)
    await db.commit()
    return S.FAILED


async def _teardown(driver: RunnerDriver, db: AsyncSession, job: RuntimeJob, handle: RunnerHandle, *, actor: str,
                    now: datetime) -> bool:
    """Ask the fleet to destroy the VM and the job's secrets. Records the outcome; never raises."""
    last_error = None
    for _ in range(TEARDOWN_TRIES_PER_PASS):
        job.cleanup_attempts = (job.cleanup_attempts or 0) + 1
        try:
            report = await driver.teardown(handle)
        except Exception as exc:  # noqa: BLE001 - any failure leaves cleanup pending for the reaper
            last_error = f"{type(exc).__name__}: {exc}"[:300]
            continue
        if report.confirmed:
            job.cleanup_status, job.cleaned_up_at = "confirmed", now
            S.log_event(db, job, actor=actor, event="teardown_confirmed",
                        detail={"secrets_destroyed": True, "detail": report.detail[:300]})
            return True
        last_error = f"teardown not confirmed (destroyed={report.destroyed}, secrets_destroyed={report.secrets_destroyed})"
    job.cleanup_status = "failed"
    S.log_event(db, job, actor=actor, event="teardown_failed", detail={"error": last_error or "unknown"})
    return False


async def _collect(driver: RunnerDriver, handle: RunnerHandle, job: RuntimeJob, status: RunnerStatus | None,
                   store: ArtifactStore) -> tuple[list[StoredArtifact], list[dict[str, Any]], list[str]]:
    """Download, re-hash and store artifacts. Returns (stored, artifact rows, problems)."""
    stored: list[StoredArtifact] = []
    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    if status is None:
        return stored, rows, problems
    total = 0
    seen: set[str] = set()
    for ref in status.artifacts[:MAX_ARTIFACTS]:
        if ref.sha256 in seen:
            continue
        seen.add(ref.sha256)
        if total + ref.size_bytes > MAX_TOTAL_ARTIFACT_BYTES:
            problems.append(f"{ref.name}: skipped, the job's artifact budget is used up.")
            continue
        try:
            data = await driver.fetch_artifact(handle, ref.sha256)
        except RunnerError as exc:
            problems.append(f"{ref.name}: could not be downloaded ({exc}).")
            continue
        actual = hashlib.sha256(data).hexdigest()
        if actual != ref.sha256 or len(data) != ref.size_bytes:
            problems.append(f"{ref.name}: rejected, its sha256 or size does not match what the runner reported.")
            continue
        total += len(data)
        key = storage_key(str(job.workspace_id), str(job.id), actual)
        store.put(key, data, ref.content_type)
        stored.append(StoredArtifact(ref.name, ref.kind, actual, data))
        rows.append({"kind": ref.kind, "name": ref.name, "sha256": actual, "size_bytes": len(data),
                     "content_type": ref.content_type, "storage_key": key})
    if len(status.artifacts) > MAX_ARTIFACTS:
        problems.append(f"Only the first {MAX_ARTIFACTS} artifacts were kept.")
    return stored, rows, problems


async def execute_job(job_id: UUID | str, *, driver: RunnerDriver | None = None,
                      secret_provider: SecretProvider | None = None, store: ArtifactStore | None = None,
                      sleep: Sleep = asyncio.sleep, clock: Clock = _utcnow, poll_seconds: float = POLL_SECONDS,
                      session_factory: SessionFactory = AsyncSessionLocal) -> str:
    """Run one queued job to a terminal state. Returns the final state. Idempotent for non-queued jobs."""
    job_id = UUID(str(job_id))
    provider = secret_provider or github_checkout_token
    store = store or get_artifact_store()

    # ---- 1. dispatch --------------------------------------------------
    async with session_factory() as db:
        job = await _lock(db, job_id)
        if job is None:
            return "missing"
        if job.state != S.QUEUED:
            return job.state  # already cancelled, or a duplicate delivery
        now = clock()
        if job.target_kind in ("http", "browser"):
            target = await db.get(RuntimeTestTarget, job.target_id) if job.target_id else None
            if not job.target_authorized:
                return await _fail_before_dispatch(db, job, "Refused: the target is not a confirmed test environment.", now)
            if job.target_id and (target is None or target.revoked_at is not None
                                  or target.workspace_id != job.workspace_id):
                return await _fail_before_dispatch(db, job, "Refused: the test target was revoked.", now)
        try:
            driver = driver or get_driver()
        except RunnerNotConfigured as exc:
            return await _fail_before_dispatch(db, job, f"Blocked: {exc}", now)
        repo = await db.get(Repo, job.repo_id)
        workspace = await db.get(Workspace, job.workspace_id)
        if repo is None or workspace is None or repo.workspace_id != job.workspace_id:
            return await _fail_before_dispatch(db, job, "Repository is no longer connected.", now)
        job.deadline_at = now + timedelta(seconds=job.wall_clock_seconds + GRACE_SECONDS)
        spec = build_spec(job, repo)
        secrets: dict[str, str] = {}
        sent = False
        try:
            secrets = dict(await provider(job, repo, workspace))
            job.secret_names = sorted(secrets)
            sent = True
            handle = await driver.submit(spec, secrets)
        except Exception as exc:  # noqa: BLE001 - see below for what is torn down
            why = _redact(f"Could not dispatch the job: {type(exc).__name__}: {exc}")[:500]
            if not sent:     # no request reached the fleet
                return await _fail_before_dispatch(db, job, why, now)
            return await _fail_dispatch_unknown(driver, db, job, why, now)
        finally:
            for k in list(secrets):
                secrets[k] = ""
            secrets.clear()
        job.runner_job_ref = handle.ref
        job.cleanup_status = "pending"
        S.transition(db, job, S.DISPATCHED, actor=ORCHESTRATOR, now=now,
                     detail={"driver": driver.name, "runner_job_ref": handle.ref, "secret_names": job.secret_names,
                             "egress_allowlist": job.egress_allowlist})
        await db.commit()

    # ---- 2. poll ------------------------------------------------------
    final: str = S.FAILED
    reason: str | None = None
    last_status: RunnerStatus | None = None
    seen_seq = 0
    recorded = 0
    errors = 0
    try:
        while True:
            await sleep(poll_seconds)
            async with session_factory() as db:
                job = await _lock(db, job_id)
                if job is None:
                    final, reason = S.FAILED, "Job row disappeared (workspace erased?)."
                    break
                now = clock()
                if job.state == S.CANCELLING:
                    try:
                        await driver.cancel(handle)
                    except RunnerError as exc:
                        S.log_event(db, job, actor=ORCHESTRATOR, event="cancel_error", detail={"error": _redact(str(exc))[:300]})
                        await db.commit()
                    final, reason = S.CANCELLED, "Cancelled on request."
                    break
                if job.state in S.TERMINAL:
                    return job.state  # the reaper finished it
                if job.deadline_at and now >= job.deadline_at:
                    try:
                        await driver.cancel(handle)
                    except RunnerError:
                        pass
                    final, reason = S.TIMED_OUT, f"Wall-clock limit of {job.wall_clock_seconds}s exceeded."
                    break
                try:
                    status = await driver.status(handle)
                    errors = 0
                except RunnerError as exc:
                    errors += 1
                    S.log_event(db, job, actor=ORCHESTRATOR, event="status_error", detail={"error": _redact(str(exc))[:300]})
                    await db.commit()
                    if errors >= MAX_STATUS_ERRORS:
                        final, reason = S.FAILED, f"Runner unreachable after {errors} attempts: {exc}"[:500]
                        try:
                            await driver.cancel(handle)
                        except RunnerError:
                            pass
                        break
                    continue
                for ev in status.events:
                    if ev.seq <= seen_seq:
                        continue
                    seen_seq = ev.seq
                    if recorded < MAX_RUNNER_EVENTS:
                        S.log_event(db, job, actor="runner", event=ev.event or "runner_event", detail=_bounded(ev.detail))
                    elif recorded == MAX_RUNNER_EVENTS:
                        S.log_event(db, job, actor=ORCHESTRATOR, event="runner_events_capped",
                                    detail={"limit": MAX_RUNNER_EVENTS})
                    recorded += 1
                if status.state == "running" and job.state == S.DISPATCHED:
                    S.transition(db, job, S.RUNNING, actor=ORCHESTRATOR, now=now)
                await db.commit()
                if status.state in RUNNER_TERMINAL:
                    last_status = status
                    final = {"completed": S.COMPLETED, "failed": S.FAILED, "timed_out": S.TIMED_OUT}.get(status.state, S.FAILED)
                    reason = _redact(status.reason) if status.reason else (
                        "The runner cancelled the job." if status.state == "cancelled" else None)
                    break
    except Exception as exc:
        logger.exception("runtime job %s: orchestrator error", job_id)
        final, reason = S.FAILED, f"Orchestrator error: {type(exc).__name__}"

    # ---- 3. collect, tear down, finalise (always) ---------------------
    if last_status is None and final in (S.FAILED, S.TIMED_OUT):
        try:  # partial evidence: logs, failures observed before the stop
            last_status = await driver.status(handle)
        except Exception:  # noqa: BLE001
            last_status = None
    async with session_factory() as db:
        job = await _lock(db, job_id)
        if job is None:
            try:
                await driver.teardown(handle)
            except Exception:  # noqa: BLE001
                logger.warning("runtime job %s vanished; teardown failed, fleet watchdog will destroy it", job_id)
            return final
        try:
            stored, rows, problems = await _collect(driver, handle, job, last_status, store)
        except Exception as exc:  # noqa: BLE001
            stored, rows, problems = [], [], [f"Artifact collection failed: {type(exc).__name__}"]
        await _teardown(driver, db, job, handle, actor=ORCHESTRATOR, now=clock())
        if job.state in S.TERMINAL:
            await db.commit()
            return job.state
        if job.state == S.CANCELLING and final != S.TIMED_OUT:
            final, reason = S.CANCELLED, "Cancelled on request."
        if final == S.CANCELLED and job.state != S.CANCELLING:
            final = S.FAILED  # only a requested cancellation ends as cancelled
        test_results, observations, parse_problems = build_evidence(
            job_id=str(job.id), target_kind=job.target_kind, spec=job.spec_json or {}, target_url=job.target_url,
            authorized=bool(job.target_authorized), artifacts=stored, final_state=final, reason=reason)
        for row in rows:
            db.add(RuntimeJobArtifact(job_id=job.id, workspace_id=job.workspace_id, **row))
        job.artifact_hashes = [r["sha256"] for r in rows]
        job.test_results_json = test_results
        job.observations_json = observations
        for p in problems + parse_problems:
            S.log_event(db, job, actor=ORCHESTRATOR, event="evidence_problem", detail={"problem": p[:500]})
        S.transition(db, job, final, actor=ORCHESTRATOR, reason=reason, now=clock(),
                     detail={"artifacts": len(rows), "test_results": len(test_results),
                             "observations": len(observations)})
        await db.commit()
        return final


async def reap_runtime_jobs(ctx: dict | None = None, *, driver: RunnerDriver | None = None,
                            clock: Clock = _utcnow, session_factory: SessionFactory = AsyncSessionLocal) -> int:
    """Cron: finalise jobs a dead worker abandoned and retry unconfirmed teardowns. Returns jobs touched."""
    now = clock()
    touched = 0
    async with session_factory() as db:
        rows = (await db.execute(
            select(RuntimeJob.id).where(or_(
                RuntimeJob.state.in_(tuple(S.ACTIVE)) & (RuntimeJob.deadline_at < now - timedelta(seconds=GRACE_SECONDS)),
                (RuntimeJob.state == S.QUEUED) & (RuntimeJob.created_at < now - QUEUED_TIMEOUT),
                RuntimeJob.state.in_(tuple(S.TERMINAL)) & RuntimeJob.cleanup_status.in_(("pending", "failed"))
                & RuntimeJob.runner_job_ref.is_not(None) & (RuntimeJob.cleanup_attempts < MAX_CLEANUP_ATTEMPTS),
            )).limit(100)
        )).scalars().all()
    for job_id in rows:
        async with session_factory() as db:
            job = await _lock(db, job_id)
            if job is None:
                continue
            if job.state == S.QUEUED:
                S.transition(db, job, S.FAILED, actor=REAPER, reason="Never dispatched to the runner.", now=now)
                job.cleanup_status = "not_needed"
                await db.commit()
                touched += 1
                continue
            try:
                drv = driver or get_driver()
            except RunnerNotConfigured as exc:
                S.log_event(db, job, actor=REAPER, event="reap_blocked", detail={"error": _redact(str(exc))[:300]})
                await db.commit()
                continue
            handle = RunnerHandle(job.runner_job_ref) if job.runner_job_ref else None
            if job.state in S.ACTIVE:
                if handle is not None:
                    try:
                        await drv.cancel(handle)
                    except Exception as exc:  # noqa: BLE001 - teardown below still runs
                        S.log_event(db, job, actor=REAPER, event="cancel_error", detail={"error": _redact(str(exc))[:300]})
                to = S.CANCELLED if job.state == S.CANCELLING else S.TIMED_OUT
                S.transition(db, job, to, actor=REAPER, now=now,
                             reason="The worker stopped tracking this job; it was stopped and cleaned up by the reaper.")
                job.observations_json = build_evidence(
                    job_id=str(job.id), target_kind=job.target_kind, spec=job.spec_json or {},
                    target_url=job.target_url, authorized=bool(job.target_authorized), artifacts=[],
                    final_state=to, reason="reaped")[1]
            if handle is not None and job.cleanup_status != "confirmed":
                await _teardown(drv, db, job, handle, actor=REAPER, now=now)
            await db.commit()
            touched += 1
    return touched


async def run_runtime_job(ctx: dict, job_id: str) -> str:
    """arq entrypoint."""
    return await execute_job(job_id)
