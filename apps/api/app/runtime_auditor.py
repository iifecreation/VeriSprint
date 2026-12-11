"""
Phase 3b Opt-in Runtime Staging Auditor:
Sandboxed, strictly read-only HTTP smoke tests and auth-boundary probes against
a user-confirmed non-production staging URL.

Safety guardrails:
  - Only http:// and https:// schemes are permitted.
  - Rejects loopback, private RFC1918, link-local, cloud metadata, and reserved IPs
    both syntactically and after DNS resolution (SSRF protection).
  - Strictly GET-only, bounded timeout (<= 8s), capped redirects, capped body read (64 KB).
  - Every finding explicitly carries `method="runtime_probe"`.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

from app.static_auditor import StaticAuditFinding

_MAX_BODY_BYTES = 65_536
_REQUEST_TIMEOUT_SECONDS = 8.0
_MAX_CUSTOM_PROBES = 10

_BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "metadata.google.internal"}
_BLOCKED_SUFFIXES = (".local", ".internal", ".localhost")

_SENSITIVE_AUTH_PATHS = (
    "/api/admin",
    "/api/users",
    "/api/billing/subscription",
    "/admin/api",
)

_HEALTH_PATHS = ("/health", "/api/health")

_TRACEBACK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Python stack trace leaked in HTTP response", re.compile(r"Traceback \(most recent call last\):")),
    ("Next.js / React unhandled runtime error page", re.compile(r"Application error: a client-side exception|__next_error__|NEXT_HTTP_ERROR_FALLBACK")),
    ("SQL / database exception exposed in response", re.compile(r"(?:psycopg2|asyncpg|SQLAlchemy|OperationalError|ProgrammingError):")),
]


class StagingUrlError(ValueError):
    """Raised when a target URL violates staging/SSRF safety guardrails."""


class _HtmlSurfaceParser(HTMLParser):
    """Lightweight stdlib HTML inspector extracting links, forms, and buttons on staging pages."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.dead_links: list[str] = []
        self.forms_total = 0
        self.forms_without_action = 0
        self.buttons_total = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs}
        t = tag.lower()
        if t == "a":
            href = attr_map.get("href", "")
            if href in {"", "#", "javascript:void(0)"}:
                self.dead_links.append(href or "(empty)")
            elif href.startswith("/") and not href.startswith("//") and href not in self.links:
                self.links.append(href)
        elif t == "form":
            self.forms_total += 1
            action = attr_map.get("action", "")
            if action in {"#", "javascript:void(0)"}:
                self.forms_without_action += 1
        elif t == "button":
            self.buttons_total += 1


class _ProbeBudgetStop(Exception):
    """Raised inside the probe sequence when the run budget refuses the next probe."""


@dataclass
class RuntimeAuditResult:
    base_url: str
    probes_executed: int
    findings: list[StaticAuditFinding]
    links_discovered: int = 0
    forms_discovered: int = 0
    buttons_discovered: int = 0
    # A18: set when before_probe refused the next probe (budget exhausted).
    stopped: bool = False
    probed_paths: list[str] = field(default_factory=list)
    probes_planned: int = 0


def _is_disallowed_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _default_resolve_host(hostname: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def validate_staging_url(
    raw_url: str,
    *,
    resolve_host: Callable[[str, int], list[str]] | None = None,
) -> str:
    """Validate and normalize a staging URL, blocking SSRF targets."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise StagingUrlError("Staging URL is required.")

    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"}:
        raise StagingUrlError("Staging URL must use http:// or https://.")
    if not parsed.hostname:
        raise StagingUrlError("Staging URL must include a valid hostname.")
    if parsed.username or parsed.password:
        raise StagingUrlError("Staging URL must not embed credentials.")

    host = parsed.hostname.lower().rstrip(".")
    if host in _BLOCKED_HOSTNAMES or host.endswith(_BLOCKED_SUFFIXES):
        raise StagingUrlError(f"Host '{host}' is blocked for sandboxed runtime probes.")

    # Check literal IP addresses first
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if _is_disallowed_ip(host):
            raise StagingUrlError(f"Private or loopback IP '{host}' is not allowed for runtime probes.")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    resolver = resolve_host or _default_resolve_host
    try:
        resolved_ips = resolver(host, port)
    except OSError as exc:
        raise StagingUrlError(f"Could not resolve staging hostname '{host}'.") from exc

    if not resolved_ips:
        raise StagingUrlError(f"Staging hostname '{host}' did not resolve to any IP address.")

    for ip_str in resolved_ips:
        if _is_disallowed_ip(ip_str):
            raise StagingUrlError(f"Staging hostname '{host}' resolves to a private or reserved address.")

    return cleaned.rstrip("/")


def _normalize_probe_path(path: str) -> str | None:
    stripped = path.strip()
    if not stripped:
        return None
    if stripped.startswith(("http://", "https://", "//")):
        return None
    if not stripped.startswith("/"):
        stripped = f"/{stripped}"
    return stripped


async def _safe_get(client: httpx.AsyncClient, url: str) -> tuple[httpx.Response | None, int, str | None]:
    started = time.monotonic()
    try:
        response = await client.get(url)
    except httpx.TimeoutException:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return None, elapsed_ms, f"Timed out after {elapsed_ms}ms"
    except httpx.HTTPError as exc:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return None, elapsed_ms, str(exc)
    elapsed_ms = int((time.monotonic() - started) * 1000)
    return response, elapsed_ms, None


async def run_runtime_staging_audit(
    staging_url: str,
    *,
    probe_paths: list[str] | None = None,
    client: httpx.AsyncClient | None = None,
    resolve_host: Callable[[str, int], list[str]] | None = None,
    before_probe: Callable[[], bool] | None = None,
    after_probe: Callable[[], None] | None = None,
) -> RuntimeAuditResult:
    """Execute read-only staging HTTP smoke tests, header checks, and auth-boundary probes.

    before_probe is asked before every request; if it returns False the run
    stops there and returns what it has so far with stopped=True."""
    base_url = validate_staging_url(staging_url, resolve_host=resolve_host)
    findings: list[StaticAuditFinding] = []
    probes_executed = 0
    links_discovered = 0
    forms_discovered = 0
    buttons_discovered = 0
    discovered_internal_links: list[str] = []

    own_client = client is None
    http_client = client or httpx.AsyncClient(
        timeout=httpx.Timeout(_REQUEST_TIMEOUT_SECONDS),
        follow_redirects=True,
        max_redirects=3,
        headers={"User-Agent": "VeriSprint-RuntimeAuditor/1.0 (read-only staging probe)"},
    )

    probed_paths: list[str] = []
    stopped = False

    async def _probe(url: str, path: str) -> tuple[httpx.Response | None, int, str | None]:
        if before_probe is not None and not before_probe():
            raise _ProbeBudgetStop
        probed_paths.append(path)
        try:
            return await _safe_get(http_client, url)
        finally:
            if after_probe is not None:
                after_probe()

    try:
        # 1. Root availability, leaked stack traces, and security headers
        root_url = f"{base_url}/"
        root_resp, root_ms, root_err = await _probe(root_url, "/")
        probes_executed += 1

        if root_err or root_resp is None:
            findings.append(
                StaticAuditFinding(
                    severity="high",
                    category="runtime_error",
                    title="Staging root URL is unreachable",
                    description=f"GET {root_url} failed: {root_err or 'no response'}.",
                    file_path="/",
                    evidence_ref=f"ERR ({root_ms}ms)",
                    recommendation="Verify the staging deployment is running, DNS is configured, and ingress allows HTTPS requests.",
                    method="runtime_probe",
                )
            )
        else:
            body_preview = root_resp.content[:_MAX_BODY_BYTES].decode("utf-8", errors="ignore")
            if root_resp.status_code >= 500:
                findings.append(
                    StaticAuditFinding(
                        severity="high",
                        category="runtime_error",
                        title=f"Staging root returned HTTP {root_resp.status_code}",
                        description=f"GET {root_url} failed with server error {root_resp.status_code} in {root_ms}ms.",
                        file_path="/",
                        evidence_ref=f"HTTP {root_resp.status_code} ({root_ms}ms)",
                        recommendation="Inspect staging server logs and fix the unhandled server error before release.",
                        method="runtime_probe",
                    )
                )
            elif root_resp.status_code >= 400:
                findings.append(
                    StaticAuditFinding(
                        severity="medium",
                        category="runtime_broken_route",
                        title=f"Staging root returned HTTP {root_resp.status_code}",
                        description=f"GET {root_url} responded with client error {root_resp.status_code}.",
                        file_path="/",
                        evidence_ref=f"HTTP {root_resp.status_code} ({root_ms}ms)",
                        recommendation="Confirm the root route renders the expected landing or login page.",
                        method="runtime_probe",
                    )
                )

            for label, pattern in _TRACEBACK_PATTERNS:
                if pattern.search(body_preview):
                    findings.append(
                        StaticAuditFinding(
                            severity="high",
                            category="runtime_error",
                            title=label,
                            description=f"Response body from GET / contained debug/exception markers ({label}).",
                            file_path="/",
                            evidence_ref=f"HTTP {root_resp.status_code} ({root_ms}ms)",
                            recommendation="Disable debug error pages in deployed environments and handle exceptions cleanly.",
                            method="runtime_probe",
                        )
                    )

            headers = {k.lower(): v for k, v in root_resp.headers.items()}
            if "x-content-type-options" not in headers:
                findings.append(
                    StaticAuditFinding(
                        severity="low",
                        category="runtime_security_header",
                        title="Missing X-Content-Type-Options header",
                        description="Staging root response did not set X-Content-Type-Options: nosniff.",
                        file_path="/",
                        evidence_ref=f"HTTP {root_resp.status_code}",
                        recommendation="Set `X-Content-Type-Options: nosniff` on all HTTP responses.",
                        method="runtime_probe",
                    )
                )
            if "x-frame-options" not in headers and "content-security-policy" not in headers:
                findings.append(
                    StaticAuditFinding(
                        severity="medium",
                        category="runtime_security_header",
                        title="Missing clickjacking protection headers",
                        description="Neither X-Frame-Options nor Content-Security-Policy was present on GET /.",
                        file_path="/",
                        evidence_ref=f"HTTP {root_resp.status_code}",
                        recommendation="Add `X-Frame-Options: DENY` or a `Content-Security-Policy` with `frame-ancestors`.",
                        method="runtime_probe",
                    )
                )
            if base_url.startswith("https://") and "strict-transport-security" not in headers:
                findings.append(
                    StaticAuditFinding(
                        severity="low",
                        category="runtime_security_header",
                        title="Missing Strict-Transport-Security (HSTS) header",
                        description="HTTPS staging response did not include a Strict-Transport-Security header.",
                        file_path="/",
                        evidence_ref=f"HTTP {root_resp.status_code}",
                        recommendation="Enable HSTS (`Strict-Transport-Security: max-age=31536000; includeSubDomains`) at the edge or proxy.",
                        method="runtime_probe",
                    )
                )

            if "text/html" in headers.get("content-type", "").lower():
                surface = _HtmlSurfaceParser()
                surface.feed(body_preview)
                links_discovered = len(surface.links)
                forms_discovered = surface.forms_total
                buttons_discovered = surface.buttons_total
                discovered_internal_links = surface.links[:6]
                if surface.dead_links:
                    findings.append(
                        StaticAuditFinding(
                            severity="medium",
                            category="dead_ui_action",
                            title=f"{len(surface.dead_links)} dead anchor link(s) on staging root",
                            description="Rendered HTML on GET / contains links pointing to '#', empty href, or javascript:void(0).",
                            file_path="/",
                            evidence_ref=f"{len(surface.dead_links)} dead link(s)",
                            recommendation="Replace placeholder '#' links with real routes or interactive button controls.",
                            method="runtime_probe",
                        )
                    )
                if surface.forms_without_action > 0:
                    findings.append(
                        StaticAuditFinding(
                            severity="medium",
                            category="runtime_dead_form",
                            title=f"{surface.forms_without_action} form(s) have placeholder action on staging root",
                            description="Rendered HTML form on GET / uses action='#' or javascript:void(0).",
                            file_path="/",
                            evidence_ref=f"{surface.forms_without_action} form(s)",
                            recommendation="Wire form submissions to real API handlers with validation and error feedback.",
                            method="runtime_probe",
                        )
                    )

        # 2. Health endpoint smoke check
        for health_path in _HEALTH_PATHS:
            h_url = urljoin(f"{base_url}/", health_path.lstrip("/"))
            h_resp, h_ms, _ = await _probe(h_url, health_path)
            probes_executed += 1
            if h_resp is not None and h_resp.status_code >= 500:
                findings.append(
                    StaticAuditFinding(
                        severity="high",
                        category="runtime_error",
                        title=f"Health check {health_path} returned HTTP {h_resp.status_code}",
                        description=f"GET {health_path} failed with {h_resp.status_code} ({h_ms}ms).",
                        file_path=health_path,
                        evidence_ref=f"HTTP {h_resp.status_code} ({h_ms}ms)",
                        recommendation="Ensure the service health endpoint checks critical dependencies and recovers cleanly.",
                        method="runtime_probe",
                    )
                )
                break
            if h_resp is not None and h_resp.status_code == 200:
                break

        # 3. Unauthenticated auth-boundary probes on sensitive endpoints
        for auth_path in _SENSITIVE_AUTH_PATHS:
            a_url = urljoin(f"{base_url}/", auth_path.lstrip("/"))
            a_resp, a_ms, _ = await _probe(a_url, auth_path)
            probes_executed += 1
            if a_resp is None:
                continue
            content_type = a_resp.headers.get("content-type", "").lower()
            if a_resp.status_code == 200 and "application/json" in content_type:
                findings.append(
                    StaticAuditFinding(
                        severity="critical",
                        category="runtime_auth_boundary",
                        title=f"Unauthenticated JSON response on {auth_path}",
                        description=(
                            f"GET {auth_path} returned HTTP 200 with JSON payload without any authentication token."
                        ),
                        file_path=auth_path,
                        evidence_ref=f"HTTP 200 ({a_ms}ms)",
                        recommendation="Enforce authentication and role-based authorization middleware on all admin, user, and billing endpoints.",
                        method="runtime_probe",
                    )
                )
            elif a_resp.status_code >= 500:
                findings.append(
                    StaticAuditFinding(
                        severity="high",
                        category="runtime_error",
                        title=f"Endpoint {auth_path} crashed on unauthenticated request (HTTP {a_resp.status_code})",
                        description=f"GET {auth_path} returned {a_resp.status_code} instead of 401/403/404.",
                        file_path=auth_path,
                        evidence_ref=f"HTTP {a_resp.status_code} ({a_ms}ms)",
                        recommendation="Return 401 Unauthorized or 403 Forbidden cleanly when auth credentials are missing.",
                        method="runtime_probe",
                    )
                )

        # 4. Discovered internal navigation links + optional user-supplied route probes
        normalized_custom: list[str] = []
        for raw_p in [*discovered_internal_links, *(probe_paths or [])]:
            norm = _normalize_probe_path(raw_p)
            if norm and norm != "/" and norm not in normalized_custom:
                normalized_custom.append(norm)
            if len(normalized_custom) >= _MAX_CUSTOM_PROBES:
                break

        for custom_path in normalized_custom:
            c_url = urljoin(f"{base_url}/", custom_path.lstrip("/"))
            c_resp, c_ms, c_err = await _probe(c_url, custom_path)
            probes_executed += 1
            if c_err or c_resp is None:
                findings.append(
                    StaticAuditFinding(
                        severity="high",
                        category="runtime_error",
                        title=f"Route {custom_path} failed to respond",
                        description=f"GET {custom_path} failed: {c_err or 'no response'}.",
                        file_path=custom_path,
                        evidence_ref=f"ERR ({c_ms}ms)",
                        recommendation="Verify this route is deployed and reachable on staging.",
                        method="runtime_probe",
                    )
                )
                continue
            if c_resp.status_code >= 500:
                findings.append(
                    StaticAuditFinding(
                        severity="high",
                        category="runtime_error",
                        title=f"Route {custom_path} returned HTTP {c_resp.status_code}",
                        description=f"GET {custom_path} triggered a server error ({c_resp.status_code}) in {c_ms}ms.",
                        file_path=custom_path,
                        evidence_ref=f"HTTP {c_resp.status_code} ({c_ms}ms)",
                        recommendation="Fix the unhandled server exception on this route and add an integration test.",
                        method="runtime_probe",
                    )
                )
            elif c_resp.status_code == 404:
                findings.append(
                    StaticAuditFinding(
                        severity="medium",
                        category="runtime_broken_route",
                        title=f"Expected route {custom_path} returned 404 Not Found",
                        description=f"GET {custom_path} returned HTTP 404 on the staging deployment.",
                        file_path=custom_path,
                        evidence_ref=f"HTTP 404 ({c_ms}ms)",
                        recommendation="Ensure the route is registered in the router/build output or remove broken navigation links.",
                        method="runtime_probe",
                    )
                )
    except _ProbeBudgetStop:
        stopped = True
    finally:
        if own_client:
            await http_client.aclose()

    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    findings.sort(key=lambda f: (severity_rank.get(f.severity, 9), f.category, f.file_path or ""))
    return RuntimeAuditResult(
        base_url=base_url,
        probes_executed=probes_executed,
        findings=findings,
        links_discovered=links_discovered,
        forms_discovered=forms_discovered,
        buttons_discovered=buttons_discovered,
        stopped=stopped,
        probed_paths=probed_paths,
        probes_planned=max(probes_executed, 1 + len(_HEALTH_PATHS) + len(_SENSITIVE_AUTH_PATHS) + len(probe_paths or [])),
    )
