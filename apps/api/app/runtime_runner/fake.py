"""In-process fake runner for tests (ADR-0009).

It executes nothing. Each scenario scripts the states the fleet would report,
the artifacts it would return, and the failures to inject (submit errors,
teardown errors, tampered artifact bytes) so the orchestrator's state machine,
cleanup and evidence checks can be tested without any infrastructure.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from app.config import get_settings, is_production_like
from app.runtime_runner.driver import (
    ArtifactRef,
    RunnerError,
    RunnerEvent,
    RunnerHandle,
    RunnerStatus,
    TeardownReport,
)


@dataclass
class FakeArtifact:
    name: str
    kind: str
    content: bytes
    content_type: str = "application/octet-stream"

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.content).hexdigest()

    def ref(self) -> ArtifactRef:
        return ArtifactRef(self.name, self.kind, self.sha256, len(self.content), self.content_type)


@dataclass
class FakeScenario:
    statuses: list[str] = field(default_factory=lambda: ["running", "completed"])
    reason: str | None = None
    artifacts: list[FakeArtifact] = field(default_factory=list)
    events: list[RunnerEvent] = field(default_factory=list)
    submit_error: str | None = None
    submit_lost_reply: bool = False     # with submit_error: the VM was created, then the reply was lost
    status_error: str | None = None
    teardown_failures: int = 0          # raise this many times before tearing down
    secrets_destroyed: bool = True
    tampered: set[str] = field(default_factory=set)  # sha256s whose downloaded bytes are altered


class FakeRunnerDriver:
    name = "fake"

    def __init__(self, scenario: FakeScenario | None = None):
        if is_production_like(get_settings().env):
            raise RunnerError("The fake runner driver is refused outside dev/test.")
        self.reset(scenario)

    def reset(self, scenario: FakeScenario | None = None) -> None:
        self.scenario = scenario or FakeScenario()
        self.submitted: list[dict[str, Any]] = []
        self.received_secret_names: list[list[str]] = []
        self.cancelled: list[str] = []
        self.torn_down: list[str] = []
        self.teardown_attempts = 0
        self._live: dict[str, dict[str, Any]] = {}

    async def submit(self, spec: dict[str, Any], secrets: dict[str, str]) -> RunnerHandle:
        ref = str(spec["job_id"])          # the API chooses the id (ADR-0009)
        if self.scenario.submit_error and not self.scenario.submit_lost_reply:
            raise RunnerError(self.scenario.submit_error)
        self.submitted.append(spec)
        self.received_secret_names.append(sorted(secrets))
        self._live[ref] = {"polls": 0, "cancelled": False, "secrets": dict(secrets)}
        if self.scenario.submit_error:
            raise RunnerError(self.scenario.submit_error)
        return RunnerHandle(ref)

    def _job(self, handle: RunnerHandle) -> dict[str, Any]:
        job = self._live.get(handle.ref)
        if job is None:
            raise RunnerError(f"Unknown runner job {handle.ref}.")
        return job

    async def status(self, handle: RunnerHandle) -> RunnerStatus:
        if self.scenario.status_error:
            raise RunnerError(self.scenario.status_error)
        job = self._job(handle)
        if job["cancelled"]:
            return RunnerStatus("cancelled", reason="cancelled on request")
        seq = self.scenario.statuses
        state = seq[min(job["polls"], len(seq) - 1)]
        job["polls"] += 1
        artifacts = [a.ref() for a in self.scenario.artifacts] if state in ("completed", "failed", "timed_out") else []
        return RunnerStatus(state, reason=self.scenario.reason, artifacts=artifacts, events=list(self.scenario.events))

    async def cancel(self, handle: RunnerHandle) -> None:
        self._job(handle)["cancelled"] = True
        self.cancelled.append(handle.ref)

    async def fetch_artifact(self, handle: RunnerHandle, sha256: str) -> bytes:
        self._job(handle)
        for a in self.scenario.artifacts:
            if a.sha256 == sha256:
                return a.content + b"<tampered>" if sha256 in self.scenario.tampered else a.content
        raise RunnerError(f"Artifact {sha256} not found.")

    async def teardown(self, handle: RunnerHandle) -> TeardownReport:
        self.teardown_attempts += 1
        if self.teardown_attempts <= self.scenario.teardown_failures:
            raise RunnerError("teardown failed (injected)")
        job = self._live.pop(handle.ref, None)
        if job is not None:
            job["secrets"].clear()
        self.torn_down.append(handle.ref)
        return TeardownReport(destroyed=True, secrets_destroyed=self.scenario.secrets_destroyed, detail="fake teardown")

    def live_secret_count(self) -> int:
        return sum(len(j["secrets"]) for j in self._live.values())


FAKE_DRIVER: FakeRunnerDriver | None = None if is_production_like(get_settings().env) else FakeRunnerDriver()
