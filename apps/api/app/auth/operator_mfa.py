"""Operator MFA state changes, shared by the API (routers/admin_auth.py) and
the bootstrap CLI (app/cli.py), so both enroll, verify and audit the same way."""
from datetime import datetime, timezone

from app.auth import totp
from app.auth.secrets_crypto import decrypt_secret, encrypt_secret
from app.db.models import AdminAccount


def has_mfa(admin: AdminAccount) -> bool:
    return admin.mfa_enabled_at is not None and bool(admin.mfa_secret)


def start_enrollment(admin: AdminAccount) -> tuple[str, str]:
    """Create a pending secret; returns (secret, otpauth URI). Nothing is
    enforced until confirm_enrollment() sees a code from it."""
    secret = totp.generate_secret()
    admin.mfa_pending_secret = encrypt_secret(secret)
    return secret, totp.provisioning_uri(secret, admin.email)


def confirm_enrollment(admin: AdminAccount, code: str) -> list[str] | None:
    """Activate the pending secret if `code` matches it; returns the plaintext
    recovery codes (shown once) or None."""
    if not admin.mfa_pending_secret:
        return None
    secret = decrypt_secret(admin.mfa_pending_secret)
    step = totp.verify(secret, code, last_used_step=None)
    if step is None:
        return None
    codes = totp.generate_recovery_codes()
    admin.mfa_secret = encrypt_secret(secret)
    admin.mfa_pending_secret = None
    admin.mfa_enabled_at = datetime.now(timezone.utc)
    admin.mfa_last_step = step
    admin.mfa_recovery_hashes = [totp.hash_recovery_code(c) for c in codes]
    return codes


def verify_second_factor(admin: AdminAccount, code: str) -> str | None:
    """Check an authenticator or recovery code. Returns "totp" or "recovery"
    on success (and records it so it can't be reused), else None."""
    if not has_mfa(admin) or not code:
        return None
    assert admin.mfa_secret is not None
    step = totp.verify(decrypt_secret(admin.mfa_secret), code, last_used_step=admin.mfa_last_step)
    if step is not None:
        admin.mfa_last_step = step
        return "totp"
    remaining = totp.consume_recovery_code(list(admin.mfa_recovery_hashes or []), code)
    if remaining is not None:
        admin.mfa_recovery_hashes = remaining
        return "recovery"
    return None


def disable(admin: AdminAccount) -> None:
    admin.mfa_secret = None
    admin.mfa_pending_secret = None
    admin.mfa_enabled_at = None
    admin.mfa_last_step = None
    admin.mfa_recovery_hashes = []
