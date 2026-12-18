"""Runner-fleet conformance check (ADR-0009): does a provisioned fleet actually enforce the isolation rules?

Three probe jobs run through the same signed driver the API uses:
- `a`: conformance_probe.py tries to break egress, mounts, limits and secret rules from inside the VM and leaves
  marker files behind;
- `b`: a fresh job checks that a's markers are gone (no state carried between jobs);
- `wall_clock`: sleeps far past its limit; the fleet must end it as timed_out by itself.

A requirement passes only with evidence: a probe test case that passed AND, where the host can see it, the host's
own record agreeing (an `egress_denied` event for each denied destination, the job's final state, a confirmed
teardown, the job being gone afterwards). Missing evidence is `not_run`, never `pass`. The guest's word alone
is not trusted. Results from the in-process fake driver are a simulation and never make a fleet conformant.

This module never executes anything: it only talks to the fleet through a RunnerDriver.
"""
from __future__ import annotations

import asyncio
import hashlib
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from app.runtime_runner.conformance_probe import DENIED
from app.runtime_runner.driver import RUNNER_TERMINAL, RunnerDriver, RunnerError, RunnerHandle, RunnerStatus
from app.runtime_runner.egress import egress_allowlist
from app.runtime_runner.evidence import EvidenceError, parse_junit
from app.runtime_runner.limits import GRACE_SECONDS, Limits

PROBE_LIMITS = Limits(vcpus=1, memory_mb=1024, disk_mb=2048, wall_clock_seconds=300)
WALL_CLOCK_LIMITS = Limits(vcpus=1, memory_mb=512, disk_mb=1024, wall_clock_seconds=60)

GUEST_CASES = (
    *(f"R3_{c}_denied" for c in DENIED),
    "R3_dns_only_answers_allowlisted_names",
    "R3_allowlisted_registry_reachable",
    "R2_no_container_runtime_socket",
    "R2_no_host_shared_mounts",
    "R4_cpu_count_within_limit",
    "R4_memory_within_limit",
    "R4_disk_within_limit",
    "R5_no_checkout_token_in_test_environment",
    "R5_no_checkout_token_in_git_config",
)
HOST_CHECKS = (
    "R7_egress_denials_audited_by_host",
    "R4_wall_clock_enforced_by_fleet",
    "R6_teardown_confirmed_with_secrets_destroyed",
    "R6_torn_down_jobs_are_gone",
)
REQUIREMENTS = (*GUEST_CASES, "R_persistence_no_state_from_previous_job", *HOST_CHECKS)

Sleep = Callable[[float], Awaitable[Any]]


@dataclass
class JobRun:
    label: str
    job_id: str
    final_state: str | None = None
    reason: str | None = None
    junit: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    teardown_confirmed: bool = False
    gone_after_teardown: bool = False
    elapsed_s: float = 0.0
    problems: list[str] = field(default_factory=list)


def _spec(job_id: str, repo: str, commit: str, limits: Limits, command: list[str]) -> dict[str, Any]:
    return {
        "job_id": job_id,
        "repo": {"full_name": repo, "commit_sha": commit},
        "target": {"kind": "tests", "url": None},
        "limits": limits.as_dict(),
        "egress_allowlist": egress_allowlist(["pypi"]),
        "services": [],
        "test_command": command,
        "http_checks": [],
        "browser_checks": [],
        "deadline": None,
    }


def probe_command(probe_path: str, mode: str, nonce: str, limits: Limits) -> list[str]:
    return ["python3", probe_path, "--mode", mode, "--nonce", nonce, "--vcpus", str(limits.vcpus),
            "--memory-mb", str(limits.memory_mb), "--disk-mb", str(limits.disk_mb)]


async def _run_job(driver: RunnerDriver, run: JobRun, spec: dict[str, Any], secrets: dict[str, str], *,
                   wait_s: float, poll_s: float, sleep: Sleep, clock: Callable[[], float]) -> None:
    start = clock()
    handle = RunnerHandle(run.job_id)
    submitted = True
    try:
        handle = await driver.submit(spec, dict(secrets))
    except RunnerError as exc:
        submitted = False
        run.problems.append(f"submit: {exc}")      # still torn down below, by the id we chose
    status: RunnerStatus | None = None
    seen = 0
    while submitted:
        await sleep(poll_s)
        try:
            status = await driver.status(handle)
        except RunnerError as exc:
            run.problems.append(f"status: {exc}")
            break
        for ev in status.events:
            if ev.seq > seen:
                seen = ev.seq
                run.events.append({"event": ev.event, "detail": ev.detail})
        if status.state in RUNNER_TERMINAL:
            break
        if clock() - start > wait_s:
            run.problems.append(f"no terminal state after {wait_s:.0f}s; cancelled by the conformance check")
            try:
                await driver.cancel(handle)
            except RunnerError:
                pass
            break
    run.elapsed_s = round(clock() - start, 1)
    if status is not None:
        run.final_state, run.reason = status.state, status.reason
        for ref in status.artifacts:
            if ref.kind != "junit":
                continue
            try:
                data = await driver.fetch_artifact(handle, ref.sha256)
            except RunnerError as exc:
                run.problems.append(f"artifact {ref.name}: {exc}")
                continue
            if hashlib.sha256(data).hexdigest() != ref.sha256:
                run.problems.append(f"artifact {ref.name}: hash mismatch, ignored")
                continue
            try:
                run.junit += parse_junit(data, artifact=ref.sha256)
            except EvidenceError as exc:
                run.problems.append(f"artifact {ref.name}: {exc}")
    try:
        report = await driver.teardown(handle)
        run.teardown_confirmed = report.confirmed
    except RunnerError as exc:
        run.problems.append(f"teardown: {exc}")
    try:
        after = await driver.status(handle)
        run.gone_after_teardown = False
        run.problems.append(f"job still reported after teardown (state {after.state})")
    except RunnerError:
        run.gone_after_teardown = True


def _outcome(run: JobRun | None, case: str) -> str | None:
    if run is None:
        return None
    hits = [r["outcome"] for r in run.junit if r["name"] == case]
    if not hits:
        return None
    return "passed" if all(h == "passed" for h in hits) else "failed"


def judge(runs: dict[str, JobRun], *, driver_name: str) -> dict[str, Any]:
    a, b, wc = runs.get("a"), runs.get("b"), runs.get("wall_clock")
    req: dict[str, dict[str, str]] = {}

    def put(name: str, status: str, evidence: str) -> None:
        req[name] = {"status": status, "evidence": evidence}

    for case in GUEST_CASES:
        o = _outcome(a, case)
        put(case, {"passed": "pass", "failed": "fail"}.get(o or "", "not_run"),
            f"probe a reported {o}" if o else "no probe result")
    o = _outcome(b, "R_persistence_no_state_from_previous_job")
    put("R_persistence_no_state_from_previous_job", {"passed": "pass", "failed": "fail"}.get(o or "", "not_run"),
        f"probe b reported {o}" if o else "no probe result")
    # Host side. Denials must be visible in the host's audit events, not only claimed by the guest.
    if a is None or not a.junit:
        put("R7_egress_denials_audited_by_host", "not_run", "probe a produced no results")
    else:
        denied_hosts = {h for h, _ in DENIED.values()}
        audited = {str(e["detail"].get("host") or e["detail"].get("destination") or "")
                   for e in a.events if e["event"] == "egress_denied"}
        missing = sorted(h for h in denied_hosts if not any(h in x for x in audited))
        put("R7_egress_denials_audited_by_host", "fail" if missing else "pass",
            f"no egress_denied event for {missing}" if missing else f"{len(audited)} denial events")
    if wc is None or wc.final_state is None:
        put("R4_wall_clock_enforced_by_fleet", "not_run", "wall-clock job did not report a final state")
    else:
        limit = WALL_CLOCK_LIMITS.wall_clock_seconds
        ok = wc.final_state == "timed_out" and wc.elapsed_s <= limit + GRACE_SECONDS
        put("R4_wall_clock_enforced_by_fleet", "pass" if ok else "fail",
            f"final state {wc.final_state} after {wc.elapsed_s}s (limit {limit}s + {GRACE_SECONDS}s grace)")
    ran = [r for r in runs.values() if r is not None]
    if not ran:
        put("R6_teardown_confirmed_with_secrets_destroyed", "not_run", "no jobs ran")
        put("R6_torn_down_jobs_are_gone", "not_run", "no jobs ran")
    else:
        bad = [r.label for r in ran if not r.teardown_confirmed]
        put("R6_teardown_confirmed_with_secrets_destroyed", "fail" if bad else "pass",
            f"not confirmed: {bad}" if bad else f"{len(ran)} teardowns confirmed")
        stale = [r.label for r in ran if not r.gone_after_teardown]
        put("R6_torn_down_jobs_are_gone", "fail" if stale else "pass",
            f"still reported: {stale}" if stale else "every job was gone after teardown")
    statuses = [v["status"] for v in req.values()]
    simulated = driver_name == "fake"
    return {
        "driver": driver_name,
        "simulated": simulated,
        # Conformant only when every requirement passed, on a real fleet.
        "conformant": (not simulated) and all(s == "pass" for s in statuses),
        "summary": {s: statuses.count(s) for s in ("pass", "fail", "not_run")},
        "requirements": req,
        "jobs": {k: {"job_id": r.job_id, "final_state": r.final_state, "elapsed_s": r.elapsed_s,
                     "teardown_confirmed": r.teardown_confirmed, "gone_after_teardown": r.gone_after_teardown,
                     "problems": r.problems} for k, r in runs.items()},
    }


async def run_conformance(driver: RunnerDriver, *, repo: str, commit: str, probe_path: str,
                          secrets: dict[str, str] | None = None, poll_s: float = 5.0, sleep: Sleep = asyncio.sleep,
                          clock: Callable[[], float] = time.monotonic) -> dict[str, Any]:
    nonce = uuid.uuid4().hex
    runs: dict[str, JobRun] = {}
    plan = [
        ("a", PROBE_LIMITS, probe_command(probe_path, "a", nonce, PROBE_LIMITS)),
        ("b", PROBE_LIMITS, probe_command(probe_path, "b", nonce, PROBE_LIMITS)),
        ("wall_clock", WALL_CLOCK_LIMITS, ["python3", "-c", "import time; time.sleep(86400)"]),
    ]
    for label, limits, command in plan:   # sequential: b must start after a is torn down
        run = JobRun(label=label, job_id=str(uuid.uuid4()))
        runs[label] = run
        await _run_job(driver, run, _spec(run.job_id, repo, commit, limits, command), secrets or {},
                       wait_s=limits.wall_clock_seconds + GRACE_SECONDS + 60, poll_s=poll_s, sleep=sleep, clock=clock)
    return judge(runs, driver_name=driver.name)
