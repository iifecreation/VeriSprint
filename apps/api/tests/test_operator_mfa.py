"""Operator MFA (acceptance R07): TOTP correctness, replay protection,
recovery codes, login enforcement, enrollment over HTTP, audited CLI bootstrap."""
import base64

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app import cli
from app.auth import operator_mfa, totp
from app.auth.security import hash_password
from app.config import get_settings
from app.db.models import AdminAccount, AuditLogEntry
from app.db.session import AsyncSessionLocal
from app.main import app

from conftest import unique_int

PASSWORD = "operator mfa test passphrase"


# --- TOTP primitives ----------------------------------------------------------

def test_rfc6238_reference_vector():
    # RFC 6238 Appendix B, SHA-1 secret "12345678901234567890", T=59 -> 94287082 (last 6 digits).
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert totp.code_at(secret, totp.current_step(59)) == "287082"
    assert totp.code_at(secret, totp.current_step(1111111109)) == "081804"


def test_verify_accepts_drift_rejects_replay_and_garbage():
    secret = totp.generate_secret()
    now = 1_800_000_000.0
    step = totp.current_step(now)
    assert totp.verify(secret, totp.code_at(secret, step - 1), last_used_step=None, now=now) == step - 1
    assert totp.verify(secret, totp.code_at(secret, step - 3), last_used_step=None, now=now) is None
    # A code already used (or older) is refused.
    assert totp.verify(secret, totp.code_at(secret, step), last_used_step=step, now=now) is None
    assert totp.verify(secret, "12345", last_used_step=None, now=now) is None
    assert totp.verify(secret, "abcdef", last_used_step=None, now=now) is None


def test_recovery_codes_work_once():
    codes = totp.generate_recovery_codes()
    hashes = [totp.hash_recovery_code(c) for c in codes]
    remaining = totp.consume_recovery_code(hashes, codes[3].upper())
    assert remaining is not None and len(remaining) == len(codes) - 1
    assert totp.consume_recovery_code(remaining, codes[3]) is None


# --- HTTP login and enrollment ----------------------------------------------------

@pytest.fixture
async def operator():
    async with AsyncSessionLocal() as db:
        a = AdminAccount(email=f"mfa-op-{unique_int()}@example.com", password_hash=hash_password(PASSWORD))
        db.add(a)
        await db.commit()
        admin_id, email = a.id, a.email
    yield admin_id, email
    async with AsyncSessionLocal() as db:
        await db.execute(text("DELETE FROM refresh_tokens WHERE subject_type = 'admin' AND subject_id = :id"), {"id": admin_id})
        await db.execute(text("DELETE FROM audit_log_entries WHERE actor IN (:e, 'cli') AND entity_id = :id"),
                         {"e": email, "id": str(admin_id)})
        await db.execute(text("DELETE FROM admin_accounts WHERE id = :id"), {"id": admin_id})
        await db.commit()


async def _login(client, email, otp=None):
    body = {"email": email, "password": PASSWORD}
    if otp is not None:
        body["otp"] = otp
    return await client.post("/admin/auth/login", json=body)


async def _actions(admin_id) -> list[str]:
    async with AsyncSessionLocal() as db:
        rows = await db.execute(select(AuditLogEntry.action).where(AuditLogEntry.entity_id == str(admin_id)))
        return list(rows.scalars())


async def test_enroll_then_login_requires_a_fresh_code(operator):
    admin_id, email = operator
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await _login(client, email)
        assert r.status_code == 200 and r.json()["admin"]["mfa_enabled"] is False
        auth = {"Authorization": f"Bearer {r.json()['access_token']}"}

        setup = (await client.post("/admin/auth/mfa/setup", headers=auth)).json()
        assert setup["otpauth_uri"].startswith("otpauth://totp/")
        # Not enforced until confirmed: password alone still works.
        assert (await _login(client, email)).status_code == 200

        assert (await client.post("/admin/auth/mfa/confirm", headers=auth, json={"code": "000000"})).status_code == 400
        step = totp.current_step()
        r = await client.post("/admin/auth/mfa/confirm", headers=auth, json={"code": totp.code_at(setup["secret"], step)})
        assert r.status_code == 200
        recovery = r.json()["recovery_codes"]
        assert len(recovery) == totp.RECOVERY_CODE_COUNT

        # Password alone: no tokens.
        r = await _login(client, email)
        assert r.status_code == 401 and r.json()["detail"] == "mfa_required" and "access_token" not in r.json()
        assert (await _login(client, email, "123456")).json()["detail"] == "mfa_invalid"
        # The code used to confirm can't be replayed.
        assert (await _login(client, email, totp.code_at(setup["secret"], step))).status_code == 401
        r = await _login(client, email, totp.code_at(setup["secret"], step + 1))
        assert r.status_code == 200 and r.json()["admin"]["mfa_enabled"] is True

        # Recovery code: works once.
        assert (await _login(client, email, recovery[0])).status_code == 200
        assert (await _login(client, email, recovery[0])).status_code == 401

    # Secret is stored encrypted, never in plaintext.
    async with AsyncSessionLocal() as db:
        row = await db.get(AdminAccount, admin_id)
        assert row is not None and row.mfa_secret.startswith("enc:v1:") and setup["secret"] not in row.mfa_secret
        assert len(row.mfa_recovery_hashes) == totp.RECOVERY_CODE_COUNT - 1
    actions = await _actions(admin_id)
    assert {"admin.mfa_enabled", "admin.mfa_failed", "admin.mfa_recovery_code_used"} <= set(actions)


async def test_production_like_env_refuses_operators_without_mfa(operator, monkeypatch):
    _, email = operator
    monkeypatch.setattr(get_settings(), "operator_mfa_required", True)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await _login(client, email)
        assert r.status_code == 403 and r.json()["detail"] == "mfa_enrollment_required"
        assert "access_token" not in r.json()


def test_enforcement_defaults_to_production_like_envs():
    from app.config import Settings

    assert Settings(ENV="development").operator_mfa_enforced is False
    assert Settings(ENV="development", OPERATOR_MFA_REQUIRED=True).operator_mfa_enforced is True


async def test_mfa_cannot_be_disabled_where_mandatory(operator, monkeypatch):
    admin_id, email = operator
    async with AsyncSessionLocal() as db:
        a = await db.get(AdminAccount, admin_id)
        assert a is not None
        secret, _ = operator_mfa.start_enrollment(a)
        operator_mfa.confirm_enrollment(a, totp.code_at(secret, totp.current_step()))
        await db.commit()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await _login(client, email, totp.code_at(secret, totp.current_step() + 1))
        auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
        monkeypatch.setattr(get_settings(), "operator_mfa_required", True)
        r = await client.post("/admin/auth/mfa/disable", headers=auth, json={"code": "000000"})
        assert r.status_code == 409


# --- CLI bootstrap ---------------------------------------------------------------

async def test_cli_create_operator_enrolls_mfa_and_audits(monkeypatch, capsys):
    email = f"cli-op-{unique_int()}@example.com"
    monkeypatch.setattr(get_settings(), "operator_mfa_required", True)
    seen: dict[str, str] = {}
    real_start = operator_mfa.start_enrollment

    def capture_start(admin):
        secret, uri = real_start(admin)
        seen["secret"] = secret
        return secret, uri

    monkeypatch.setattr(operator_mfa, "start_enrollment", capture_start)
    answers = iter([email, "CLI Operator"])

    def fake_input(prompt=""):
        if "6-digit" in prompt:
            return totp.code_at(seen["secret"], totp.current_step())
        return next(answers)

    monkeypatch.setattr("builtins.input", fake_input)
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": "Str0ng-operator-pass!")

    try:
        assert await cli.create_operator() == 0
        out = capsys.readouterr().out
        assert "Recovery codes" in out and "Str0ng-operator-pass!" not in out
        async with AsyncSessionLocal() as db:
            admin = (await db.execute(select(AdminAccount).where(AdminAccount.email == email))).scalar_one()
            assert admin.mfa_enabled_at is not None
            actions = await _actions(admin.id)
        assert {"admin.created", "admin.mfa_enabled"} <= set(actions)
    finally:
        async with AsyncSessionLocal() as db:
            ids = [str(i) for i in (await db.execute(select(AdminAccount.id).where(AdminAccount.email == email))).scalars()]
            for i in ids:
                await db.execute(text("DELETE FROM audit_log_entries WHERE entity_id = :id"), {"id": i})
            await db.execute(text("DELETE FROM admin_accounts WHERE email = :e"), {"e": email})
            await db.commit()


async def test_cli_wrong_codes_create_nothing(monkeypatch):
    email = f"cli-bad-{unique_int()}@example.com"
    monkeypatch.setattr(get_settings(), "operator_mfa_required", True)
    answers = iter([email, ""])
    monkeypatch.setattr("builtins.input", lambda prompt="": "000000" if "6-digit" in prompt else next(answers))
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": "Str0ng-operator-pass!")
    assert await cli.create_operator() == 1
    async with AsyncSessionLocal() as db:
        assert (await db.execute(select(AdminAccount).where(AdminAccount.email == email))).scalar_one_or_none() is None
