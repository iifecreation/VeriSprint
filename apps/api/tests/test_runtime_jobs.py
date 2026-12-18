"""Isolated runtime runner (ADR-0009): API, RBAC, tenant isolation, and the orchestrator's lifecycle.

Execution is always the in-process FakeRunnerDriver: nothing here (or in the
code under test) runs customer code on this machine.
"""
import hashlib
from datetime import UTC, datetime, timedelta

import pytest
from conftest import unique_int
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from test_runtime_runner import JUNIT, har, playwright_report

from app.auth.security import create_access_token
from app.config import get_settings
from app.db.models import AssuranceProject, RuntimeJob, RuntimeJobArtifact, RuntimeJobEvent, User, UserRole
from app.db.session import AsyncSessionLocal
from app.main import app
from app.routers import runtime_jobs as router_mod
from app.runtime_runner import states as S
from app.runtime_runner.artifacts import MemoryArtifactStore
from app.runtime_runner.driver import RunnerEvent
from app.runtime_runner.evidence import counts_as_passing
from app.runtime_runner.fake import FAKE_DRIVER, FakeArtifact, FakeScenario
from app.runtime_runner.orchestrator import execute_job, reap_runtime_jobs

SHA = "a" * 40


def _bearer(u: User) -> dict[str, str]:
    return {"Authorization": "Bearer " + create_access_token(
        user_id=u.id, workspace_id=u.workspace_id, role=u.role.value, token_version=u.token_version)}


def _user(ws, role) -> User:
    n = unique_int()
    return User(github_id=n, github_login=f"rt-{n}", email=f"rt-{n}@example.com", role=role, workspace_id=ws.id)


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


class Clock:
    """Deterministic time: each orchestrator sleep advances the clock."""

    def __init__(self):
        self.now = datetime.now(UTC)
        self.hooks: dict[int, object] = {}
        self.sleeps = 0

    def __call__(self) -> datetime:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps += 1
        self.now += timedelta(seconds=seconds)
        hook = self.hooks.get(self.sleeps)
        if hook is not None:
            await hook()


async def _secrets(job, repo, workspace) -> dict[str, str]:
    return {"REPO_CHECKOUT_TOKEN": "ghs_test_only_token"}


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.setattr(get_settings(), "runtime_runner_driver", "fake")
    monkeypatch.setattr(router_mod, "_resolve_host", lambda host, port: ["93.184.216.34"])
    FAKE_DRIVER.reset()
    yield FAKE_DRIVER
    FAKE_DRIVER.reset()


@pytest.fixture
async def setup(db, workspace, other_workspace, repo):
    users = {r: _user(workspace, role) for r, role in [
        ("owner", UserRole.OWNER), ("admin", UserRole.WORKSPACE_ADMIN), ("manager", UserRole.MANAGER),
        ("reviewer", UserRole.REVIEWER), ("developer", UserRole.DEVELOPER), ("viewer", UserRole.VIEWER),
        ("client", UserRole.CLIENT)]}
    users["outsider"] = _user(other_workspace, UserRole.WORKSPACE_ADMIN)
    db.add_all(users.values())
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Runtime project")
    db.add(project)
    await db.commit()
    return users, project


async def _target(c, admin, url="https://staging.example.com") -> dict:
    r = await c.post("/runtime/targets", headers=_bearer(admin),
                     json={"label": "Staging", "base_url": url, "confirm_test_environment": True})
    assert r.status_code == 201, r.text
    return r.json()


def _tests_job(repo, **kw) -> dict:
    return {"repo_id": str(repo.id), "commit_sha": SHA, "target_kind": "tests", "registries": ["pypi"],
            "services": ["postgres"], **kw}


def _http_job(repo, target_id=None, checks=None, **kw) -> dict:
    return {"repo_id": str(repo.id), "commit_sha": SHA, "target_kind": "http", "confirm_test_environment": True,
            "target_id": target_id, "http_checks": checks or [
                {"criterion_index": 0, "method": "GET", "path": "/health", "expect_status": 200},
                {"criterion_index": 1, "method": "GET", "path": "/api/admin", "expect_status": 403}], **kw}


async def _job(job_id) -> RuntimeJob:
    async with AsyncSessionLocal() as s:
        return await s.get(RuntimeJob, job_id)


async def _events(job_id) -> list[tuple[str, str | None, str | None]]:
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(select(RuntimeJobEvent).where(RuntimeJobEvent.job_id == job_id)
                                .order_by(RuntimeJobEvent.created_at, RuntimeJobEvent.id))).scalars().all()
        return [(e.event, e.from_state, e.to_state) for e in rows]


# ================================================================== API: RBAC and tenancy
async def test_disabled_runner_refuses_requests_with_503(db, setup, repo, monkeypatch):
    users, _ = setup
    monkeypatch.setattr(get_settings(), "runtime_runner_driver", "disabled")
    async with _client() as c:
        r = await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))
    assert r.status_code == 503 and "never run on the API host" in r.json()["detail"]
    assert (await db.execute(text("select count(*) from runtime_jobs where repo_id=:r"), {"r": repo.id})).scalar() == 0


async def test_only_permitted_roles_request_jobs_and_everyone_internal_reads(db, setup, repo, runner):
    users, _ = setup
    async with _client() as c:
        for role in ("developer", "viewer", "client"):
            assert (await c.post("/runtime/jobs", headers=_bearer(users[role]), json=_tests_job(repo))).status_code == 403, role
        assert (await c.post("/runtime/jobs", json=_tests_job(repo))).status_code in (401, 403)
        ids = []
        for role in ("owner", "admin", "manager", "reviewer"):
            r = await c.post("/runtime/jobs", headers=_bearer(users[role]), json=_tests_job(repo))
            assert r.status_code == 201, (role, r.text)
            ids.append(r.json()["id"])
        body = r.json()
        assert body["state"] == "queued" and body["target_authorized"] is False and body["secret_names"] == []
        assert body["egress_allowlist"] == ["files.pythonhosted.org", "pypi.org"]
        assert body["limits"] == {"vcpus": 2, "memory_mb": 4096, "disk_mb": 10240, "wall_clock_seconds": 900}
        assert body["events"][0]["event"] == "requested"
        for role in ("developer", "viewer"):
            assert (await c.get(f"/runtime/jobs/{ids[0]}", headers=_bearer(users[role]))).status_code == 200
        assert (await c.get(f"/runtime/jobs/{ids[0]}", headers=_bearer(users["client"]))).status_code == 403
        listed = (await c.get(f"/runtime/jobs?repo_id={repo.id}", headers=_bearer(users["viewer"]))).json()
        assert {j["id"] for j in listed} == set(ids)
    audit = (await db.execute(text("select count(*) from audit_log_entries where action='runtime.job_requested' "
                                   "and workspace_id=:w"), {"w": repo.workspace_id})).scalar()
    assert audit == 4


async def test_tenants_cannot_see_request_or_cancel_each_others_jobs(db, setup, repo, runner):
    users, _ = setup
    out = users["outsider"]
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
        target = await _target(c, users["admin"])
        assert (await c.get(f"/runtime/jobs/{job['id']}", headers=_bearer(out))).status_code in (403, 404)
        assert (await c.post(f"/runtime/jobs/{job['id']}/cancel", headers=_bearer(out))).status_code in (403, 404)
        assert (await c.post("/runtime/jobs", headers=_bearer(out), json=_tests_job(repo))).status_code in (403, 404)
        assert (await c.get("/runtime/jobs", headers=_bearer(out))).json() == []
        assert (await c.get("/runtime/targets", headers=_bearer(out))).json() == []
        assert (await c.delete(f"/runtime/targets/{target['id']}", headers=_bearer(out))).status_code in (403, 404)
        # Another workspace's confirmed target can't be borrowed for my job.
        other_repo_job = _http_job(repo, target_id=target["id"])
        assert (await c.post("/runtime/jobs", headers=_bearer(out), json=other_repo_job)).status_code in (403, 404)
    assert (await _job(job["id"])).state == "queued"


async def test_project_must_belong_to_the_same_repo_and_workspace(db, setup, repo, other_workspace, runner):
    users, project = setup
    from app.db.models import Repo

    other_repo = Repo(workspace_id=other_workspace.id, github_repo_id=unique_int(), full_name="o/r")
    db.add(other_repo)
    await db.flush()
    foreign = AssuranceProject(workspace_id=other_workspace.id, repo_id=other_repo.id, name="theirs")
    db.add(foreign)
    await db.commit()
    hdr = _bearer(users["admin"])
    async with _client() as c:
        assert (await c.post("/runtime/jobs", headers=hdr, json=_tests_job(repo, project_id=str(project.id)))).status_code == 201
        assert (await c.post("/runtime/jobs", headers=hdr, json=_tests_job(repo, project_id=str(foreign.id)))).status_code in (403, 404)


# ================================================================== API: targets and refusals
async def test_only_admins_confirm_targets_and_ssrf_targets_are_refused(db, setup, runner, monkeypatch):
    users, _ = setup
    body = {"label": "Staging", "base_url": "https://staging.example.com", "confirm_test_environment": True}
    async with _client() as c:
        for role in ("manager", "reviewer", "developer", "viewer"):
            assert (await c.post("/runtime/targets", headers=_bearer(users[role]), json=body)).status_code == 403, role
        hdr = _bearer(users["admin"])
        assert (await c.post("/runtime/targets", headers=hdr, json={**body, "confirm_test_environment": False})).status_code == 422
        for bad in ("http://localhost:8000", "https://10.0.0.5", "https://169.254.169.254/latest", "file:///etc/passwd",
                    "https://metadata.google.internal"):
            assert (await c.post("/runtime/targets", headers=hdr, json={**body, "base_url": bad})).status_code == 422, bad
        monkeypatch.setattr(router_mod, "_resolve_host", lambda host, port: ["10.1.2.3"])  # DNS rebinding to private
        assert (await c.post("/runtime/targets", headers=hdr, json=body)).status_code == 422
        monkeypatch.setattr(router_mod, "_resolve_host", lambda host, port: ["93.184.216.34"])
        t = await _target(c, users["owner"])
        assert t["base_url"] == "https://staging.example.com" and t["revoked_at"] is None
        assert [x["id"] for x in (await c.get("/runtime/targets", headers=_bearer(users["viewer"]))).json()] == [t["id"]]


async def test_unauthorized_targets_and_unsafe_checks_are_refused(db, setup, repo, runner):
    users, _ = setup
    hdr = _bearer(users["reviewer"])
    async with _client() as c:
        target = await _target(c, users["admin"])
        # 1. HTTP/browser without confirming a test environment
        assert (await c.post("/runtime/jobs", headers=hdr, json={**_http_job(repo), "confirm_test_environment": False})).status_code == 422
        # 2. raw URLs are not accepted at all — only confirmed target ids
        r = await c.post("/runtime/jobs", headers=hdr, json={**_http_job(repo), "target_url": "https://prod.example.com"})
        assert r.status_code == 422
        # 3. state-changing request to an external target
        unsafe = _http_job(repo, target_id=target["id"], checks=[
            {"criterion_index": 0, "method": "DELETE", "path": "/api/users/1", "expect_status": 403}])
        assert (await c.post("/runtime/jobs", headers=hdr, json=unsafe)).status_code == 422
        # 4. revoked target
        assert (await c.delete(f"/runtime/targets/{target['id']}", headers=_bearer(users["admin"]))).status_code == 200
        assert (await c.post("/runtime/jobs", headers=hdr, json=_http_job(repo, target_id=target["id"]))).status_code == 422
        # 5. shape errors
        assert (await c.post("/runtime/jobs", headers=hdr, json=_tests_job(repo, target_id=target["id"]))).status_code == 422
        assert (await c.post("/runtime/jobs", headers=hdr, json={**_http_job(repo), "http_checks": []})).status_code == 422
        assert (await c.post("/runtime/jobs", headers=hdr, json=_http_job(repo, checks=[
            {"method": "GET", "path": "//evil.example.com/x", "expect_status": 200}]))).status_code == 422


async def test_limits_registries_commit_and_concurrency_are_enforced(db, setup, repo, runner):
    users, _ = setup
    hdr = _bearer(users["admin"])
    async with _client() as c:
        for bad in ({"limits": {"vcpus": 64}}, {"limits": {"wall_clock_seconds": 10}}, {"limits": {"gpus": 1}},
                    {"registries": ["evil.example.com"]}, {"commit_sha": "main"}, {"commit_sha": "abc123"},
                    {"test_command": ["pytest", "bad\narg"]}, {"services": ["mongodb"]}):
            assert (await c.post("/runtime/jobs", headers=hdr, json={**_tests_job(repo), **bad})).status_code == 422, bad
        ok = await c.post("/runtime/jobs", headers=hdr, json=_tests_job(repo, limits={"vcpus": 4, "wall_clock_seconds": 2700},
                                                                         test_command=["pytest", "-q"]))
        assert ok.status_code == 201 and ok.json()["limits"]["vcpus"] == 4
        for _ in range(router_mod.MAX_ACTIVE_JOBS_PER_WORKSPACE - 1):
            assert (await c.post("/runtime/jobs", headers=hdr, json=_tests_job(repo))).status_code == 201
        assert (await c.post("/runtime/jobs", headers=hdr, json=_tests_job(repo))).status_code == 429


# ================================================================== cancellation
async def test_cancel_queued_job_is_immediate_and_orchestrator_then_does_nothing(db, setup, repo, runner):
    users, _ = setup
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
        assert (await c.post(f"/runtime/jobs/{job['id']}/cancel", headers=_bearer(users["developer"]))).status_code == 403
        r = await c.post(f"/runtime/jobs/{job['id']}/cancel", headers=_bearer(users["reviewer"]))
        assert r.status_code == 200 and r.json()["state"] == "cancelled" and r.json()["cleanup_status"] == "not_needed"
        assert (await c.post(f"/runtime/jobs/{job['id']}/cancel", headers=_bearer(users["reviewer"]))).status_code == 409
    assert await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore()) == "cancelled"
    assert runner.submitted == []


async def test_cancel_while_running_stops_on_the_fleet_and_tears_down(db, setup, repo, runner):
    users, _ = setup
    runner.reset(FakeScenario(statuses=["running"] * 50))
    clock = Clock()
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()

        async def cancel():
            r = await c.post(f"/runtime/jobs/{job['id']}/cancel", headers=_bearer(users["manager"]))
            assert r.status_code == 200 and r.json()["state"] == "cancelling"

        clock.hooks[3] = cancel
        final = await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                                  sleep=clock.sleep, clock=clock)
    assert final == "cancelled"
    j = await _job(job["id"])
    assert j.state == "cancelled" and j.cleanup_status == "confirmed" and j.cancel_requested_at is not None
    assert runner.cancelled == [job["id"]] and runner.torn_down == [job["id"]] and runner.live_secret_count() == 0
    states = [(f, t) for e, f, t in await _events(job["id"]) if e == "state_changed"]
    assert states == [("queued", "dispatched"), ("dispatched", "running"), ("running", "cancelling"),
                      ("cancelling", "cancelled")]


# ================================================================== full runs
async def test_tests_job_runs_on_fake_runner_and_yields_executed_test_evidence(db, setup, repo, runner):
    users, _ = setup
    log = FakeArtifact("execution.log", "execution_log", b"$ git checkout\n$ pip install\n$ pytest\n", "text/plain")
    junit = FakeArtifact("reports/junit.xml", "junit", JUNIT, "application/xml")
    runner.reset(FakeScenario(statuses=["queued", "running", "running", "completed"], artifacts=[junit, log],
                              events=[RunnerEvent(1, "egress_denied", {"host": "evil.example.com"})]))
    store, clock = MemoryArtifactStore(), Clock()
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
        final = await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=store,
                                  sleep=clock.sleep, clock=clock)
        out = (await c.get(f"/runtime/jobs/{job['id']}", headers=_bearer(users["viewer"]))).json()
    assert final == "completed" and out["state"] == "completed" and out["cleanup_status"] == "confirmed"
    # the fleet got the spec and the per-job secret, but the secret value is stored nowhere
    spec = runner.submitted[0]
    assert spec["repo"] == {"full_name": repo.full_name, "commit_sha": SHA} and spec["services"] == ["postgres"]
    assert spec["egress_allowlist"] == ["files.pythonhosted.org", "pypi.org"]
    assert runner.received_secret_names == [["REPO_CHECKOUT_TOKEN"]] and runner.live_secret_count() == 0
    assert out["secret_names"] == ["REPO_CHECKOUT_TOKEN"]
    dumped = (await db.execute(text("select row_to_json(j)::text from runtime_jobs j where id=:i"), {"i": job["id"]})).scalar()
    events_dump = (await db.execute(text("select string_agg(detail_json::text, ' ') from runtime_job_events "
                                         "where job_id=:i"), {"i": job["id"]})).scalar()
    assert "ghs_test_only_token" not in dumped + events_dump and "ghs_test_only_token" not in str(spec)
    # artifacts stored by sha256, evidence parsed
    shas = {junit.sha256, log.sha256}
    assert set(out["artifact_hashes"]) == shas == {a["sha256"] for a in out["artifacts"]}
    assert {k.rsplit("/", 1)[-1] for k in store.blobs} == shas
    outcomes = {t["name"]: t["outcome"] for t in out["test_results"]}
    assert outcomes == {"test_apply_coupon": "passed", "test_expired_coupon_rejected": "failed",
                        "test_slow": "skipped", "test_login": "error"}
    assert all(t["artifact"] == junit.sha256 for t in out["test_results"]) and out["observations"] == []
    names = [e["event"] for e in out["events"]]
    assert "egress_denied" in names and "teardown_confirmed" in names
    assert [e["to_state"] for e in out["events"] if e["event"] == "state_changed"] == ["dispatched", "running", "completed"]


async def test_http_job_against_confirmed_target_yields_authorized_runtime_observations(db, setup, repo, runner):
    users, _ = setup
    h = har(("GET", "https://staging.example.com/health", 200, "ok"),
            ("GET", "https://staging.example.com/api/admin", 200, "<h1>admin</h1>"))
    runner.reset(FakeScenario(artifacts=[FakeArtifact("network.har", "har", h, "application/json")]))
    async with _client() as c:
        target = await _target(c, users["admin"])
        job = (await c.post("/runtime/jobs", headers=_bearer(users["reviewer"]),
                            json=_http_job(repo, target_id=target["id"], registries=[]))).json()
        assert job["target_authorized"] is True and job["egress_allowlist"] == ["staging.example.com"]
        clock = Clock()
        assert await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                                 sleep=clock.sleep, clock=clock) == "completed"
        obs = (await c.get(f"/runtime/jobs/{job['id']}", headers=_bearer(users["viewer"]))).json()["observations"]
    sha = hashlib.sha256(h).hexdigest()
    assert obs == [
        {"requirement_id": None, "criterion_index": 0, "result": "pass", "method": "http_probe GET /health",
         "target": "https://staging.example.com/health", "authorized": True, "artifact": sha,
         "detail": "HTTP 200 as expected."},
        {"requirement_id": None, "criterion_index": 1, "result": "fail", "method": "http_probe GET /api/admin",
         "target": "https://staging.example.com/api/admin", "authorized": True, "artifact": sha,
         "detail": "expected HTTP 403, got 200."},
    ]
    assert counts_as_passing(obs[0]) and not counts_as_passing(obs[1])
    assert runner.submitted[0]["target"] == {"kind": "http", "url": "https://staging.example.com"}


async def test_browser_job_in_sandbox_yields_playwright_observations_with_screenshots(db, setup, repo, runner):
    users, _ = setup
    shot = FakeArtifact("test-results/vs-check-0/screenshot.png", "screenshot", b"\x89PNG...", "image/png")
    report = FakeArtifact("playwright-report.json", "playwright_report", playwright_report([
        ("vs-check-0", "expected", [{"name": "screenshot", "contentType": "image/png",
                                     "path": "test-results/vs-check-0/screenshot.png"}]),
        ("vs-check-1", "unexpected", [])]), "application/json")
    runner.reset(FakeScenario(artifacts=[report, shot]))
    body = {"repo_id": str(repo.id), "commit_sha": SHA, "target_kind": "browser", "confirm_test_environment": True,
            "registries": ["npm"], "browser_checks": [{"criterion_index": 0, "path": "/coupons", "expect_text": "Apply"},
                                                      {"criterion_index": 1, "path": "/checkout"}]}
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=body)).json()
        clock = Clock()
        await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                          sleep=clock.sleep, clock=clock)
        out = (await c.get(f"/runtime/jobs/{job['id']}", headers=_bearer(users["admin"]))).json()
    assert [o["result"] for o in out["observations"]] == ["pass", "fail"]
    assert out["observations"][0]["artifact"] == shot.sha256
    assert out["observations"][0]["target"] == f"sandbox://{job['id']}/coupons"
    assert runner.submitted[0]["browser_checks"][1]["title"] == "vs-check-1"


async def test_tampered_artifact_is_rejected_and_cannot_support_a_pass(db, setup, repo, runner):
    users, _ = setup
    h = har(("GET", "https://sandbox/health", 200, "ok"))
    art = FakeArtifact("network.har", "har", h, "application/json")
    runner.reset(FakeScenario(artifacts=[art], tampered={art.sha256}))
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_http_job(repo, checks=[
            {"criterion_index": 0, "method": "GET", "path": "/health", "expect_status": 200}]))).json()
        clock = Clock()
        await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                          sleep=clock.sleep, clock=clock)
        out = (await c.get(f"/runtime/jobs/{job['id']}", headers=_bearer(users["admin"]))).json()
    assert out["artifacts"] == [] and out["artifact_hashes"] == []
    assert out["observations"][0]["result"] == "blocked" and not counts_as_passing(out["observations"][0])
    problems = [e["detail"]["problem"] for e in out["events"] if e["event"] == "evidence_problem"]
    assert any("sha256 or size does not match" in p for p in problems)


# ================================================================== failure, timeout, cleanup
async def test_submit_failure_fails_the_job_without_leaking_secrets(db, setup, repo, runner):
    users, _ = setup
    runner.reset(FakeScenario(submit_error="fleet at capacity"))
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
    assert await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore()) == "failed"
    j = await _job(job["id"])
    # The fleet may have created the VM before the error: it is torn down by the id the API chose.
    assert j.state == "failed" and "fleet at capacity" in j.failure_reason and j.cleanup_status == "confirmed"
    assert runner.torn_down == [job["id"]] and j.runner_job_ref == job["id"] and runner.live_secret_count() == 0


async def test_runner_failure_keeps_partial_evidence_and_always_tears_down(db, setup, repo, runner):
    users, _ = setup
    log = FakeArtifact("execution.log", "execution_log", b"npm ERR! install failed", "text/plain")
    junit = FakeArtifact("junit.xml", "junit", JUNIT, "application/xml")
    runner.reset(FakeScenario(statuses=["running", "failed"], reason="install step exited 1", artifacts=[junit, log]))
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
        clock = Clock()
        assert await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                                 sleep=clock.sleep, clock=clock) == "failed"
    j = await _job(job["id"])
    assert j.failure_reason == "install step exited 1" and j.cleanup_status == "confirmed" and len(j.test_results_json) == 4
    assert runner.torn_down == [job["id"]]


async def test_failed_http_job_blocks_checks_with_the_execution_log(db, setup, repo, runner):
    users, _ = setup
    log = FakeArtifact("execution.log", "execution_log", b"app failed to start", "text/plain")
    runner.reset(FakeScenario(statuses=["failed"], reason="app did not start", artifacts=[log]))
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_http_job(repo))).json()
        clock = Clock()
        await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                          sleep=clock.sleep, clock=clock)
    obs = (await _job(job["id"])).observations_json
    assert [o["result"] for o in obs] == ["blocked", "blocked"] and all(o["artifact"] == log.sha256 for o in obs)
    assert "app did not start" in obs[0]["detail"]


async def test_wall_clock_limit_times_out_cancels_and_cleans_up(db, setup, repo, runner):
    users, _ = setup
    runner.reset(FakeScenario(statuses=["running"]))
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]),
                            json=_tests_job(repo, limits={"wall_clock_seconds": 30}))).json()
    clock = Clock()
    final = await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                              sleep=clock.sleep, clock=clock, poll_seconds=10)
    j = await _job(job["id"])
    assert final == "timed_out" and j.state == "timed_out" and "30s" in j.failure_reason
    assert runner.cancelled == [job["id"]] and runner.torn_down == [job["id"]] and j.cleanup_status == "confirmed"
    assert clock.sleeps <= (30 + 120) // 10 + 1


async def test_unreachable_runner_fails_the_job_and_still_tears_down(db, setup, repo, runner):
    users, _ = setup
    runner.reset(FakeScenario(status_error="connection reset"))
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
    clock = Clock()
    assert await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                             sleep=clock.sleep, clock=clock) == "failed"
    j = await _job(job["id"])
    assert "unreachable" in j.failure_reason and runner.torn_down == [job["id"]]
    assert sum(1 for e, *_ in await _events(job["id"]) if e == "status_error") == 5


async def test_failed_teardown_is_recorded_and_retried_by_the_reaper(db, setup, repo, runner):
    users, _ = setup
    runner.reset(FakeScenario(teardown_failures=4))  # 3 tries in the worker fail, the reaper's 1st try fails, 2nd works
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
    clock = Clock()
    assert await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                             sleep=clock.sleep, clock=clock) == "completed"
    j = await _job(job["id"])
    assert j.cleanup_status == "failed" and j.cleanup_attempts == 3 and runner.live_secret_count() == 1
    assert await reap_runtime_jobs(driver=runner, clock=clock) >= 1
    j = await _job(job["id"])
    assert j.cleanup_status == "confirmed" and j.cleaned_up_at is not None and runner.live_secret_count() == 0
    events = [e for e, *_ in await _events(job["id"])]
    assert events.count("teardown_failed") == 1 and events.count("teardown_confirmed") == 1


async def test_unconfirmed_secret_destruction_counts_as_failed_cleanup(db, setup, repo, runner):
    users, _ = setup
    runner.reset(FakeScenario(secrets_destroyed=False))
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
    clock = Clock()
    await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                      sleep=clock.sleep, clock=clock)
    assert (await _job(job["id"])).cleanup_status == "failed"


async def test_reaper_finishes_jobs_a_crashed_worker_abandoned(db, setup, repo, runner):
    users, _ = setup
    runner.reset(FakeScenario(statuses=["running"]))
    async with _client() as c:
        abandoned = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_http_job(repo))).json()
        stale = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
    handle = await runner.submit({"job_id": abandoned["id"]}, {"REPO_CHECKOUT_TOKEN": "x"})
    past = datetime.now(UTC) - timedelta(hours=2)
    async with AsyncSessionLocal() as s:
        j = await s.get(RuntimeJob, abandoned["id"])
        S.transition(s, j, S.DISPATCHED, actor="test")
        S.transition(s, j, S.RUNNING, actor="test")
        j.runner_job_ref, j.cleanup_status, j.deadline_at = handle.ref, "pending", past
        await s.execute(text("update runtime_jobs set created_at=:t where id=:i"), {"t": past, "i": stale["id"]})
        await s.commit()
    assert await reap_runtime_jobs(driver=runner) >= 2
    a, q = await _job(abandoned["id"]), await _job(stale["id"])
    assert a.state == "timed_out" and a.cleanup_status == "confirmed" and runner.cancelled == [handle.ref]
    assert [o["result"] for o in a.observations_json] == ["blocked", "blocked"]
    assert q.state == "failed" and q.failure_reason == "Never dispatched to the runner."
    assert runner.live_secret_count() == 0


async def test_orchestrator_refuses_a_target_revoked_after_the_request(db, setup, repo, runner):
    users, _ = setup
    async with _client() as c:
        target = await _target(c, users["admin"])
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]),
                            json=_http_job(repo, target_id=target["id"]))).json()
        await c.delete(f"/runtime/targets/{target['id']}", headers=_bearer(users["admin"]))
    assert await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore()) == "failed"
    assert "revoked" in (await _job(job["id"])).failure_reason and runner.submitted == []


async def test_orchestrator_blocks_when_no_runner_is_configured(db, setup, repo, runner, monkeypatch):
    users, _ = setup
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
    monkeypatch.setattr(get_settings(), "runtime_runner_driver", "disabled")
    assert await execute_job(job["id"], secret_provider=_secrets, store=MemoryArtifactStore()) == "failed"
    assert (await _job(job["id"])).failure_reason.startswith("Blocked: No isolated runner")


async def test_execution_log_is_append_only_and_erased_with_the_workspace(db, setup, repo, runner):
    users, _ = setup
    ws_id = repo.workspace_id
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
    with pytest.raises(DBAPIError):
        await db.execute(text("update runtime_job_events set event='rewritten' where job_id=:i"), {"i": job["id"]})
    await db.rollback()
    store = MemoryArtifactStore()
    runner.reset(FakeScenario(artifacts=[FakeArtifact("junit.xml", "junit", JUNIT)]))
    clock = Clock()
    await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=store, sleep=clock.sleep, clock=clock)
    assert len(store.blobs) == 1
    from app.runtime_runner import artifacts as artifacts_mod
    from app.workers.retention import erase_workspace_data

    artifacts_mod.set_artifact_store(store)
    try:
        async with AsyncSessionLocal() as s:
            await erase_workspace_data(s, workspace_id=ws_id, actor="test")
    finally:
        artifacts_mod.set_artifact_store(None)
    assert store.blobs == {}
    for table in (RuntimeJob, RuntimeJobArtifact, RuntimeJobEvent):
        n = (await db.execute(select(table).where(table.workspace_id == ws_id))).first()
        assert n is None, table.__tablename__


# ================================================================== evidence links (requirement, criterion)
async def test_checks_link_to_a_real_requirement_and_criterion_and_the_fleet_never_sees_the_link(
        db, setup, repo, runner):
    from app.db.models import ProjectRequirement
    users, project = setup
    other = AssuranceProject(workspace_id=project.workspace_id, repo_id=repo.id, name="Other project")
    db.add(other)
    await db.flush()
    with_criteria = ProjectRequirement(project_id=project.id, key="REQ-1", title="Admin is protected",
                                       acceptance_criteria=["Anonymous users get 403 from /api/admin"])
    without = ProjectRequirement(project_id=project.id, key="REQ-2", title="Health check")
    elsewhere = ProjectRequirement(project_id=other.id, key="REQ-1", title="Elsewhere")
    db.add_all([with_criteria, without, elsewhere])
    await db.commit()

    def check(req, ci):
        return {"requirement_id": str(req.id), "criterion_index": ci, "method": "GET", "path": "/api/admin",
                "expect_status": 403}

    h = har(("GET", "https://staging.example.com/api/admin", 403, "no"))
    runner.reset(FakeScenario(artifacts=[FakeArtifact("network.har", "har", h, "application/json")]))
    async with _client() as c:
        target = await _target(c, users["admin"])

        async def post(checks, **kw):
            return await c.post("/runtime/jobs", headers=_bearer(users["reviewer"]), json=_http_job(
                repo, target_id=target["id"], checks=checks, registries=[], **kw))

        assert (await post([check(with_criteria, 0)])).status_code == 422                  # no project_id
        pid = str(project.id)
        assert (await post([check(elsewhere, None)], project_id=pid)).status_code == 422   # other project
        assert (await post([check(with_criteria, 1)], project_id=pid)).status_code == 422  # no criterion 1
        r = await post([check(without, 0)], project_id=pid)                                # criteria unwritten
        assert r.status_code == 422 and "whole requirement" in r.text
        job = (await post([check(with_criteria, 0), check(without, None)], project_id=pid)).json()
        clock = Clock()
        assert await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                                 sleep=clock.sleep, clock=clock) == "completed"
        obs = (await c.get(f"/runtime/jobs/{job['id']}", headers=_bearer(users["viewer"]))).json()["observations"]
    assert [(o["requirement_id"], o["criterion_index"], o["result"]) for o in obs] == [
        (str(with_criteria.id), 0, "pass"), (str(without.id), None, "pass")]
    sent = runner.submitted[0]["http_checks"]
    assert sent and all("requirement_id" not in c and "criterion_index" not in c for c in sent)


# --- attacks on the control plane (Phase 4) -------------------------------------------------------------------------
async def test_a_lost_submit_reply_still_tears_down_the_vm_and_its_secrets(db, setup, repo, runner):
    """The fleet created the VM (holding the checkout token) but its reply never arrived: the job must still be
    addressable and torn down, not marked 'nothing to clean up'."""
    users, _ = setup
    runner.reset(FakeScenario(submit_error="read timeout", submit_lost_reply=True))
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
    assert await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore()) == "failed"
    j = await _job(job["id"])
    assert j.runner_job_ref == job["id"] and j.cleanup_status == "confirmed"
    assert runner.torn_down == [job["id"]] and runner.live_secret_count() == 0
    async with AsyncSessionLocal() as s:
        events = [e.event for e in (await s.execute(
            select(RuntimeJobEvent).where(RuntimeJobEvent.job_id == j.id))).scalars()]
    assert "dispatch_outcome_unknown" in events


async def test_a_lost_submit_reply_with_a_failing_teardown_is_left_for_the_reaper(db, setup, repo, runner):
    users, _ = setup
    runner.reset(FakeScenario(submit_error="read timeout", submit_lost_reply=True, teardown_failures=3))
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
    await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore())
    j = await _job(job["id"])
    assert j.cleanup_status == "failed" and j.runner_job_ref == job["id"] and runner.live_secret_count() == 1
    assert await reap_runtime_jobs(driver=runner) >= 1
    j = await _job(job["id"])
    assert j.cleanup_status == "confirmed" and runner.live_secret_count() == 0


async def test_a_failing_secret_provider_sends_nothing_to_the_fleet(db, setup, repo, runner):
    users, _ = setup

    async def broken(job, repo, workspace):
        raise RuntimeError("GitHub down")
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
    assert await execute_job(job["id"], driver=runner, secret_provider=broken, store=MemoryArtifactStore()) == "failed"
    j = await _job(job["id"])
    assert j.cleanup_status == "not_needed" and j.runner_job_ref is None and runner.submitted == []


async def test_runner_events_are_capped_size_limited_and_redacted(db, setup, repo, runner):
    """A misbehaving fleet cannot flood the audit log or plant a token in it."""
    from app.runtime_runner.orchestrator import MAX_EVENT_DETAIL_BYTES, MAX_RUNNER_EVENTS

    users, _ = setup
    token = "ghs_" + "A" * 36
    events = [RunnerEvent(seq=i, event="step", detail={"blob": "x" * 50_000, "note": f"token {token}"})
              for i in range(1, MAX_RUNNER_EVENTS + 300)]
    runner.reset(FakeScenario(statuses=["running", "running", "completed"], events=events,
                              reason=f"clone failed with {token}"))
    async with _client() as c:
        job = (await c.post("/runtime/jobs", headers=_bearer(users["admin"]), json=_tests_job(repo))).json()
        clock = Clock()
        await execute_job(job["id"], driver=runner, secret_provider=_secrets, store=MemoryArtifactStore(),
                          sleep=clock.sleep, clock=clock)
    j = await _job(job["id"])
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(select(RuntimeJobEvent).where(RuntimeJobEvent.job_id == j.id))).scalars().all()
    from_runner = [r for r in rows if r.actor == "runner"]
    import json as _json
    assert len(from_runner) <= MAX_RUNNER_EVENTS
    assert any(r.event == "runner_events_capped" for r in rows)
    assert all(len(_json.dumps(r.detail_json)) <= MAX_EVENT_DETAIL_BYTES + 200 for r in from_runner)
    assert token not in _json.dumps([r.detail_json for r in rows]) and token not in (j.failure_reason or "")
