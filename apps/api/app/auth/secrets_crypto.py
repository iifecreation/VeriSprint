"""
Application-layer encryption at rest for stored credentials (SSO client secrets,
workspace integration tokens/keys).

Uses Fernet (AES-128-CBC + HMAC-SHA256) with `ENCRYPTION_KEY` when provided,
or a deterministic HKDF-SHA256 key derived from `SESSION_SECRET` (which
production config validation enforces to be >= 32 bytes and non-default).
Ciphertext values are prefixed with `enc:v1:` so decryption remains backward-
compatible with pre-existing plaintext rows or test fixtures.
"""
import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.config import get_settings

_PREFIX = "enc:v1:"
_SECRET_KEY_SUBSTRINGS = ("token", "secret", "key", "password")


@lru_cache
def _fernet_for_secret(raw_key: str, fallback_secret: str) -> Fernet:
    if raw_key:
        # Accept either a standard 44-char urlsafe-base64 Fernet key or derive
        # a 32-byte key from an arbitrary passphrase.
        try:
            return Fernet(raw_key.encode("utf-8"))
        except Exception:
            derived = base64.urlsafe_b64encode(hashlib.sha256(raw_key.encode("utf-8")).digest())
            return Fernet(derived)

    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"verisprint-secrets-salt-v1",
        info=b"verisprint:secrets-at-rest:v1",
    )
    key_bytes = hkdf.derive(fallback_secret.encode("utf-8"))
    return Fernet(base64.urlsafe_b64encode(key_bytes))


def _get_fernet() -> Fernet:
    settings = get_settings()
    return _fernet_for_secret(settings.encryption_key, settings.session_secret)


def is_encrypted(value: str) -> bool:
    return value.startswith(_PREFIX)


def encrypt_secret(plaintext: str) -> str:
    if not plaintext or is_encrypted(plaintext):
        return plaintext
    token = _get_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")
    return f"{_PREFIX}{token}"


def decrypt_secret(stored: str) -> str:
    if not stored or not is_encrypted(stored):
        return stored
    raw = stored[len(_PREFIX) :]
    try:
        return _get_fernet().decrypt(raw.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored secret — check ENCRYPTION_KEY / SESSION_SECRET") from exc


def encrypt_config_secrets(config: dict) -> dict:
    out = {}
    for k, v in config.items():
        if isinstance(v, str) and any(s in k.lower() for s in _SECRET_KEY_SUBSTRINGS):
            out[k] = encrypt_secret(v)
        else:
            out[k] = v
    return out


def decrypt_config_secrets(config: dict) -> dict:
    out = {}
    for k, v in config.items():
        if isinstance(v, str) and is_encrypted(v):
            out[k] = decrypt_secret(v)
        else:
            out[k] = v
    return out
