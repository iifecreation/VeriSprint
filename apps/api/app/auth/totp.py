"""
Time-based one-time passwords (RFC 6238, HMAC-SHA1, 6 digits, 30 s) for
operator MFA (acceptance R07). Standard library only, so it works with any
authenticator app (Google Authenticator, 1Password, Authy, ...).

Secrets are stored encrypted (app/auth/secrets_crypto.py). Each accepted code
records its time step so the same code can't be replayed; recovery codes are
stored as SHA-256 digests and consumed on use.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

PERIOD_SECONDS = 30
DIGITS = 6
# Accept one step either side for clock drift (RFC 6238 §5.2).
DRIFT_STEPS = 1
RECOVERY_CODE_COUNT = 10
ISSUER = "VeriSprint Operator Console"


def generate_secret() -> str:
    """160-bit random secret, base32 without padding (what apps expect)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _key(secret: str) -> bytes:
    s = secret.strip().replace(" ", "").upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // PERIOD_SECONDS)


def verify(secret: str, code: str, *, last_used_step: int | None, now: float | None = None) -> int | None:
    """Return the matched time step, or None. Steps at or before
    `last_used_step` are rejected so a code works at most once."""
    candidate = "".join(ch for ch in code if ch.isdigit())
    if len(candidate) != DIGITS:
        return None
    step = current_step(now)
    for s in range(step - DRIFT_STEPS, step + DRIFT_STEPS + 1):
        if last_used_step is not None and s <= last_used_step:
            continue
        if hmac.compare_digest(code_at(secret, s), candidate):
            return s
    return None


def provisioning_uri(secret: str, account: str) -> str:
    """otpauth:// URI for authenticator apps (QR code or manual entry)."""
    label = quote(f"{ISSUER}:{account}")
    query = urlencode({"secret": secret, "issuer": ISSUER, "digits": DIGITS, "period": PERIOD_SECONDS})
    return f"otpauth://totp/{label}?{query}"


def generate_recovery_codes() -> list[str]:
    return [f"{secrets.token_hex(4)}-{secrets.token_hex(4)}" for _ in range(RECOVERY_CODE_COUNT)]


def hash_recovery_code(code: str) -> str:
    return hashlib.sha256(code.strip().lower().encode("utf-8")).hexdigest()


def consume_recovery_code(stored_hashes: list[str], code: str) -> list[str] | None:
    """Return the remaining hashes if `code` matched one, else None."""
    digest = hash_recovery_code(code)
    for h in stored_hashes:
        if hmac.compare_digest(h, digest):
            return [x for x in stored_hashes if x != h]
    return None
