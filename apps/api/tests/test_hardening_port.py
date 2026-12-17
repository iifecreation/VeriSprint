"""PR #5 hardening, ported onto current code (baseline "PR #5 items"), plus
the SSO-issuer SSRF fix (finding S7)."""
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.auth.security import create_access_token
from app.config import Settings, validate_production_settings, validate_public_urls
from app.db.models import User, UserRole, WorkspaceSSOConfig
from app.hardening import UnsafeURLError, assert_public_https_url
from app.integrations import sso_client
from app.main import app


def _bearer(user: User) -> dict[str, str]:
    token = create_access_token(
        user_id=user.id, workspace_id=user.workspace_id, role=user.role.value, token_version=user.token_version
    )
    return {"Authorization": f"Bearer {token}"}


# --- SSRF guard -------------------------------------------------------------

@pytest.mark.parametrize(
    "url, addresses",
    [
        ("http://idp.example.com", ["93.184.216.34"]),  # not https
        ("https://user:pw@idp.example.com", ["93.184.216.34"]),  # credentials
        ("https://169.254.169.254/latest", ["169.254.169.254"]),  # cloud metadata
        ("https://localhost", ["127.0.0.1"]),
        ("https://intranet.corp", ["10.1.2.3"]),
        ("https://cgnat.example", ["100.64.0.1"]),
        ("https://v6.example", ["::1"]),
        ("https://mixed.example", ["93.184.216.34", "192.168.1.5"]),  # any private answer fails
    ],
)
def test_ssrf_guard_rejects_non_public_targets(url, addresses):
    with pytest.raises(UnsafeURLError):
        assert_public_https_url(url, resolve=lambda host, port: addresses)


def test_ssrf_guard_allows_public_https():
    url = "https://login.example.com/tenant"
    assert assert_public_https_url(url, resolve=lambda host, port: ["93.184.216.34", "2606:2800:220:1::1"]) == url


def test_sso_discovery_refuses_internal_issuer_before_any_request(monkeypatch):
    sso_client._discover.cache_clear()
    monkeypatch.setattr("app.hardening._default_resolve", lambda host, port: ["169.254.169.254"])

    def no_network(*args, **kwargs):  # pragma: no cover - must not be reached
        raise AssertionError("server made a request to an internal address")

    monkeypatch.setattr(sso_client.httpx, "get", no_network)
    with pytest.raises(UnsafeURLError):
        sso_client._discover("https://metadata.attacker.example")


def test_sso_token_endpoint_from_discovery_is_checked(monkeypatch):
    """A public issuer can still name an internal token endpoint."""
    monkeypatch.setattr(
        sso_client, "_discover", lambda issuer: {"token_endpoint": "https://10.0.0.5/token", "jwks_uri": "x", "issuer": issuer}
    )
    monkeypatch.setattr(
        "app.hardening._default_resolve", lambda host, port: ["10.0.0.5"] if host == "10.0.0.5" else ["93.184.216.34"]
    )
    monkeypatch.setattr(sso_client.httpx, "post", lambda *a, **k: (_ for _ in ()).throw(AssertionError("posted")))
    config = sso_client.OIDCConfig(
        issuer="https://idp.example.com", client_id="c", client_secret="s", redirect_url="https://app/cb", workspace_id=None
    )
    with pytest.raises(UnsafeURLError):
        sso_client.exchange_code_for_claims(config, "code", "verifier")


async def test_sso_config_save_rejects_internal_issuer(db, workspace, monkeypatch):
    admin = User(email=f"ssrf-{uuid.uuid4().hex[:8]}@example.com", role=UserRole.OWNER, workspace_id=workspace.id)
    db.add(admin)
    await db.commit()
    monkeypatch.setattr("app.hardening._default_resolve", lambda host, port: ["169.254.169.254"])
    # The route is behind the workspace_sso flag; this test is about the URL check.
    async def flag_on(db, *, key, user):
        return True

    monkeypatch.setattr("app.feature_flags.is_feature_enabled_for_user", flag_on)
    body = {"issuer": "https://metadata.attacker.example", "client_id": "c", "client_secret": "s"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.put("/sso-config", json=body, headers=_bearer(admin))
    assert r.status_code == 422, r.text
    assert "Issuer URL rejected" in r.json()["detail"]
    rows = (await db.execute(WorkspaceSSOConfig.__table__.select().where(WorkspaceSSOConfig.workspace_id == workspace.id))).all()
    assert rows == []


# --- body size limit and headers ---------------------------------------------

async def test_oversized_body_is_rejected_before_the_route():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        big = b"x" * 1_000_001
        r = await client.post("/auth/login", content=big, headers={"content-type": "application/json"})
        assert r.status_code == 413
        # Lying about content-length doesn't help: the streamed size is counted.
        r = await client.post("/auth/login", content=big, headers={"content-type": "application/json", "content-length": "10"})
        assert r.status_code in (400, 413, 422)


async def test_api_security_headers():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/health")
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["content-security-policy"].startswith("default-src 'none'")
        assert r.headers["cross-origin-opener-policy"] == "same-origin"
        r = await client.post("/auth/login", json={"email": "nobody@example.com", "password": "x"})
        assert r.headers["cache-control"] == "no-store"


# --- production configuration --------------------------------------------------

def _prod(**overrides) -> Settings:
    base = dict(
        ENV="production",
        JWT_SECRET="j" * 40,
        SESSION_SECRET="s" * 40,
        GITHUB_WEBHOOK_SECRET="w" * 20,
        DATABASE_URL="postgresql+asyncpg://app:strong@db:5432/verisprint",
        API_BASE_URL="https://api.verisprint.test",
        WEB_BASE_URL="https://app.verisprint.test",
        ADMIN_BASE_URL="https://admin.verisprint.test",
        MARKETING_BASE_URL="https://verisprint.test",
    )
    base.update(overrides)
    return Settings(**base)


def test_production_config_accepts_a_proper_setup():
    s = _prod()
    validate_production_settings(s)
    validate_public_urls(s)


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"SESSION_SECRET": "j" * 40}, "must be different"),
        ({"DATABASE_URL": "postgresql+asyncpg://verisprint:verisprint@db:5432/verisprint"}, "default local-development password"),
    ],
)
def test_production_config_refuses_weak_setups(overrides, message):
    with pytest.raises(ValueError, match=message):
        _prod(**overrides)


@pytest.mark.parametrize("url", ["http://app.verisprint.test", "https://localhost:53000", "https://0.0.0.0",
                                 "https://[::]", "https://[::1]:8443", "https://127.0.0.1"])
def test_production_requires_public_https_urls(url):
    with pytest.raises(ValueError, match="WEB_BASE_URL must be a public https"):
        validate_public_urls(_prod(WEB_BASE_URL=url))
