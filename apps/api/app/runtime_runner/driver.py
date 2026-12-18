"""The boundary between VeriSprint and the isolated runner fleet (ADR-0009).

A `RunnerDriver` hands a job to somewhere that can execute it safely and
reports back. Implementations never execute customer code in this process:
`FakeRunnerDriver` returns scripted results for tests; `RemoteRunnerDriver`
talks to the separate fleet over mTLS with signed requests and responses.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from app.config import Settings, get_settings, is_production_like

# States the fleet reports for one job.
RUNNER_STATES = ("queued", "running", "completed", "failed", "timed_out", "cancelled")
RUNNER_TERMINAL = frozenset({"completed", "failed", "timed_out", "cancelled"})

ARTIFACT_KINDS = ("junit", "playwright_report", "playwright_trace", "screenshot", "har", "http_response",
                  "execution_log", "other")


class RunnerError(Exception):
    """The fleet refused, failed, or could not be reached or trusted."""


class RunnerNotConfigured(RunnerError):
    pass


@dataclass(frozen=True)
class RunnerHandle:
    ref: str


@dataclass(frozen=True)
class ArtifactRef:
    name: str
    kind: str
    sha256: str
    size_bytes: int
    content_type: str


@dataclass(frozen=True)
class RunnerEvent:
    seq: int
    event: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class RunnerStatus:
    state: str
    reason: str | None = None
    artifacts: list[ArtifactRef] = field(default_factory=list)
    events: list[RunnerEvent] = field(default_factory=list)


@dataclass(frozen=True)
class TeardownReport:
    destroyed: bool
    secrets_destroyed: bool
    detail: str = ""

    @property
    def confirmed(self) -> bool:
        return self.destroyed and self.secrets_destroyed


@runtime_checkable
class RunnerDriver(Protocol):
    name: str

    async def submit(self, spec: dict[str, Any], secrets: dict[str, str]) -> RunnerHandle: ...

    async def status(self, handle: RunnerHandle) -> RunnerStatus: ...

    async def cancel(self, handle: RunnerHandle) -> None: ...

    async def fetch_artifact(self, handle: RunnerHandle, sha256: str) -> bytes: ...

    async def teardown(self, handle: RunnerHandle) -> TeardownReport: ...


def driver_configured(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    return s.runtime_runner_driver in ("remote", "fake")


def get_driver(settings: Settings | None = None) -> RunnerDriver:
    """The configured driver, or RunnerNotConfigured. Never falls back to local execution."""
    s = settings or get_settings()
    kind = s.runtime_runner_driver
    if kind == "remote":
        from app.runtime_runner.remote import RemoteRunnerDriver

        return RemoteRunnerDriver.from_settings(s)
    if kind == "fake":
        if is_production_like(s.env):
            raise RunnerNotConfigured("The fake runner driver is for tests only and is refused outside dev/test.")
        from app.runtime_runner.fake import FAKE_DRIVER

        if FAKE_DRIVER is None:
            raise RunnerNotConfigured("The fake runner driver is not available.")
        return FAKE_DRIVER
    raise RunnerNotConfigured("No isolated runner is configured, so runtime jobs are blocked (ADR-0009).")
