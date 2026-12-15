"""R18 and settings integrity: branding shown on public client portals only
accepts safe values, and every settings field the page sends is saved."""
import secrets
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.auth.security import create_access_token
from app.db.models import User, UserRole
from app.main import app
from app.routers.client_portal import _branding


async def _owner_headers(db, workspace) -> dict:
    owner = User(workspace_id=workspace.id, email=f"brand-{uuid4().hex[:8]}@example.com", role=UserRole.OWNER)
    db.add(owner)
    await db.commit()
    tok = create_access_token(user_id=owner.id, workspace_id=workspace.id, role="owner", token_version=owner.token_version)
    return {"Authorization": f"Bearer {tok}"}


async def test_branding_rejects_unsafe_values_and_saves_every_field(db, workspace):
    headers = await _owner_headers(db, workspace)
    q = {"workspace_id": str(workspace.id)}

    def rejected(r, field: str) -> bool:
        return r.status_code == 422 and any(e["loc"][-1] == field for e in r.json()["detail"])

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        for bad in ("javascript:alert(1)", "data:image/svg+xml,<svg onload=alert(1)>", "http://example.com/logo.png",
                    "https://user:pass@example.com/logo.png", "//example.com/logo.png", "https://" + "a" * 2050):
            r = await c.put("/settings", headers=headers, params=q, json={"logo_url": bad})
            assert rejected(r, "logo_url"), (bad, r.text)
        for bad in ("red", "#12345", "#1234567", "url(https://x)", "#12345g"):
            r = await c.put("/settings", headers=headers, params=q, json={"primary_color_hex": bad})
            assert rejected(r, "primary_color_hex"), (bad, r.text)
        assert rejected(await c.put("/settings", headers=headers, params=q, json={"name": "   "}), "name")
        assert rejected(await c.put("/settings", headers=headers, params=q, json={"hourly_rate_usd": -5}), "hourly_rate_usd")

        ok = await c.put("/settings", headers=headers, params=q, json={
            "name": "  Acme Agency ", "logo_url": "https://cdn.acme.example/logo.png",
            "primary_color_hex": "#1A2b3C", "avg_standup_minutes": 20, "hourly_rate_usd": 95.5})
        assert ok.status_code == 200, ok.text
        body = ok.json()
        assert body["name"] == "Acme Agency" and body["logo_url"] == "https://cdn.acme.example/logo.png"
        assert body["primary_color_hex"] == "#1A2b3C" and body["hourly_rate_usd"] == 95.5  # used to be silently dropped
        cleared = (await c.put("/settings", headers=headers, params=q, json={"logo_url": ""})).json()
        assert cleared["logo_url"] is None


async def test_portal_drops_unsafe_branding_saved_before_validation(db, workspace):
    workspace.logo_url = "javascript:alert(document.cookie)"
    workspace.primary_color_hex = "#zz;x:y"  # 7 chars: what the column could hold
    b = _branding(workspace)
    assert b.logo_url is None and b.primary_color_hex == "#111827"
    workspace.logo_url = "https://cdn.example/" + secrets.token_hex(4) + ".png"
    workspace.primary_color_hex = "#00aa11"
    assert _branding(workspace).logo_url == workspace.logo_url and _branding(workspace).primary_color_hex == "#00aa11"
    await db.rollback()  # discard the unsaved edits so fixture teardown doesn't flush a stale UPDATE


async def test_provider_and_config_errors_reach_customers_without_internals(db, workspace, repo, monkeypatch, caplog):
    """R19: setting names, provider text and resolved internal addresses stay in
    the operator log; the customer gets a plain message."""
    import stripe

    from app.public_errors import provider_failed, unavailable
    from app.routers.billing import _stripe_failed
    from app.runtime_auditor import StagingUrlError, validate_staging_url

    caplog.set_level("WARNING", logger="verisprint.public_errors")
    e = unavailable("Billing", RuntimeError("STRIPE_SECRET_KEY is not configured"))
    assert e.status_code == 503 and "STRIPE" not in e.detail and "Billing isn't available" in e.detail
    assert "STRIPE_SECRET_KEY" in caplog.text  # operators still see why

    leaky = stripe.AuthenticationError("Invalid API Key provided: sk_test_****abcd")
    out = _stripe_failed(leaky)
    assert out.status_code == 502 and "API Key" not in out.detail and "sk_" not in out.detail
    declined = stripe.CardError("Your card was declined.", param=None, code="card_declined")
    assert _stripe_failed(declined).detail == "Your card was declined."
    assert "Internal" not in provider_failed("The AI provider", RuntimeError("Internal 10.0.0.3 timeout")).detail

    try:
        validate_staging_url("https://intranet.example.com", resolve_host=lambda _h, _p: ["10.20.30.40"])
    except StagingUrlError as exc:
        assert "10.20.30.40" not in str(exc)
    else:
        raise AssertionError("private address was accepted")
