"""
Operator Console (apps/admin) auth — deliberately its own login/refresh/
logout/me, separate from app/routers/auth.py's customer-facing endpoints.
Issues `admin_access`/`admin_refresh` tokens (app/auth/security.py) against
the `AdminAccount` table, never the customer `users` table — see
AdminAccount's docstring in app/db/models.py for why.

No self-serve signup, no OAuth, no invite flow: an AdminAccount is
provisioned directly (e.g. a one-off script / future operator-of-operators
tooling), matching the "operator accounts are provisioned directly" copy
already on the Operator Console's own login page.
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit
from app.auth.dependencies import get_current_admin
from app.auth.rate_limit import client_ip, enforce_rate_limit
from app.auth.refresh import (
    ADMIN_REFRESH_COOKIE,
    clear_refresh_cookie,
    issue_admin_token_pair,
    revoke_subject_refresh_tokens,
    rotate_admin_refresh_token,
    set_refresh_cookie,
)
from app.auth.security import TokenError, decode_token, verify_password
from app.db.models import AdminAccount
from app.db.session import get_db
from app.auth import operator_mfa
from app.config import get_settings
from app.schemas import (
    AdminAccountOut,
    AdminLoginRequest,
    AdminMfaCodeRequest,
    AdminMfaConfirmOut,
    AdminMfaSetupOut,
    AdminTokenPair,
    RefreshRequest,
)

# Machine-readable `detail` values the Operator Console branches on.
MFA_REQUIRED = "mfa_required"
MFA_INVALID = "mfa_invalid"
MFA_ENROLLMENT_REQUIRED = "mfa_enrollment_required"

router = APIRouter(prefix="/admin/auth", tags=["admin-auth"])


@router.post("/login", response_model=AdminTokenPair)
async def admin_login(
    payload: AdminLoginRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)
) -> AdminTokenPair:
    # Same dual-window discipline as the customer login (app/routers/auth.py)
    # — operator accounts are at least as attractive a brute-force target.
    await enforce_rate_limit(key=f"ratelimit:admin_login:ip:{client_ip(request)}", max_attempts=20, window_seconds=300)
    await enforce_rate_limit(key=f"ratelimit:admin_login:email:{payload.email.lower()}", max_attempts=10, window_seconds=900)

    result = await db.execute(select(AdminAccount).where(AdminAccount.email == payload.email))
    admin = result.scalar_one_or_none()
    if admin is None or not admin.is_active or not verify_password(payload.password, admin.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    # Second factor (R07). Checked only after the password, under the same
    # rate limits, so codes can't be brute-forced either.
    second_factor = None
    if operator_mfa.has_mfa(admin):
        if not payload.otp:
            raise HTTPException(status_code=401, detail=MFA_REQUIRED)
        second_factor = operator_mfa.verify_second_factor(admin, payload.otp)
        if second_factor is None:
            await record_audit(
                db, actor=admin.email, action="admin.mfa_failed", entity_type="admin_account", entity_id=str(admin.id)
            )
            await db.commit()
            raise HTTPException(status_code=401, detail=MFA_INVALID)
    elif get_settings().operator_mfa_enforced:
        raise HTTPException(status_code=403, detail=MFA_ENROLLMENT_REQUIRED)

    if second_factor == "recovery":
        await record_audit(
            db, actor=admin.email, action="admin.mfa_recovery_code_used", entity_type="admin_account",
            entity_id=str(admin.id), after={"recovery_codes_left": len(admin.mfa_recovery_hashes or [])},
        )
    admin.last_login_at = datetime.now(timezone.utc)
    await record_audit(db, actor=admin.email, action="admin.logged_in", entity_type="admin_account", entity_id=str(admin.id))
    pair = await issue_admin_token_pair(db, admin)
    await db.commit()
    await db.refresh(admin)
    set_refresh_cookie(response, name=ADMIN_REFRESH_COOKIE, token=pair["refresh_token"], path="/admin/auth")
    return AdminTokenPair(**pair, admin=AdminAccountOut.model_validate(admin))


@router.post("/session", response_model=AdminTokenPair)
async def admin_session_refresh(
    request: Request, response: Response, db: AsyncSession = Depends(get_db)
) -> AdminTokenPair:
    """Operator Console session bootstrap/refresh using only the httpOnly `verisprint_admin_refresh` cookie."""
    refresh_token = request.cookies.get(ADMIN_REFRESH_COOKIE)
    if not refresh_token:
        raise HTTPException(status_code=401, detail="No admin refresh session cookie")
    admin, pair = await rotate_admin_refresh_token(db, refresh_token)
    set_refresh_cookie(response, name=ADMIN_REFRESH_COOKIE, token=pair["refresh_token"], path="/admin/auth")
    return AdminTokenPair(**pair, admin=AdminAccountOut.model_validate(admin))


@router.post("/refresh", response_model=AdminTokenPair)
async def admin_refresh(
    payload: RefreshRequest, response: Response, db: AsyncSession = Depends(get_db)
) -> AdminTokenPair:
    admin, pair = await rotate_admin_refresh_token(db, payload.refresh_token)
    set_refresh_cookie(response, name=ADMIN_REFRESH_COOKIE, token=pair["refresh_token"], path="/admin/auth")
    return AdminTokenPair(**pair, admin=AdminAccountOut.model_validate(admin))


async def _no_admin() -> AdminAccount | None:
    return None


@router.post("/logout")
async def admin_logout(
    request: Request,
    response: Response,
    admin: AdminAccount | None = Depends(_no_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Revoke operator session via explicit `admin`, Bearer token, or `verisprint_admin_refresh` cookie."""
    resolved = admin
    if resolved is None:
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header.split(" ", 1)[1].strip()
            try:
                claims = decode_token(token, expected_type="admin_access")
                candidate = await db.get(AdminAccount, uuid.UUID(claims["sub"]))
                if candidate is not None and candidate.is_active and claims.get("tv") == candidate.token_version:
                    resolved = candidate
            except (TokenError, ValueError):
                pass

    if resolved is None:
        cookie_token = request.cookies.get(ADMIN_REFRESH_COOKIE)
        if cookie_token:
            try:
                claims = decode_token(cookie_token, expected_type="admin_refresh")
                candidate = await db.get(AdminAccount, uuid.UUID(claims["sub"]))
                if candidate is not None and candidate.is_active and claims.get("tv") == candidate.token_version:
                    resolved = candidate
            except (TokenError, ValueError):
                pass

    if resolved is not None:
        resolved.token_version += 1  # instantly revokes this and every other outstanding admin token
        await revoke_subject_refresh_tokens(db, subject_type="admin", subject_id=resolved.id)
        await record_audit(
            db, actor=resolved.email, action="admin.logged_out", entity_type="admin_account", entity_id=str(resolved.id)
        )
        await db.commit()

    clear_refresh_cookie(response, name=ADMIN_REFRESH_COOKIE, path="/admin/auth")
    return {"ok": True}


@router.get("/me", response_model=AdminAccountOut)
async def admin_me(admin: AdminAccount = Depends(get_current_admin)) -> AdminAccount:
    return admin


@router.post("/mfa/setup", response_model=AdminMfaSetupOut)
async def admin_mfa_setup(
    admin: AdminAccount = Depends(get_current_admin), db: AsyncSession = Depends(get_db)
) -> AdminMfaSetupOut:
    """Start (or restart) enrollment: a new pending secret for an authenticator
    app. MFA is not enforced until /mfa/confirm sees a valid code from it."""
    if operator_mfa.has_mfa(admin):
        raise HTTPException(status_code=409, detail="MFA is already enabled for this account")
    secret, uri = operator_mfa.start_enrollment(admin)
    await db.commit()
    return AdminMfaSetupOut(secret=secret, otpauth_uri=uri)


@router.post("/mfa/confirm", response_model=AdminMfaConfirmOut)
async def admin_mfa_confirm(
    payload: AdminMfaCodeRequest,
    admin: AdminAccount = Depends(get_current_admin), db: AsyncSession = Depends(get_db),
) -> AdminMfaConfirmOut:
    await enforce_rate_limit(key=f"ratelimit:admin_mfa:{admin.id}", max_attempts=10, window_seconds=900)
    if operator_mfa.has_mfa(admin):
        raise HTTPException(status_code=409, detail="MFA is already enabled for this account")
    codes = operator_mfa.confirm_enrollment(admin, payload.code)
    if codes is None:
        raise HTTPException(status_code=400, detail="That code doesn't match. Check your authenticator app's clock and try again.")
    await record_audit(db, actor=admin.email, action="admin.mfa_enabled", entity_type="admin_account", entity_id=str(admin.id))
    await db.commit()
    return AdminMfaConfirmOut(recovery_codes=codes)


@router.post("/mfa/disable")
async def admin_mfa_disable(
    payload: AdminMfaCodeRequest,
    admin: AdminAccount = Depends(get_current_admin), db: AsyncSession = Depends(get_db),
) -> dict:
    """Turn MFA off (needs a current code). Refused where MFA is mandatory."""
    if get_settings().operator_mfa_enforced:
        raise HTTPException(status_code=409, detail="MFA is mandatory in this environment and can't be turned off")
    await enforce_rate_limit(key=f"ratelimit:admin_mfa:{admin.id}", max_attempts=10, window_seconds=900)
    if not operator_mfa.has_mfa(admin):
        raise HTTPException(status_code=409, detail="MFA isn't enabled for this account")
    if operator_mfa.verify_second_factor(admin, payload.code) is None:
        raise HTTPException(status_code=400, detail="That code doesn't match")
    operator_mfa.disable(admin)
    await record_audit(db, actor=admin.email, action="admin.mfa_disabled", entity_type="admin_account", entity_id=str(admin.id))
    await db.commit()
    return {"ok": True}
