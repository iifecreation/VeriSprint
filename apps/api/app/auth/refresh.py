"""
Single-use refresh token persistence and family-level reuse detection.

Every issued refresh token gets a `RefreshToken` row sharing a `family_id`.
Rotating a refresh token marks the previous `jti` as `used_at = now` and
creates a successor in the same family. If an already-used `jti` is ever
presented again (replay), the entire family is revoked immediately and a 401
is raised.
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import (
    TokenError,
    create_admin_token_pair,
    create_token_pair,
    decode_token,
)
from app.config import get_settings, is_production_like
from app.db.models import AdminAccount, RefreshToken, User

settings = get_settings()

USER_REFRESH_COOKIE = "verisprint_refresh"
ADMIN_REFRESH_COOKIE = "verisprint_admin_refresh"


def set_refresh_cookie(response: Response, *, name: str, token: str, path: str) -> None:
    response.set_cookie(
        key=name,
        value=token,
        httponly=True,
        secure=is_production_like(settings.env),
        samesite="lax",
        path=path,
        max_age=settings.jwt_refresh_ttl_days * 86400,
    )


def clear_refresh_cookie(response: Response, *, name: str, path: str) -> None:
    response.delete_cookie(key=name, path=path, httponly=True, samesite="lax")


async def _record_refresh_token(
    db: AsyncSession,
    *,
    jti: str,
    family_id: uuid.UUID,
    subject_type: str,
    subject_id: uuid.UUID,
) -> None:
    db.add(
        RefreshToken(
            jti=jti,
            family_id=family_id,
            subject_type=subject_type,
            subject_id=subject_id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.jwt_refresh_ttl_days),
        )
    )


async def issue_user_token_pair(
    db: AsyncSession, user: User, *, family_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """Create a token pair for `user` after a sign-in and register its refresh
    `jti` in `db`. Every caller is a fresh sign-in, so auth_time is now."""
    fid = family_id or uuid.uuid4()
    jti = str(uuid.uuid4())
    await _record_refresh_token(db, jti=jti, family_id=fid, subject_type="user", subject_id=user.id)
    return create_token_pair(
        user_id=user.id,
        workspace_id=user.workspace_id,
        role=user.role.value,
        token_version=user.token_version,
        refresh_jti=jti,
        family_id=fid,
        auth_time=int(datetime.now(timezone.utc).timestamp()),
    )


async def issue_admin_token_pair(
    db: AsyncSession, admin: AdminAccount, *, family_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """Create a token pair for `admin` and register its refresh `jti` in `db`."""
    fid = family_id or uuid.uuid4()
    jti = str(uuid.uuid4())
    await _record_refresh_token(db, jti=jti, family_id=fid, subject_type="admin", subject_id=admin.id)
    return create_admin_token_pair(
        admin_id=admin.id,
        token_version=admin.token_version,
        refresh_jti=jti,
        family_id=fid,
    )


async def revoke_subject_refresh_tokens(
    db: AsyncSession, *, subject_type: str, subject_id: uuid.UUID
) -> None:
    """Revoke all active refresh token families belonging to a user or admin."""
    now = datetime.now(timezone.utc)
    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.subject_type == subject_type,
            RefreshToken.subject_id == subject_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )


# How long after rotation the previous refresh token may be presented again
# as a retry (see _consume_and_rotate). Short, only while its replacement is
# unused, and only for customer users; operator (admin) tokens stay strict.
# Any other replay still revokes the whole family.
REUSE_GRACE = timedelta(seconds=20)


async def _consume_and_rotate(
    db: AsyncSession, *, claims: dict[str, Any], subject_type: str, subject_id: uuid.UUID,
    allow_retry: bool = False,
) -> tuple[uuid.UUID, str]:
    jti = claims.get("jti")
    if not jti:
        raise HTTPException(status_code=401, detail="Refresh token has been revoked")

    result = await db.execute(
        select(RefreshToken)
        .where(RefreshToken.jti == jti, RefreshToken.subject_type == subject_type, RefreshToken.subject_id == subject_id)
        .with_for_update()
    )
    row = result.scalar_one_or_none()
    now = datetime.now(timezone.utc)

    if row is None or row.revoked_at is not None or row.expires_at <= now:
        raise HTTPException(status_code=401, detail="Refresh token has been revoked")

    if allow_retry and row.used_at is not None and row.replaced_by_jti and now - row.used_at <= REUSE_GRACE:
        # A client retry, not theft: the browser dropped the previous response
        # (e.g. the page reloaded mid-refresh) so it never stored the new cookie.
        # Allowed only while the replacement has never been used; the unused
        # replacement is revoked so a single live token remains.
        successor = (await db.execute(
            select(RefreshToken).where(RefreshToken.jti == row.replaced_by_jti).with_for_update())).scalar_one_or_none()
        if successor is not None and successor.used_at is None and successor.revoked_at is None:
            successor.revoked_at = now
            new_jti = str(uuid.uuid4())
            row.replaced_by_jti = new_jti
            return row.family_id, new_jti

    if row.used_at is not None:
        # Replay of an already-rotated token: revoke the entire token family.
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await db.commit()
        raise HTTPException(status_code=401, detail="Refresh token reuse detected — session revoked")

    new_jti = str(uuid.uuid4())
    row.used_at = now
    row.replaced_by_jti = new_jti
    return row.family_id, new_jti


async def rotate_user_refresh_token(db: AsyncSession, refresh_token: str) -> tuple[User, dict[str, Any]]:
    try:
        claims = decode_token(refresh_token, expected_type="refresh")
    except TokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    user = await db.get(User, uuid.UUID(claims["sub"]))
    if user is None or claims.get("tv") != user.token_version:
        raise HTTPException(status_code=401, detail="Refresh token has been revoked")

    family_id, new_jti = await _consume_and_rotate(db, claims=claims, subject_type="user", subject_id=user.id,
                                                   allow_retry=True)
    await _record_refresh_token(db, jti=new_jti, family_id=family_id, subject_type="user", subject_id=user.id)
    await db.commit()
    pair = create_token_pair(
        user_id=user.id,
        workspace_id=user.workspace_id,
        role=user.role.value,
        token_version=user.token_version,
        refresh_jti=new_jti,
        family_id=family_id,
        auth_time=claims.get("auth_time"),  # a refresh is not a sign-in
    )
    return user, pair


async def rotate_admin_refresh_token(db: AsyncSession, refresh_token: str) -> tuple[AdminAccount, dict[str, Any]]:
    try:
        claims = decode_token(refresh_token, expected_type="admin_refresh")
    except TokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    admin = await db.get(AdminAccount, uuid.UUID(claims["sub"]))
    if admin is None or not admin.is_active or claims.get("tv") != admin.token_version:
        raise HTTPException(status_code=401, detail="Refresh token has been revoked")

    family_id, new_jti = await _consume_and_rotate(db, claims=claims, subject_type="admin", subject_id=admin.id)
    await _record_refresh_token(db, jti=new_jti, family_id=family_id, subject_type="admin", subject_id=admin.id)
    await db.commit()
    pair = create_admin_token_pair(
        admin_id=admin.id,
        token_version=admin.token_version,
        refresh_jti=new_jti,
        family_id=family_id,
    )
    return admin, pair
