"""Isolated runtime runner (ADR-0009): pure units.

State machine, limits, egress allowlists, evidence parsing, the remote
driver's signed channel, and a guard that nothing in the runner package can
execute code on this host.
"""
import ast
import hashlib
import json
import pathlib

import httpx
import pytest

from app.runtime_runner import states as S
from app.runtime_runner.driver import RunnerError, RunnerHandle, RunnerNotConfigured, get_driver
from app.runtime_runner.egress import EgressError, egress_allowlist
from app.runtime_runner.evidence import (
    EvidenceError,
    StoredArtifact,
    build_evidence,
    counts_as_passing,
    parse_junit,
    parse_playwright_report,
)
from app.runtime_runner.limits import DEFAULT_LIMITS, MAX_LIMITS, LimitError, resolve_limits
from app.runtime_runner.remote import RemoteRunnerDriver, response_method, sign, validate_runner_url

# ------------------------------------------------------------------ fixtures used across files
JUNIT = b"""<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" tests="4">
  <testcase classname="tests.test_coupons" name="test_apply_coupon" file="tests/test_coupons.py"/>
  <testcase classname="tests.test_coupons" name="test_expired_coupon_rejected" file="tests/test_coupons.py">
    <failure message="assert 200 == 400">trace</failure></testcase>
  <testcase classname="tests.test_coupons" name="test_slow" file="tests/test_coupons.py"><skipped/></testcase>
  <testcase classname="tests.test_auth" name="test_login"><error message="boom"/></testcase>
</testsuite></testsuites>"""


def har(*entries: tuple[str, str, int, str]) -> bytes:
    return json.dumps({"log": {"entries": [
        {"request": {"method": m, "url": u}, "response": {"status": st, "content": {"text": body}}}
        for m, u, st, body in entries]}}).encode()


def playwright_report(specs: list[tuple[str, str, list[dict]]]) -> bytes:
    return json.dumps({"suites": [{"title": "vs", "specs": [
        {"title": title, "tests": [{"status": status, "results": [{"status": "passed", "attachments": atts}]}]}
        for title, status, atts in specs]}]}).encode()


# ------------------------------------------------------------------ state machine
def test_state_machine_allows_only_documented_transitions():
    assert S.can_transition(S.QUEUED, S.DISPATCHED)
    assert S.can_transition(S.QUEUED, S.CANCELLED)
    assert S.can_transition(S.RUNNING, S.CANCELLING)
    assert S.can_transition(S.CANCELLING, S.CANCELLED)
    assert not S.can_transition(S.QUEUED, S.RUNNING)          # must be dispatched first
    assert not S.can_transition(S.QUEUED, S.COMPLETED)
    assert not S.can_transition(S.RUNNING, S.CANCELLED)       # cancellation goes through cancelling (teardown)
    assert not S.can_transition(S.CANCELLING, S.COMPLETED)    # a requested cancel can't end as success
    for terminal in S.TERMINAL:
        assert all(not S.can_transition(terminal, to) for to in S.STATES)
    assert set(S.TRANSITIONS) == set(S.STATES)


def test_transition_refuses_illegal_moves_and_logs_legal_ones():
    class _Db:
        def __init__(self):
            self.added: list = []

        def add(self, row):
            self.added.append(row)

    class _Job:
        id = workspace_id = None
        state = S.QUEUED
        dispatched_at = started_at = finished_at = failure_reason = None

    db, job = _Db(), _Job()
    with pytest.raises(S.IllegalTransition):
        S.transition(db, job, S.COMPLETED, actor="t")
    assert job.state == S.QUEUED and db.added == []
    S.transition(db, job, S.DISPATCHED, actor="t")
    S.transition(db, job, S.FAILED, actor="t", reason="install failed")
    assert job.state == S.FAILED and job.failure_reason == "install failed" and job.finished_at is not None
    assert [(e.from_state, e.to_state) for e in db.added] == [(S.QUEUED, S.DISPATCHED), (S.DISPATCHED, S.FAILED)]


# ------------------------------------------------------------------ limits and egress
def test_limits_default_cap_and_refuse_unknown():
    assert resolve_limits(None) == DEFAULT_LIMITS
    assert resolve_limits({"vcpus": 1, "wall_clock_seconds": 60}).vcpus == 1
    assert resolve_limits(MAX_LIMITS.as_dict()) == MAX_LIMITS
    for bad in ({"vcpus": MAX_LIMITS.vcpus + 1}, {"memory_mb": 64}, {"wall_clock_seconds": 999_999},
                {"gpu": 1}, {"vcpus": True}, {"disk_mb": "10"}):
        with pytest.raises(LimitError):
            resolve_limits(bad)


def test_egress_is_registry_hosts_plus_confirmed_target_only():
    hosts = egress_allowlist(["pypi", "npm"], "https://staging.example.com/app")
    assert hosts == sorted({"pypi.org", "files.pythonhosted.org", "registry.npmjs.org", "staging.example.com"})
    assert egress_allowlist([]) == []
    with pytest.raises(EgressError):
        egress_allowlist(["evil.example.com"])


# ------------------------------------------------------------------ evidence
def test_junit_is_parsed_into_engine_test_results():
    results = parse_junit(JUNIT, artifact="a" * 64)
    by = {r["name"]: r for r in results}
    assert by["test_apply_coupon"]["outcome"] == "passed"
    assert by["test_apply_coupon"]["path"] == "tests/test_coupons.py"
    assert by["test_expired_coupon_rejected"]["outcome"] == "failed"
    assert by["test_slow"]["outcome"] == "skipped"
    assert by["test_login"]["outcome"] == "error" and by["test_login"]["path"] is None
    assert all(r["source"] == "verisprint_runner" and r["artifact"] == "a" * 64 for r in results)


@pytest.mark.parametrize("payload", [
    b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><testsuite><testcase name="&a;"/></testsuite>',
    b'<!DOCTYPE x SYSTEM "file:///etc/passwd"><testsuite/>',
    b"<testsuite><testcase name='x'></testsuite",
])
def test_junit_refuses_dtds_entities_and_broken_xml(payload):
    with pytest.raises(EvidenceError):
        parse_junit(payload)


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-32"])
@pytest.mark.parametrize("doc", [
    '<?xml version="1.0" encoding="{e}"?><!DOCTYPE x [<!ENTITY a "aaaa">]><testsuite><testcase name="&a;"/></testsuite>',
    '<?xml version="1.0" encoding="{e}"?><!DOCTYPE x SYSTEM "file:///etc/passwd"><testsuite/>',
])
def test_junit_refuses_dtds_in_any_encoding(doc, encoding):
    """A byte search for `<!DOCTYPE` misses the same declaration in UTF-16/32; the parser itself must refuse it."""
    data = doc.format(e=encoding.upper().replace("-LE", "")).encode(encoding)
    assert b"<!DOCTYPE" not in data           # the byte check alone cannot see it
    with pytest.raises(EvidenceError):
        parse_junit(data)


def test_junit_in_utf16_without_a_dtd_is_still_read():
    data = '<?xml version="1.0" encoding="UTF-16"?><testsuite><testcase name="t" file="a.py"/></testsuite>'
    assert [r["name"] for r in parse_junit(data.encode("utf-16"))] == ["t"]


def test_http_pass_fail_is_computed_from_the_har_not_the_runner():
    h = har(("GET", "https://staging.example.com/health", 200, "ok"),
            ("GET", "https://staging.example.com/api/admin", 200, "secret admin page"),
            ("GET", "https://evil.example.com/api/coupons", 200, "ok"))
    sha = hashlib.sha256(h).hexdigest()
    spec = {"http_checks": [
        {"criterion_index": 0, "method": "GET", "path": "/health", "expect_status": 200, "expect_body_contains": "ok"},
        {"criterion_index": 1, "method": "GET", "path": "/api/admin", "expect_status": 403},
        {"criterion_index": 2, "method": "GET", "path": "/api/coupons", "expect_status": 200},  # wrong host only
    ]}
    tests, obs, problems = build_evidence(
        job_id="j1", target_kind="http", spec=spec, target_url="https://staging.example.com", authorized=True,
        artifacts=[StoredArtifact("network.har", "har", sha, h)], final_state="completed", reason=None)
    assert problems == [] and tests == []
    assert [o["result"] for o in obs] == ["pass", "fail", "blocked"]
    assert obs[0] == {"requirement_id": None, "criterion_index": 0, "result": "pass", "method": "http_probe GET /health",
                      "target": "https://staging.example.com/health", "authorized": True, "artifact": sha,
                      "detail": "HTTP 200 as expected with expected text."}
    assert "expected HTTP 403, got 200" in obs[1]["detail"]
    assert counts_as_passing(obs[0]) and not counts_as_passing(obs[1])
    assert not counts_as_passing({**obs[0], "authorized": False})
    assert not counts_as_passing({**obs[0], "artifact": None})


def test_browser_results_come_from_playwright_report_with_screenshot_hashes():
    shot = b"\x89PNG fake screenshot"
    shot_sha = hashlib.sha256(shot).hexdigest()
    report = playwright_report([
        ("vs-check-0", "expected", [{"name": "screenshot", "contentType": "image/png",
                                     "path": "/runner/out/test-results/vs-check-0/shot.png"}]),
        ("vs-check-1", "unexpected", []),
        ("vs-check-2", "flaky", []),
    ])
    rep_sha = hashlib.sha256(report).hexdigest()
    spec = {"browser_checks": [{"criterion_index": i, "path": f"/p{i}"} for i in range(4)]}
    _, obs, _ = build_evidence(
        job_id="j2", target_kind="browser", spec=spec, target_url=None, authorized=True,
        artifacts=[StoredArtifact("report.json", "playwright_report", rep_sha, report),
                   StoredArtifact("test-results/vs-check-0/shot.png", "screenshot", shot_sha, shot)],
        final_state="completed", reason=None)
    assert [o["result"] for o in obs] == ["pass", "fail", "fail", "blocked"]
    assert obs[0]["artifact"] == shot_sha and obs[0]["target"] == "sandbox://j2/p0" and counts_as_passing(obs[0])
    assert "flaky" in obs[2]["detail"]


def test_unfinished_job_turns_unconfirmed_checks_into_blocked_but_keeps_failures():
    h = har(("GET", "https://s.example.com/a", 500, ""), ("GET", "https://s.example.com/b", 200, ""))
    sha = hashlib.sha256(h).hexdigest()
    log = StoredArtifact("execution.log", "execution_log", "c" * 64, b"log")
    spec = {"http_checks": [{"criterion_index": 0, "method": "GET", "path": "/a", "expect_status": 200},
                            {"criterion_index": 1, "method": "GET", "path": "/b", "expect_status": 200}]}
    _, obs, _ = build_evidence(job_id="j", target_kind="http", spec=spec, target_url="https://s.example.com",
                               authorized=True, artifacts=[StoredArtifact("n.har", "har", sha, h), log],
                               final_state="timed_out", reason="wall clock")
    assert [o["result"] for o in obs] == ["fail", "blocked"]
    assert obs[1]["detail"].startswith("Job timed_out") and not counts_as_passing(obs[1])


def test_playwright_report_parser_rejects_garbage():
    with pytest.raises(EvidenceError):
        parse_playwright_report(b"not json")
    assert parse_playwright_report(b'{"suites": []}') == {}


# ------------------------------------------------------------------ remote driver
KEY = "k" * 48


class _Fleet:
    """A pretend control plane for httpx.MockTransport: verifies requests, signs responses."""

    def __init__(self, *, tamper: bool = False, unsigned: bool = False, wrong_nonce: bool = False):
        self.tamper, self.unsigned, self.wrong_nonce = tamper, unsigned, wrong_nonce
        self.requests: list[httpx.Request] = []
        self.artifact = b"<testsuite/>"

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        body = request.content
        ts, nonce = request.headers["X-VeriSprint-Timestamp"], request.headers["X-VeriSprint-Nonce"]
        assert request.headers["X-VeriSprint-Signature"] == sign(
            KEY.encode(), timestamp=ts, nonce=nonce, method=request.method, path=request.url.path, body=body)
        path = request.url.path
        if request.method == "POST" and path == "/v1/jobs":
            status, out = 202, json.dumps({"runner_job_id": "vm-123"}).encode()
        elif request.method == "GET" and path == "/v1/jobs/vm-123":
            status, out = 200, json.dumps({"state": "completed", "artifacts": [
                {"name": "junit.xml", "kind": "junit", "sha256": hashlib.sha256(self.artifact).hexdigest(),
                 "size_bytes": len(self.artifact), "content_type": "application/xml"}],
                "events": [{"seq": 1, "event": "egress_denied", "detail": {"host": "evil.example.com"}}]}).encode()
        elif path.startswith("/v1/jobs/vm-123/artifacts/"):
            status, out = 200, self.artifact
        elif request.method == "DELETE":
            status, out = 200, json.dumps({"destroyed": True, "secrets_destroyed": True}).encode()
        else:
            status, out = 202, b"{}"
        rts = ts
        rnonce = "0" * 32 if self.wrong_nonce else nonce
        sig = sign(KEY.encode(), timestamp=rts, nonce=rnonce, method=response_method(status), path=path, body=out)
        if self.tamper:
            out = out.replace(b"completed", b"failed!!!")
        headers = {"X-VeriSprint-Timestamp": rts, "X-VeriSprint-Nonce": rnonce}
        if not self.unsigned:
            headers["X-VeriSprint-Signature"] = sig
        return httpx.Response(status, content=out, headers=headers)


def _driver(fleet: _Fleet, **kw) -> RemoteRunnerDriver:
    return RemoteRunnerDriver("https://runner.fleet.example.net", KEY, api_base_url="https://api.verisprint.io",
                              transport=httpx.MockTransport(fleet), **kw)


async def test_remote_driver_signs_requests_and_verifies_responses():
    fleet = _Fleet()
    d = _driver(fleet)
    handle = await d.submit({"job_id": "vm-123"}, {"REPO_CHECKOUT_TOKEN": "ghs_x"})
    assert handle == RunnerHandle("vm-123")
    st = await d.status(handle)
    assert st.state == "completed" and st.artifacts[0].kind == "junit" and st.events[0].event == "egress_denied"
    assert await d.fetch_artifact(handle, st.artifacts[0].sha256) == fleet.artifact
    await d.cancel(handle)
    report = await d.teardown(handle)
    assert report.confirmed
    assert all(r.url.scheme == "https" for r in fleet.requests)
    await d.aclose()


@pytest.mark.parametrize("fleet", [_Fleet(tamper=True), _Fleet(unsigned=True), _Fleet(wrong_nonce=True)])
async def test_remote_driver_refuses_forged_or_replayed_responses(fleet):
    d = _driver(fleet)
    with pytest.raises(RunnerError):
        await d.status(RunnerHandle("vm-123"))
    await d.aclose()


async def test_remote_driver_refuses_stale_responses_and_bad_refs():
    fleet = _Fleet()
    clock = iter([1_000_000, 1_000_000 + 3600])  # request signed now, response checked an hour later
    d = _driver(fleet, clock=lambda: next(clock))
    with pytest.raises(RunnerError, match="clock skew"):
        await d.status(RunnerHandle("vm-123"))
    with pytest.raises(RunnerError):
        await _driver(_Fleet()).status(RunnerHandle("../../admin"))
    with pytest.raises(RunnerError):
        await _driver(_Fleet()).fetch_artifact(RunnerHandle("vm-123"), "not-a-sha")


@pytest.mark.parametrize("url", ["http://runner.example.net", "https://localhost:9000", "https://127.0.0.1",
                                 "https://[::1]:8443", "https://api.verisprint.io", "https://u:p@runner.example.net"])
def test_runner_url_must_be_https_and_not_the_api_host(url):
    with pytest.raises(RunnerNotConfigured):
        validate_runner_url(url, api_base_url="https://api.verisprint.io")


def test_remote_driver_needs_a_strong_key():
    with pytest.raises(RunnerNotConfigured):
        RemoteRunnerDriver("https://runner.fleet.example.net", "short")


def test_disabled_runner_is_refused_not_run_locally(monkeypatch):
    from app.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "runtime_runner_driver", "disabled")
    with pytest.raises(RunnerNotConfigured):
        get_driver(s)
    monkeypatch.setattr(s, "runtime_runner_driver", "fake")
    monkeypatch.setattr(s, "env", "production")
    with pytest.raises(RunnerNotConfigured):
        get_driver(s)


def test_production_settings_refuse_fake_runner_and_weak_remote_config():
    from app.config import Settings

    base = {"ENV": "production", "JWT_SECRET": "j" * 40, "SESSION_SECRET": "s" * 40, "GITHUB_WEBHOOK_SECRET": "w",
            "DATABASE_URL": "postgresql+asyncpg://u:p@db/x"}
    with pytest.raises(ValueError, match="RUNTIME_RUNNER_DRIVER"):
        Settings(**base, RUNTIME_RUNNER_DRIVER="fake")
    with pytest.raises(ValueError, match="mTLS"):
        Settings(**base, RUNTIME_RUNNER_DRIVER="remote", RUNTIME_RUNNER_HMAC_KEY="k" * 40)


# ------------------------------------------------------------------ no execution on this host
FORBIDDEN_MODULES = {"subprocess", "docker", "pty", "multiprocessing", "pexpect", "asyncio.subprocess"}
FORBIDDEN_CALLS = {"system", "popen", "spawnl", "spawnv", "execv", "execve", "execl", "fork", "create_subprocess_exec",
                   "create_subprocess_shell", "exec", "eval"}


def test_runner_package_cannot_execute_code_on_the_api_host():
    pkg = pathlib.Path(__file__).resolve().parents[1] / "app" / "runtime_runner"
    files = sorted(pkg.glob("*.py")) + [pkg.parent / "routers" / "runtime_jobs.py"]
    assert len(files) >= 9
    for f in files:
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                names = {node.module or ""} | {f"{node.module}.{a.name}" for a in node.names}
            else:
                names = set()
            assert not (names & FORBIDDEN_MODULES), f"{f.name} imports {names & FORBIDDEN_MODULES}"
            if isinstance(node, ast.Call):
                fn = node.func
                name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
                assert name not in FORBIDDEN_CALLS, f"{f.name}:{node.lineno} calls {name}()"


# --- attacks on the control plane (Phase 4) -------------------------------------------------------------------------
@pytest.mark.parametrize("url", ["https://2130706433", "https://127.1", "https://0x7f000001", "https://0177.0.0.1",
                                 "https://0", "https://[::ffff:7f00:1]", "https://API.verisprint.io.",
                                 "https://[::]"])
def test_disguised_loopback_and_api_host_urls_are_refused(url):
    with pytest.raises(RunnerNotConfigured):
        validate_runner_url(url, api_base_url="https://api.verisprint.io")


class _Lying(_Fleet):
    def __init__(self, status: dict | None = None, job_id: str = "j"):
        super().__init__()
        self.status_body, self.job_id = status, job_id

    def __call__(self, request):
        path = request.url.path
        if request.method == "POST" and path == "/v1/jobs":
            out = json.dumps({"runner_job_id": self.job_id}).encode()
            return self._signed(request, 202, out)
        if request.method == "GET" and self.status_body is not None:
            return self._signed(request, 200, json.dumps(self.status_body).encode())
        return super().__call__(request)

    def _signed(self, request, status, out):
        ts, nonce = request.headers["X-VeriSprint-Timestamp"], request.headers["X-VeriSprint-Nonce"]
        sig = sign(KEY.encode(), timestamp=ts, nonce=nonce, method=response_method(status), path=request.url.path,
                   body=out)
        return httpx.Response(status, content=out, headers={"X-VeriSprint-Timestamp": ts, "X-VeriSprint-Nonce": nonce,
                                                            "X-VeriSprint-Signature": sig})


async def test_the_fleet_must_use_the_job_id_the_api_chose():
    with pytest.raises(RunnerError, match="job id"):
        await _driver(_Lying(job_id="vm-other")).submit({"job_id": "j"}, {})
    assert await _driver(_Lying(job_id="j")).submit({"job_id": "j"}, {}) == RunnerHandle("j")


@pytest.mark.parametrize("body", [
    {"state": "running", "events": [{"seq": "abc", "event": "x"}]},
    {"state": "running", "events": [{"seq": True, "event": "x"}]},
    {"state": "completed", "artifacts": [{"sha256": "a" * 64, "size_bytes": True}]},
    {"state": "completed", "artifacts": [{"sha256": "a" * 64, "size_bytes": 10**12}]},
    {"state": "running", "events": "not-a-list"},
])
async def test_malformed_status_is_a_runner_error_not_a_crash(body):
    with pytest.raises(RunnerError):
        await _driver(_Lying(status=body)).status(RunnerHandle("vm-123"))
