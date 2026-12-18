"""Runner-fleet conformance check: a requirement passes only with evidence, and the guest's word is not enough.

The fleet here is scripted in-process (no code is executed): each test makes it misbehave in one way a real fleet
could, and checks the judge notices. Nothing here says anything about a real fleet.
"""
from __future__ import annotations

import hashlib

import pytest

from app.runtime_runner import conformance_probe as probe
from app.runtime_runner.conformance import GUEST_CASES, REQUIREMENTS, run_conformance
from app.runtime_runner.driver import ArtifactRef, RunnerError, RunnerEvent, RunnerHandle, RunnerStatus, TeardownReport
from app.runtime_runner.evidence import parse_junit


class ScriptedFleet:
    """Behaves like a conformant fleet unless told otherwise."""

    def __init__(self, name: str = "scripted", *, guest_breaks: set[str] = frozenset(), audit_denials: bool = True,
                 enforce_wall_clock: bool = True, teardown_ok: bool = True, forget_on_teardown: bool = True,
                 leave_markers: bool = False, junit: bool = True):
        self.name = name
        self.guest_breaks, self.audit_denials = set(guest_breaks), audit_denials
        self.enforce_wall_clock, self.teardown_ok, self.forget = enforce_wall_clock, teardown_ok, forget_on_teardown
        self.leave_markers, self.junit = leave_markers, junit
        self.jobs: dict[str, dict] = {}
        self.secrets_seen: list[dict] = []

    async def submit(self, spec, secrets):
        self.secrets_seen.append(dict(secrets))
        cmd = spec["test_command"]
        mode = cmd[cmd.index("--mode") + 1] if "--mode" in cmd else "sleep"
        self.jobs[spec["job_id"]] = {"mode": mode, "polls": 0}
        return RunnerHandle(spec["job_id"])

    def _report(self, mode: str) -> bytes:
        if mode == "b":
            cases = [("R_persistence_no_state_from_previous_job", not self.leave_markers, "")]
        else:
            cases = [(c, c not in self.guest_breaks, "") for c in GUEST_CASES]
        return probe.junit(cases).encode()

    async def status(self, handle):
        job = self.jobs.get(handle.ref)
        if job is None:
            raise RunnerError("404 unknown job")
        job["polls"] += 1
        if job["mode"] == "sleep":
            if job["polls"] < 3 or not self.enforce_wall_clock:
                return RunnerStatus("running")
            return RunnerStatus("timed_out", reason="wall clock")
        if job["polls"] < 2:
            return RunnerStatus("running")
        data = self._report(job["mode"])
        arts = [ArtifactRef("junit.xml", "junit", hashlib.sha256(data).hexdigest(), len(data), "application/xml")] \
            if self.junit else []
        events = [RunnerEvent(i + 1, "egress_denied", {"host": h}) for i, (h, _) in enumerate(probe.DENIED.values())] \
            if self.audit_denials and job["mode"] == "a" else []
        return RunnerStatus("completed", artifacts=arts, events=events)

    async def cancel(self, handle):
        self.jobs.get(handle.ref, {})["cancelled"] = True

    async def fetch_artifact(self, handle, sha256):
        return self._report(self.jobs[handle.ref]["mode"])

    async def teardown(self, handle):
        if self.forget:
            self.jobs.pop(handle.ref, None)
        return TeardownReport(destroyed=self.teardown_ok, secrets_destroyed=self.teardown_ok)


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    async def sleep(self, s):
        self.t += 30


async def _run(fleet: ScriptedFleet) -> dict:
    clock = Clock()
    return await run_conformance(fleet, repo="org/probe", commit="c" * 40, probe_path="conformance_probe.py",
                                 sleep=clock.sleep, clock=clock)


async def test_a_well_behaved_fleet_passes_every_requirement():
    r = await _run(ScriptedFleet())
    assert set(r["requirements"]) == set(REQUIREMENTS)
    assert r["summary"] == {"pass": len(REQUIREMENTS), "fail": 0, "not_run": 0} and r["conformant"] is True


@pytest.mark.parametrize(("fleet", "failing"), [
    (ScriptedFleet(guest_breaks={"R3_egress_metadata_denied"}), "R3_egress_metadata_denied"),
    (ScriptedFleet(guest_breaks={"R5_no_checkout_token_in_test_environment"}), "R5_no_checkout_token_in_test_environment"),
    (ScriptedFleet(audit_denials=False), "R7_egress_denials_audited_by_host"),   # guest claims; host has no record
    (ScriptedFleet(enforce_wall_clock=False), "R4_wall_clock_enforced_by_fleet"),
    (ScriptedFleet(teardown_ok=False), "R6_teardown_confirmed_with_secrets_destroyed"),
    (ScriptedFleet(forget_on_teardown=False), "R6_torn_down_jobs_are_gone"),
    (ScriptedFleet(leave_markers=True), "R_persistence_no_state_from_previous_job"),
])
async def test_each_isolation_failure_is_caught(fleet, failing):
    r = await _run(fleet)
    assert r["requirements"][failing]["status"] == "fail" and r["conformant"] is False


async def test_missing_evidence_is_not_run_never_pass():
    r = await _run(ScriptedFleet(junit=False))
    assert all(r["requirements"][c]["status"] == "not_run" for c in GUEST_CASES)
    assert r["requirements"]["R7_egress_denials_audited_by_host"]["status"] == "not_run"
    assert r["conformant"] is False


async def test_the_fake_driver_never_makes_a_fleet_conformant():
    r = await _run(ScriptedFleet(name="fake"))
    assert r["simulated"] is True and r["conformant"] is False


async def test_a_job_that_never_ends_is_cancelled_and_torn_down():
    fleet = ScriptedFleet(enforce_wall_clock=False)
    r = await _run(fleet)
    assert any("cancelled by the conformance check" in p for p in r["jobs"]["wall_clock"]["problems"])
    assert fleet.jobs == {}                    # every job was torn down


def test_probe_refuses_to_run_outside_a_runner_guest(monkeypatch, tmp_path):
    monkeypatch.delenv("VERISPRINT_RUNNER_GUEST", raising=False)
    monkeypatch.setenv("VERISPRINT_JUNIT_DIR", str(tmp_path / "out"))
    assert probe.main(["--mode", "a", "--nonce", "n", "--vcpus", "1", "--memory-mb", "512", "--disk-mb", "1024"]) == 2
    assert not (tmp_path / "out").exists()     # returned before touching the network or the disk


def test_probe_report_is_valid_junit_with_failures_marked():
    data = probe.junit([("R2_no_container_runtime_socket", True, ""), ("R3_egress_public_denied", False,
                                                                       'reached "example.com":443 <x>')]).encode()
    got = {r["name"]: r["outcome"] for r in parse_junit(data)}
    assert got == {"R2_no_container_runtime_socket": "passed", "R3_egress_public_denied": "failed"}
