"""Runtime-runner results as engine-v3 evidence (ADR-0008 "evidence levels", ADR-0009).

What counts, and why:
  * Same commit only. A job is evidence only for the exact commit the verdict analyses (the newest commit the
    engine reads). A test that passed on an older commit says nothing about the code being verified now.
  * Finished jobs only (completed / failed / timed out / cancelled). Unfinished jobs are ignored, not "blocked":
    they may still finish.
  * Test results (JUnit from a `tests` job) are commit-wide: the engine itself decides which executed test, if
    any, exercises the requirement's code. They can raise evidence to `executed_test`, never alone to `runtime`.
    Every result is kept: when one job passes a test that another job failed on the same commit, the engine sees
    both and treats the test as flaky, not as passing (a rerun of the same code is not a fix).
  * HTTP/browser observations count only for the requirement a check was linked to when the job was created
    (`requirement_id`, validated against the project), and only for the criterion it named (or the requirement
    as a whole). Unlinked observations stay on the job and are not evidence for any verdict.
  * Authorization is re-checked now, not trusted from the job: an observation against a test target that has
    since been revoked, or in another workspace, is marked unauthorized, and the engine ignores it.
  * Attestation is re-checked: an observation's artifact hash must be one the API itself recorded for that job;
    otherwise the artifact is dropped, and a pass without an artifact does not count.

The engine's own rules then apply unchanged (`runtime.admit`): a failing authorized observation contradicts, a
blocked one is an abstention, a pass needs an artifact.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.verification.v3.model import RuntimeObservation, TestRunResult

TERMINAL_STATES = ("completed", "failed", "timed_out", "cancelled")
TEST_RUN_SOURCE = "runtime_runner"


@dataclass
class RuntimeEvidence:
    commit_sha: str | None = None
    test_runs: list[TestRunResult] = field(default_factory=list)
    by_requirement: dict[str, list[RuntimeObservation]] = field(default_factory=dict)
    jobs: list[str] = field(default_factory=list)
    unlinked_observations: int = 0

    def for_requirement(self, requirement_id: Any) -> list[RuntimeObservation]:
        return list(self.by_requirement.get(str(requirement_id), [])) if requirement_id is not None else []


def _outcome(raw: Any) -> str:
    return raw if raw in ("passed", "failed", "skipped", "error") else "error"


async def load_runtime_evidence(db: AsyncSession, *, workspace_id: UUID, repo_id: UUID,
                                commit_sha: str | None) -> RuntimeEvidence:
    from app.db.models import RuntimeJob, RuntimeTestTarget

    ev = RuntimeEvidence(commit_sha=commit_sha)
    if not commit_sha:
        return ev
    jobs = list((await db.execute(
        select(RuntimeJob).where(RuntimeJob.workspace_id == workspace_id, RuntimeJob.repo_id == repo_id,
                                 RuntimeJob.commit_sha == commit_sha.lower(),
                                 RuntimeJob.state.in_(TERMINAL_STATES))
        .order_by(RuntimeJob.finished_at.asc().nullsfirst(), RuntimeJob.created_at.asc()))).scalars().all())
    target_ids = {j.target_id for j in jobs if j.target_id is not None}
    live_targets: set[UUID] = set()
    if target_ids:
        live_targets = set((await db.execute(
            select(RuntimeTestTarget.id).where(RuntimeTestTarget.id.in_(target_ids),
                                               RuntimeTestTarget.workspace_id == workspace_id,
                                               RuntimeTestTarget.revoked_at.is_(None)))).scalars().all())
    seen_tests: set[tuple[str, str | None, str]] = set()
    for job in jobs:
        ev.jobs.append(str(job.id))
        recorded = set(job.artifact_hashes or [])
        for r in job.test_results_json or []:
            name = str(r.get("name") or "").strip()
            if not name:
                continue
            run = TestRunResult(name=name, path=r.get("path"), outcome=_outcome(r.get("outcome")),
                                source=TEST_RUN_SOURCE)
            key = (run.name, run.path, run.outcome)
            if key not in seen_tests:                  # identical repeats add nothing; differing outcomes are kept
                seen_tests.add(key)
                ev.test_runs.append(run)
        authorized_now = bool(job.target_authorized) and (job.target_id is None or job.target_id in live_targets)
        for o in job.observations_json or []:
            rid = o.get("requirement_id")
            if not rid:
                ev.unlinked_observations += 1
                continue
            artifact = o.get("artifact") if o.get("artifact") in recorded else None
            ci = o.get("criterion_index")
            ev.by_requirement.setdefault(str(rid), []).append(RuntimeObservation(
                criterion_index=ci if isinstance(ci, int) else None,
                result=o.get("result") if o.get("result") in ("pass", "fail", "blocked") else "blocked",
                method=str(o.get("method") or "runtime"), target=o.get("target"),
                authorized=bool(o.get("authorized")) and authorized_now, artifact=artifact,
                detail=f"runtime job {job.id}: {o.get('detail') or ''}"[:500]))
    return ev
