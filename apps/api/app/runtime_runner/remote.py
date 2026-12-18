"""Driver for the isolated runner fleet's control plane (ADR-0009).

Every request is sent over HTTPS with a client certificate (mTLS) and an
HMAC-SHA256 signature over timestamp, nonce, method, path and body hash.
Every response must carry a signature over the same request nonce, so a
replayed, forged or tampered response is refused. This driver only moves
JSON and artifact bytes; it never runs anything locally.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import re
import secrets as _secrets
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import Settings
from app.runtime_runner.driver import (
    ARTIFACT_KINDS,
    RUNNER_STATES,
    ArtifactRef,
    RunnerError,
    RunnerEvent,
    RunnerHandle,
    RunnerNotConfigured,
    RunnerStatus,
    TeardownReport,
)

MAX_CLOCK_SKEW_SECONDS = 300
MAX_ARTIFACT_BYTES = 25 * 1024 * 1024
MAX_STATUS_BYTES = 2 * 1024 * 1024
MIN_KEY_BYTES = 32
_REF = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_LOOPBACK_NAMES = {"localhost", "localhost.localdomain", "ip6-localhost"}
_NUMERIC_HOST = re.compile(r"^(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+)){0,3}$")
MAX_STATUS_EVENTS = 500
MAX_ARTIFACTS_REPORTED = 1000


def _body_hash(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def sign(key: bytes, *, timestamp: str, nonce: str, method: str, path: str, body: bytes) -> str:
    message = "\n".join([timestamp, nonce, method.upper(), path, _body_hash(body)]).encode()
    return "v1=" + hmac.new(key, message, hashlib.sha256).hexdigest()


def response_method(status_code: int) -> str:
    return f"RESPONSE {status_code}"


def validate_runner_url(url: str, *, api_base_url: str | None = None) -> str:
    """The fleet must be reached over https and must not be this host."""
    parsed = urlparse(url.strip())
    if parsed.scheme != "https":
        raise RunnerNotConfigured("RUNTIME_RUNNER_URL must use https://.")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        raise RunnerNotConfigured("RUNTIME_RUNNER_URL has no hostname.")
    if parsed.username or parsed.password:
        raise RunnerNotConfigured("RUNTIME_RUNNER_URL must not embed credentials.")
    if host in _LOOPBACK_NAMES or host.endswith(".localhost"):
        raise RunnerNotConfigured("The runner must not run on the API host (loopback runner URL refused).")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is None and _NUMERIC_HOST.match(host):
        # 2130706433, 127.1, 0x7f000001, 0177.0.0.1: the resolver reads these as IPv4 (often loopback).
        raise RunnerNotConfigured("RUNTIME_RUNNER_URL must use a hostname or a canonical IP address.")
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip is not None and (ip.is_loopback or ip.is_unspecified or ip.is_link_local):
        raise RunnerNotConfigured("The runner must not run on the API host (loopback runner URL refused).")
    api_host = (urlparse(api_base_url or "").hostname or "").lower().rstrip(".")
    if api_host and api_host == host:
        raise RunnerNotConfigured("RUNTIME_RUNNER_URL points at the API host; the runner needs its own fleet.")
    return url.strip().rstrip("/")


class RemoteRunnerDriver:
    name = "remote"

    def __init__(self, base_url: str, hmac_key: str, *, api_base_url: str | None = None,
                 cert: tuple[str, str] | None = None, verify: str | bool = True,
                 transport: httpx.AsyncBaseTransport | None = None, timeout: float = 30.0,
                 clock=time.time):
        self.base_url = validate_runner_url(base_url, api_base_url=api_base_url)
        key = hmac_key.encode("utf-8")
        if len(key) < MIN_KEY_BYTES:
            raise RunnerNotConfigured("RUNTIME_RUNNER_HMAC_KEY must be at least 32 bytes.")
        self._key = key
        self._clock = clock
        self._client = httpx.AsyncClient(base_url=self.base_url, cert=cert, verify=verify, transport=transport,
                                         timeout=timeout, follow_redirects=False)

    @classmethod
    def from_settings(cls, s: Settings) -> RemoteRunnerDriver:
        if not s.runtime_runner_url:
            raise RunnerNotConfigured("RUNTIME_RUNNER_URL is not set.")
        cert = (s.runtime_runner_client_cert, s.runtime_runner_client_key) if s.runtime_runner_client_cert else None
        verify: str | bool = s.runtime_runner_ca_bundle or True
        return cls(s.runtime_runner_url, s.runtime_runner_hmac_key, api_base_url=s.api_base_url, cert=cert,
                   verify=verify)

    async def aclose(self) -> None:
        await self._client.aclose()

    # -- transport -------------------------------------------------------
    async def _request(self, method: str, path: str, payload: Any = None, *, max_bytes: int = MAX_STATUS_BYTES,
                       ok: tuple[int, ...] = (200, 201, 202)) -> bytes:
        body = b"" if payload is None else json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
        ts, nonce = str(int(self._clock())), _secrets.token_hex(16)
        headers = {
            "X-VeriSprint-Timestamp": ts,
            "X-VeriSprint-Nonce": nonce,
            "X-VeriSprint-Signature": sign(self._key, timestamp=ts, nonce=nonce, method=method, path=path, body=body),
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
        try:
            async with self._client.stream(method, path, content=body, headers=headers) as resp:
                chunks, size = [], 0
                async for chunk in resp.aiter_bytes():
                    size += len(chunk)
                    if size > max_bytes:
                        raise RunnerError(f"Runner response for {path} exceeds {max_bytes} bytes.")
                    chunks.append(chunk)
                data = b"".join(chunks)
                self._verify_response(resp, nonce=nonce, path=path, body=data)
        except httpx.HTTPError as exc:
            raise RunnerError(f"Runner unreachable: {type(exc).__name__}") from exc
        if resp.status_code not in ok:
            raise RunnerError(f"Runner returned HTTP {resp.status_code} for {method} {path}.")
        return data

    def _verify_response(self, resp: httpx.Response, *, nonce: str, path: str, body: bytes) -> None:
        ts = resp.headers.get("X-VeriSprint-Timestamp", "")
        got = resp.headers.get("X-VeriSprint-Signature", "")
        if resp.headers.get("X-VeriSprint-Nonce", "") != nonce or not ts.isdigit():
            raise RunnerError("Runner response is not bound to this request; refused.")
        if abs(self._clock() - int(ts)) > MAX_CLOCK_SKEW_SECONDS:
            raise RunnerError("Runner response timestamp is outside the allowed clock skew; refused.")
        want = sign(self._key, timestamp=ts, nonce=nonce, method=response_method(resp.status_code), path=path,
                    body=body)
        if not hmac.compare_digest(got, want):
            raise RunnerError("Runner response signature is invalid; refused.")

    @staticmethod
    def _ref(handle: RunnerHandle) -> str:
        if not _REF.match(handle.ref):
            raise RunnerError("Invalid runner job reference.")
        return handle.ref

    @staticmethod
    def _json(data: bytes) -> dict[str, Any]:
        try:
            obj = json.loads(data or b"{}")
        except ValueError as exc:
            raise RunnerError("Runner returned invalid JSON.") from exc
        if not isinstance(obj, dict):
            raise RunnerError("Runner returned unexpected JSON.")
        return obj

    # -- driver API ------------------------------------------------------
    async def submit(self, spec: dict[str, Any], secrets: dict[str, str]) -> RunnerHandle:
        # The API chooses the runner job id (its own job id) and the fleet creates jobs idempotently under it, so a
        # job whose creation reply was lost can still be found and torn down (ADR-0009, "Lost dispatch replies").
        want = str(spec.get("job_id", ""))
        if not _REF.match(want):
            raise RunnerError("Invalid job id in the spec.")
        data = self._json(await self._request("POST", "/v1/jobs", {"spec": spec, "secrets": secrets}))
        ref = str(data.get("runner_job_id", ""))
        if ref != want:
            raise RunnerError("Runner returned a different job id than the one requested.")
        return RunnerHandle(ref)

    async def status(self, handle: RunnerHandle) -> RunnerStatus:
        data = self._json(await self._request("GET", f"/v1/jobs/{self._ref(handle)}"))
        state = data.get("state")
        if state not in RUNNER_STATES:
            raise RunnerError(f"Runner reported an unknown state {state!r}.")
        raw_artifacts, raw_events = data.get("artifacts") or [], data.get("events") or []
        if not isinstance(raw_artifacts, list) or not isinstance(raw_events, list):
            raise RunnerError("Runner reported malformed artifacts or events.")
        if len(raw_artifacts) > MAX_ARTIFACTS_REPORTED or len(raw_events) > MAX_STATUS_EVENTS:
            raise RunnerError("Runner reported too many artifacts or events.")
        artifacts: list[ArtifactRef] = []
        for a in raw_artifacts:
            if not isinstance(a, dict) or not _SHA.match(str(a.get("sha256", ""))):
                raise RunnerError("Runner reported a malformed artifact.")
            size = a.get("size_bytes")
            if isinstance(size, bool) or not isinstance(size, int) or not 0 <= size <= MAX_ARTIFACT_BYTES:
                raise RunnerError("Runner reported a malformed or oversized artifact size.")
            kind = str(a["kind"]) if a.get("kind") in ARTIFACT_KINDS else "other"
            artifacts.append(ArtifactRef(name=str(a.get("name", ""))[:512], kind=kind, sha256=a["sha256"],
                                         size_bytes=size, content_type=str(a.get("content_type", ""))[:128]
                                         or "application/octet-stream"))
        events: list[RunnerEvent] = []
        for e in raw_events:
            if not isinstance(e, dict):
                continue
            seq = e.get("seq", 0)
            if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
                raise RunnerError("Runner reported a malformed event sequence number.")
            events.append(RunnerEvent(seq=seq, event=str(e.get("event", ""))[:64],
                                      detail=dict(e["detail"]) if isinstance(e.get("detail"), dict) else {}))
        reason = data.get("reason")
        return RunnerStatus(state=state, reason=str(reason)[:2000] if reason else None, artifacts=artifacts,
                            events=events)

    async def cancel(self, handle: RunnerHandle) -> None:
        await self._request("POST", f"/v1/jobs/{self._ref(handle)}/cancel", {})

    async def fetch_artifact(self, handle: RunnerHandle, sha256: str) -> bytes:
        if not _SHA.match(sha256):
            raise RunnerError("Invalid artifact hash.")
        return await self._request("GET", f"/v1/jobs/{self._ref(handle)}/artifacts/{sha256}",
                                   max_bytes=MAX_ARTIFACT_BYTES, ok=(200,))

    async def teardown(self, handle: RunnerHandle) -> TeardownReport:
        data = self._json(await self._request("DELETE", f"/v1/jobs/{self._ref(handle)}", ok=(200, 202, 404)))
        return TeardownReport(destroyed=data.get("destroyed") is True,
                              secrets_destroyed=data.get("secrets_destroyed") is True,
                              detail=str(data.get("detail", ""))[:500])
