"""
Process-wide API hardening, ported item by item from PR #5 onto current code
(docs/transformation/baseline.md, "PR #5 items") with tests:

- BodySizeLimitMiddleware: rejects oversized request bodies with 413 before
  they are read into memory (several routes, including unauthenticated
  webhooks, read the raw body).
- apply_security_headers: strict headers for a JSON API that is never meant to
  be rendered or framed.
- assert_public_https_url: SSRF guard for URLs a customer supplies and the
  server then fetches (finding S7: per-workspace SSO issuer and the endpoints
  its discovery document names).

Production config validation lives in app/config.py (validate_production_settings).
"""
import ipaddress
import socket
from collections.abc import Callable, MutableMapping
from urllib.parse import urlparse

from starlette.types import ASGIApp, Message, Receive, Scope, Send

DEFAULT_MAX_BODY_BYTES = 1_000_000
# Larger, known payloads. GitHub push events can be big; the agent check
# accepts a diff of up to 2,000,000 characters (schemas.AgentCheckRequest).
LARGE_BODY_LIMITS: dict[str, int] = {
    "/github/webhook": 25_000_000,
    "/assurance/agent/check": 8_500_000,
}

_NO_STORE_PREFIXES = ("/auth", "/scim", "/mcp-config", "/sso-config", "/billing", "/admin")


class BodySizeLimitMiddleware:
    """Pure ASGI middleware: 413 for a request whose declared or streamed body
    exceeds the route's limit, without buffering the whole body first."""

    def __init__(self, app: ASGIApp, max_bytes: int = DEFAULT_MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = LARGE_BODY_LIMITS.get(scope.get("path", ""), self.max_bytes)

        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared is not None:
            try:
                too_big = int(declared) > limit
            except ValueError:
                too_big = True
            if too_big:
                await _send_413(send)
                return

        received = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _BodyTooLarge
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _BodyTooLarge:
            if not response_started:
                await _send_413(send)


class _BodyTooLarge(Exception):
    pass


async def _send_413(send: Send) -> None:
    body = b'{"detail":"Request body is too large."}'
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})


def apply_security_headers(path: str, headers: MutableMapping[str, str], *, production_like: bool) -> None:
    """Headers for a JSON API that is never meant to be rendered or framed."""
    headers["X-Content-Type-Options"] = "nosniff"
    headers["X-Frame-Options"] = "DENY"
    headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    headers["Cross-Origin-Opener-Policy"] = "same-origin"
    headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    # The interactive docs (non-production only) need scripts; everything
    # else is JSON and should never execute anything if rendered.
    if not path.startswith(("/docs", "/redoc")):
        headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    if path.startswith(_NO_STORE_PREFIXES):
        headers["Cache-Control"] = "no-store"
    # Staging is production-like too: it holds real tokens.
    if production_like:
        headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"


class UnsafeURLError(ValueError):
    pass


def _default_resolve(host: str, port: int) -> list[str]:
    return [str(info[4][0]) for info in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)]


def assert_public_https_url(url: str, *, resolve: Callable[[str, int], list[str]] | None = None) -> str:
    """Require https and a host that resolves only to public addresses.

    Blocks localhost, private networks, link-local (cloud metadata such as
    169.254.169.254), CGNAT, multicast and reserved ranges. Call it when the
    URL is saved (clear error for the admin) and again right before fetching
    (DNS can change between the two). Returns the URL unchanged."""
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        raise UnsafeURLError("URL must start with https:// and include a host")
    if parsed.username or parsed.password:
        raise UnsafeURLError("URL must not contain credentials")
    try:
        addresses = (resolve or _default_resolve)(parsed.hostname, parsed.port or 443)
    except (socket.gaierror, UnicodeError) as exc:
        raise UnsafeURLError("URL host could not be resolved") from exc
    if not addresses:
        raise UnsafeURLError("URL host could not be resolved")
    for raw in addresses:
        ip = ipaddress.ip_address(raw.split("%", 1)[0])
        if not ip.is_global or ip.is_multicast:
            raise UnsafeURLError("URL must point to a public internet address")
    return url
