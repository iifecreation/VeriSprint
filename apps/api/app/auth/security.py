"""
Password hashing and JWT issuance/verification. Pure logic — no FastAPI or DB
imports here; see app/auth/dependencies.py for the request-scoped wiring.

Token design (spec Section 6):
  - Access tokens are short-lived (default 15 min) and carry `workspace_id` +
    `role` directly, so every request can be authorized without a DB round
    trip for the common case.
  - Refresh tokens are long-lived (default 30 days), opaque beyond their type,
    and are re-checked against `User.token_version` on every use — bumping
    that column (password change, role change, admin-forced logout)
    invalidates every outstanding refresh token instantly without a
    denylist table.
"""
import base64
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import bcrypt
import jwt

from app.config import get_settings

settings = get_settings()

TokenType = Literal["access", "refresh", "admin_access", "admin_refresh"]


class TokenError(Exception):
    """Raised for any invalid/expired/malformed/wrong-type token. Callers (FastAPI
    dependencies) catch this once and turn it into a 401 — never a 500."""


def _prehash(password: str) -> bytes:
    # bcrypt silently truncates input at 72 bytes, which would make any two
    # long passwords sharing a 72-byte prefix collide. Pre-hashing with SHA-256
    # first (a fixed 32-byte digest, hex-encoded to stay within bcrypt's ASCII
    # expectations) is the standard mitigation and preserves full password entropy.
    return hashlib.sha256(password.encode("utf-8")).hexdigest().encode("ascii")


def hash_api_token(token: str) -> str:
    """Digest for storing a random bearer token (MCP/agent, SCIM).

    Tokens are 256-bit `secrets.token_urlsafe` values, so a plain SHA-256 is
    sufficient: there is nothing to brute-force, unlike a password. Only the
    digest is stored; a database read no longer yields a working credential.
    """
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_prehash(password), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_prehash(password), password_hash.encode("ascii"))
    except (ValueError, TypeError):
        # Malformed/foreign hash format — never let this look like a match.
        return False


def _encode(claims: dict[str, Any]) -> str:
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def create_access_token(
    *,
    user_id: uuid.UUID,
    workspace_id: uuid.UUID | None,
    role: str,
    token_version: int,
    impersonated_by: uuid.UUID | None = None,
    auth_time: int | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user_id),
        "workspace_id": str(workspace_id) if workspace_id else None,
        "role": role,
        "tv": token_version,
        "type": "access",
        "iss": settings.jwt_issuer,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_ttl_minutes),
    }
    # Super-Admin "view as workspace" (Operator Console): the issued token's
    # `sub` is the real target user, so every existing authorization path
    # (ensure_workspace_access, user.workspace_id defaults) behaves exactly
    # as if that user were signed in — this claim is purely a traceability
    # marker, carried into every audit entry the impersonated session writes.
    if impersonated_by is not None:
        claims["impersonated_by"] = str(impersonated_by)
    # When the person last proved who they are (password, GitHub, SSO), in
    # epoch seconds. Carried unchanged through refreshes, so destructive
    # actions can ask for a recent sign-in (R10).
    if auth_time is not None:
        claims["auth_time"] = int(auth_time)
    return _encode(claims)


def create_refresh_token(
    *,
    user_id: uuid.UUID,
    token_version: int,
    jti: str | None = None,
    family_id: uuid.UUID | None = None,
    auth_time: int | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user_id),
        "tv": token_version,
        "type": "refresh",
        "jti": jti or str(uuid.uuid4()),
        "fid": str(family_id or uuid.uuid4()),
        "iss": settings.jwt_issuer,
        "iat": now,
        "exp": now + timedelta(days=settings.jwt_refresh_ttl_days),
    }
    if auth_time is not None:
        claims["auth_time"] = int(auth_time)
    return _encode(claims)


def create_token_pair(
    *,
    user_id: uuid.UUID,
    workspace_id: uuid.UUID | None,
    role: str,
    token_version: int,
    refresh_jti: str | None = None,
    family_id: uuid.UUID | None = None,
    auth_time: int | None = None,
) -> dict[str, Any]:
    return {
        "access_token": create_access_token(user_id=user_id, workspace_id=workspace_id, role=role,
                                            token_version=token_version, auth_time=auth_time),
        "refresh_token": create_refresh_token(
            user_id=user_id, token_version=token_version, jti=refresh_jti, family_id=family_id, auth_time=auth_time
        ),
        "token_type": "bearer",
        "expires_in": settings.jwt_access_ttl_minutes * 60,
    }


# --- Operator Console (apps/admin) tokens -------------------------------------
# Distinct `type` claims ("admin_access"/"admin_refresh") rather than the
# customer "access"/"refresh" — decode_token's expected_type check alone
# means an admin token is never accepted by get_current_user (customer auth)
# and a customer token is never accepted by get_current_admin, even though
# both are signed with the same JWT_SECRET. See AdminAccount's docstring.


def create_admin_access_token(*, admin_id: uuid.UUID, token_version: int) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(admin_id),
        "tv": token_version,
        "type": "admin_access",
        "iss": settings.jwt_issuer,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_ttl_minutes),
    }
    return _encode(claims)


def create_admin_refresh_token(
    *,
    admin_id: uuid.UUID,
    token_version: int,
    jti: str | None = None,
    family_id: uuid.UUID | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(admin_id),
        "tv": token_version,
        "type": "admin_refresh",
        "jti": jti or str(uuid.uuid4()),
        "fid": str(family_id or uuid.uuid4()),
        "iss": settings.jwt_issuer,
        "iat": now,
        "exp": now + timedelta(days=settings.jwt_refresh_ttl_days),
    }
    return _encode(claims)


def create_admin_token_pair(
    *,
    admin_id: uuid.UUID,
    token_version: int,
    refresh_jti: str | None = None,
    family_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    return {
        "access_token": create_admin_access_token(admin_id=admin_id, token_version=token_version),
        "refresh_token": create_admin_refresh_token(
            admin_id=admin_id, token_version=token_version, jti=refresh_jti, family_id=family_id
        ),
        "token_type": "bearer",
        "expires_in": settings.jwt_access_ttl_minutes * 60,
    }


def decode_token(token: str, *, expected_type: TokenType) -> dict[str, Any]:
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], issuer=settings.jwt_issuer)
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("Token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("Invalid token") from exc

    if claims.get("type") != expected_type:
        raise TokenError(f"Expected a {expected_type} token")
    return claims


ActionPurpose = Literal["invite", "password_reset"]

_ACTION_TTL = {"invite": timedelta(days=7), "password_reset": timedelta(hours=1)}


def create_action_token(*, user_id: uuid.UUID, purpose: ActionPurpose, token_version: int) -> str:
    """A one-shot, emailed link token (invite / password reset) — not an access
    token, so it's never accepted by `get_current_user`. Embeds `token_version`
    so it's naturally invalidated the moment it's used (set-password bumps
    token_version) or the account is otherwise revoked in the meantime."""
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user_id),
        "tv": token_version,
        "type": "action",
        "purpose": purpose,
        "iss": settings.jwt_issuer,
        "iat": now,
        "exp": now + _ACTION_TTL[purpose],
    }
    return _encode(claims)


def decode_action_token(token: str, *, expected_purpose: ActionPurpose) -> dict[str, Any]:
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], issuer=settings.jwt_issuer)
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("This link has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("Invalid link") from exc

    if claims.get("type") != "action" or claims.get("purpose") != expected_purpose:
        raise TokenError("Invalid link")
    return claims


def generate_pkce_pair() -> tuple[str, str]:
    """Return (code_verifier, code_challenge) per RFC 7636 (S256)."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(40)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def create_oauth_state_token(payload: dict[str, Any], *, ttl_seconds: int = 600) -> str:
    """Sign an ephemeral OAuth/OIDC state + PKCE verifier payload for an HttpOnly cookie."""
    now = datetime.now(timezone.utc)
    claims = {
        **payload,
        "type": "oauth_state",
        "iat": now,
        "exp": now + timedelta(seconds=ttl_seconds),
    }
    return jwt.encode(claims, settings.session_secret, algorithm="HS256")


def decode_oauth_state_token(token: str) -> dict[str, Any]:
    claims = jwt.decode(token, settings.session_secret, algorithms=["HS256"])
    if claims.get("type") != "oauth_state":
        raise TokenError("Invalid OAuth state token")
    return claims
