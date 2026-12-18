"""The engine v3 pilot: shadow runs for named workspaces, kept apart from what customers see (ADR-0015).

A shadow run asks engine v3 about verdicts the primary engine has already stored. It is off by default and needs both
VERIFICATION_V3_SHADOW=true and the workspace's id in VERIFICATION_V3_PILOT_WORKSPACES; an empty list means nobody.

It runs as its own background job, after the customer's results are committed, so it cannot delay them, be charged to
the workspace's monthly budget, or undo them by failing. It never calls an AI model. The job checks the switch again when
it starts, so work still queued when the pilot is stopped is dropped. A run that crashes is stored as `blocked`: a pilot
that loses its failures would look better than it is.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import config as app_config
from app.db.models import (
    AssuranceProject,
    Commit,
    EvidenceItem,
    OutboxEvent,
    ProjectRequirement,
    Repo,
    RequirementVerification,
    Ticket,
    VerificationShadowResult,
    Workspace,
)
from app.db.session import AsyncSessionLocal
from app.queue.client import enqueue
from app.queue.outbox import queue_job
from app.verification.runtime_evidence import load_runtime_evidence
from app.verification.v3 import ENGINE_VERSION
from app.verification.v3 import service as v3_service
from app.verification.v3.integrity import SEAL_FIELD, seal
from app.verification.v3.session import AnalysisSession

logger = logging.getLogger(__name__)

JOB = "run_shadow_verifications"
MAX_COMMITS = 100                 # the engine reads the newest 25; more than that only says "there were more"
BUSY_RETRY_SECONDS = 30
ENGINE_ERROR = "engine error"
_running = asyncio.Lock()         # one shadow job per worker process: customers' jobs keep the other slots


def shadow_enabled(workspace_id: Any, cfg: Any = None) -> bool:
    cfg = cfg or app_config.get_settings()
    return bool(cfg.verification_v3_shadow and cfg.verification_engine_version.lower() != "v3"
                and str(workspace_id) in cfg.pilot_workspace_ids)


async def queue_shadow(db: AsyncSession, workspace_id: UUID, rows: list[RequirementVerification],
                       commits: list[Commit]) -> list[OutboxEvent]:
    """Record a shadow job in the caller's transaction (dispatch it with flush_outbox_events after the commit).
    Returns no event unless the workspace is in the pilot."""
    if not rows or not shadow_enabled(workspace_id):
        return []
    await db.flush()       # assigns the ids
    return [queue_job(db, JOB, str(workspace_id), [str(r.id) for r in rows], [str(c.id) for c in commits[:MAX_COMMITS]])]


def _crashed() -> dict[str, Any]:
    details: dict[str, Any] = {"engine_version": ENGINE_VERSION, "status": "blocked", "abstention_reason": ENGINE_ERROR,
                               "enforcement": "advisory"}
    details[SEAL_FIELD] = seal(details)
    return details


async def run_shadow_verifications(ctx: Any, workspace_id: str, verification_ids: list[str],
                                   commit_ids: list[str]) -> dict[str, Any]:
    """arq job. Safe to run twice: a verdict that already has a shadow result is skipped."""
    if not shadow_enabled(workspace_id):
        return {"status": "pilot_off", "recorded": 0}
    if _running.locked():
        await enqueue(JOB, workspace_id, verification_ids, commit_ids, _defer_by=BUSY_RETRY_SECONDS)
        return {"status": "deferred", "recorded": 0}
    async with _running:
        return await _run(UUID(workspace_id), [UUID(v) for v in verification_ids], [UUID(c) for c in commit_ids])


async def _run(workspace_id: UUID, verification_ids: list[UUID], commit_ids: list[UUID]) -> dict[str, Any]:
    cfg = replace(v3_service.settings_from_config(app_config.get_settings()), use_ai=False)
    recorded = crashed = 0
    async with AsyncSessionLocal() as db:
        # The workspace filter is the tenant boundary: ids from a payload are never trusted on their own.
        found = (await db.execute(
            select(RequirementVerification.id, Repo)
            .join(ProjectRequirement, RequirementVerification.requirement_id == ProjectRequirement.id)
            .join(AssuranceProject, ProjectRequirement.project_id == AssuranceProject.id)
            .join(Repo, AssuranceProject.repo_id == Repo.id)
            .where(RequirementVerification.id.in_(verification_ids), AssuranceProject.workspace_id == workspace_id,
                   Repo.workspace_id == workspace_id))).all()
        repos = {repo.id: repo for _, repo in found}
        allowed = {vid for vid, _ in found}
        if len(repos) != 1:
            return {"status": "nothing_to_do", "recorded": 0}
        repo = next(iter(repos.values()))
        workspace = await db.get(Workspace, workspace_id)
        by_id = {c.id: c for c in (await db.execute(
            select(Commit).where(Commit.id.in_(commit_ids), Commit.repo_id == repo.id))).scalars()}
        commits = [by_id[i] for i in commit_ids if i in by_id]       # exactly what the primary engine was given, in order
        tickets = list((await db.execute(select(Ticket).where(Ticket.repo_id == repo.id))).scalars())
        has_history = bool(commits) or (await db.execute(
            select(EvidenceItem.id).join(Commit, EvidenceItem.commit_id == Commit.id)
            .where(Commit.repo_id == repo.id).limit(1))).first() is not None
        evidence = await load_runtime_evidence(db, workspace_id=workspace_id, repo_id=repo.id,
                                               commit_sha=commits[0].sha if commits else None)
        provider = v3_service.provider_for(getattr(workspace, "github_installation_id", None), repo.full_name,
                                           cfg.max_context_files, archive_max_mb=cfg.archive_max_mb,
                                           full_max_files=cfg.full_max_files)
        session, diffs = AnalysisSession(), {}

        def load_diff(key: str) -> str:
            if key not in diffs:
                diffs[key] = v3_service.get_raw_diff(key)
            return diffs[key]

        for vid in (v for v in verification_ids if v in allowed):
            # Locks the verdict against a second copy of this job; readers and reviewers are not blocked.
            row = (await db.execute(
                select(RequirementVerification).where(RequirementVerification.id == vid)
                .with_for_update(skip_locked=True, key_share=True))).scalar_one_or_none()
            done = row is None or (await db.execute(select(VerificationShadowResult.id).where(
                VerificationShadowResult.primary_verification_id == vid))).first() is not None
            if done or row is None:
                await db.commit()      # releases the lock (a rollback would also expire everything loaded above)
                continue
            req = await db.get(ProjectRequirement, row.requirement_id)
            run = await v3_service.run_v3(
                req, commits, tickets, provider=provider, cfg=cfg, history_nonempty=has_history,
                runtime=evidence.for_requirement(row.requirement_id), test_runs=evidence.test_runs, session=session,
                diff_loader=load_diff)
            common = {"workspace_id": workspace_id, "requirement_id": row.requirement_id, "primary_verification_id": vid,
                      "primary_engine_version": row.engine_version or "1.0.0", "primary_status": row.status}
            if run is None:
                crashed += 1
                db.add(VerificationShadowResult(**common, engine_version=ENGINE_VERSION, status="blocked",
                                                confidence="low", details_json=_crashed()))
            else:
                v = run.verdict
                db.add(VerificationShadowResult(
                    **common, engine_version=v.engine_version, status=v.status, confidence=v.confidence,
                    snapshot_complete=run.snapshot_complete, latency_ms=run.latency_ms, ai_cost_usd=v.ai.cost_usd,
                    details_json=v.to_dict()))
            await db.commit()
            recorded += 1
    if crashed:
        logger.error("shadow run for workspace %s: engine v3 crashed on %s of %s verdicts", workspace_id, crashed, recorded)
    return {"status": "done", "recorded": recorded, "crashed": crashed}
