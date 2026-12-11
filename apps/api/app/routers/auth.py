"""
Auth service (spec Section 6): GitHub OAuth (primary), email/password
(fallback), invites, password reset, and the JWT session endpoints every
other router will depend on once task #23 retrofits RBAC onto them.

Two identity paths converge on the same `User` row and the same token
issuance (`app.auth.security.create_token_pair`):
  - GitHub OAuth (`/auth/github/*`) — the primary path; `_link_workspace`
    best-effort-attaches a first-time user to a workspace they installed the
    App for, or a GitHub org they belong to that already has one.
  - Email/password (`/auth/login`) — the fallback path (spec: "email/password
    as fallback"), reachable only via an invite (`/auth/invite`) issued by a
    workspace admin, or self-service password reset for an existing account.

Redirect-based flows (OAuth/SSO) hand the token pair to the SPA via a URL
*fragment* (`#access_token=...`) rather than a query string — fragments never
reach the server or access logs.
"""
import asyncio
import hmac
import logging
import secrets
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_audit, record_audit_for_user
from app.auth.dependencies import ensure_workspace_access, get_current_user, require_role
from app.auth.rate_limit import client_ip, enforce_rate_limit
from app.auth.refresh import (
    USER_REFRESH_COOKIE,
    clear_refresh_cookie,
    issue_user_token_pair,
    revoke_subject_refresh_tokens,
    rotate_user_refresh_token,
    set_refresh_cookie,
)
from app.auth.security import (
    TokenError,
    create_action_token,
    create_oauth_state_token,
    decode_action_token,
    decode_oauth_state_token,
    decode_token,
    generate_pkce_pair,
    hash_password,
    verify_password,
)
from app.config import get_settings, is_production_like
from app.db.models import User, UserRole, Workspace
from app.db.session import get_db
from app.public_errors import unavailable
from app.integrations.email_client import send_email
from app.schemas import (
    ChangeRoleRequest,
    InviteUserRequest,
    LoginRequest,
    RefreshRequest,
    RequestPasswordResetRequest,
    SetPasswordRequest,
    TokenPair,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()
logger = logging.getLogger(__name__)

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"  # noqa: S105
GITHUB_USER_URL = "https://api.github.com/user"
GITHUB_ORGS_URL = "https://api.github.com/user/orgs"
GITHUB_OAUTH_STATE_COOKIE = "verisprint_gh_oauth_state"


def _redirect_with_tokens(pair: dict) -> RedirectResponse:
    # Only the short-lived access token goes into the URL fragment; the refresh
    # token is set as an httpOnly cookie on the redirect response.
    fragment = f"access_token={pair['access_token']}&expires_in={pair['expires_in']}"
    response = RedirectResponse(f"{settings.web_base_url}{settings.frontend_auth_callback_path}#{fragment}")
    set_refresh_cookie(response, name=USER_REFRESH_COOKIE, token=pair["refresh_token"], path="/auth")
    return response


async def _link_workspace_if_possible(db: AsyncSession, user: User, github_access_token: str) -> None:
    """Best-effort: attach a first-time GitHub-OAuth user to a workspace. Real
    lookups only — if nothing matches, `workspace_id` stays null and the user
    lands on a "waiting for a workspace" screen until a workspace admin
    invites them or they install the GitHub App themselves."""
    if user.workspace_id is not None:
        return

    result = await db.execute(select(Workspace).where(Workspace.account_login == user.github_login))
    workspace = result.scalar_one_or_none()
    if workspace is not None:
        user.workspace_id = workspace.id
        user.role = UserRole.OWNER if workspace.installed_by_user_id in (None, user.id) else UserRole.MANAGER
        return

    try:
        async with httpx.AsyncClient() as client:
            orgs_resp = await client.get(
                GITHUB_ORGS_URL, headers={"Authorization": f"Bearer {github_access_token}"}, timeout=20.0
            )
            orgs_resp.raise_for_status()
            org_logins = [org["login"] for org in orgs_resp.json()]
    except httpx.HTTPError:
        return  # GitHub API hiccup — leave unassigned rather than guess

    if not org_logins:
        return
    result = await db.execute(select(Workspace).where(Workspace.account_login.in_(org_logins)))
    matches = result.scalars().all()
    if len(matches) == 1:
        user.workspace_id = matches[0].id
        user.role = UserRole.DEVELOPER  # least-privilege; a workspace admin can promote


@router.get("/github/login")
async def github_login() -> RedirectResponse:
    state = secrets.token_urlsafe(24)
    code_verifier, code_challenge = generate_pkce_pair()
    params = httpx.QueryParams({
        "client_id": settings.github_client_id,
        "redirect_uri": f"{settings.api_base_url}/auth/github/callback",
        "scope": "read:user read:org",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    })
    response = RedirectResponse(f"{GITHUB_AUTHORIZE_URL}?{params}")
    response.set_cookie(
        GITHUB_OAUTH_STATE_COOKIE,
        create_oauth_state_token({"state": state, "code_verifier": code_verifier}),
        httponly=True,
        secure=is_production_like(settings.env),
        samesite="lax",
        max_age=600,
    )
    return response


@router.get("/github/callback")
async def github_callback(
    request: Request, code: str, state: str, db: AsyncSession = Depends(get_db)
) -> RedirectResponse:
    cookie = request.cookies.get(GITHUB_OAUTH_STATE_COOKIE)
    if not cookie:
        raise HTTPException(status_code=400, detail="Missing OAuth state cookie — restart the login flow")
    try:
        unpacked = decode_oauth_state_token(cookie)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state") from exc

    if not hmac.compare_digest(unpacked.get("state", ""), state):
        raise HTTPException(status_code=400, detail="OAuth state mismatch — possible CSRF, restart the login flow")

    try:
        async with httpx.AsyncClient() as client:
            token_resp = await client.post(
                GITHUB_TOKEN_URL,
                headers={"Accept": "application/json"},
                data={
                    "client_id": settings.github_client_id,
                    "client_secret": settings.github_client_secret,
                    "code": code,
                    "redirect_uri": f"{settings.api_base_url}/auth/github/callback",
                    "code_verifier": unpacked["code_verifier"],
                },
                timeout=20.0,
            )
            token_resp.raise_for_status()
            github_access_token = token_resp.json().get("access_token")
            if not github_access_token:
                raise HTTPException(status_code=400, detail="GitHub OAuth exchange failed")

            # Retry once on transient read/connect timeout fetching the GitHub profile.
            user_resp = None
            for attempt in range(2):
                try:
                    user_resp = await client.get(
                        GITHUB_USER_URL,
                        headers={"Authorization": f"Bearer {github_access_token}"},
                        timeout=20.0,
                    )
                    break
                except httpx.TimeoutException:
                    if attempt == 1:
                        raise
            assert user_resp is not None
            user_resp.raise_for_status()
            gh_user = user_resp.json()
    except httpx.HTTPError as exc:
        logger.warning("GitHub OAuth callback request failed: %s", exc)
        response = RedirectResponse(f"{settings.web_base_url}/login?error=github_unreachable")
        response.delete_cookie(GITHUB_OAUTH_STATE_COOKIE)
        return response

    result = await db.execute(select(User).where(User.github_id == gh_user["id"]))
    user = result.scalar_one_or_none()
    is_new = user is None
    if user is None:
        user = User(
            id=uuid.uuid4(),
            github_id=gh_user["id"],
            github_login=gh_user["login"],
            name=gh_user.get("name"),
            email=gh_user.get("email"),
            avatar_url=gh_user.get("avatar_url"),
        )
        db.add(user)
    else:
        user.github_login = gh_user["login"]
        user.name = gh_user.get("name") or user.name
        user.avatar_url = gh_user.get("avatar_url") or user.avatar_url

    await _link_workspace_if_possible(db, user, github_access_token)
    user.last_login_at = datetime.now(timezone.utc)
    await db.flush()
    await record_audit(
        db, actor=user.github_login or str(user.id), actor_user_id=user.id, workspace_id=user.workspace_id,
        action="user.signed_up" if is_new else "user.logged_in", entity_type="user", entity_id=str(user.id),
    )
    pair = await issue_user_token_pair(db, user)
    await db.commit()

    response = _redirect_with_tokens(pair)
    response.delete_cookie(GITHUB_OAUTH_STATE_COOKIE)
    return response


@router.post("/login", response_model=TokenPair)
async def login(
    payload: LoginRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)
) -> TokenPair:
    # Two windows: by IP (catches one attacker spraying many emails) and by
    # email (catches distributed brute force against one account) — either
    # one tripping is enough to block this attempt.
    await enforce_rate_limit(key=f"ratelimit:login:ip:{client_ip(request)}", max_attempts=20, window_seconds=300)
    await enforce_rate_limit(key=f"ratelimit:login:email:{payload.email.lower()}", max_attempts=10, window_seconds=900)

    result = await db.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()
    if user is None or user.password_hash is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    user.last_login_at = datetime.now(timezone.utc)
    await record_audit_for_user(db, user=user, action="user.logged_in", entity_type="user", entity_id=str(user.id))
    pair = await issue_user_token_pair(db, user)
    await db.commit()
    await db.refresh(user)
    set_refresh_cookie(response, name=USER_REFRESH_COOKIE, token=pair["refresh_token"], path="/auth")
    return TokenPair(**pair, user=UserOut.model_validate(user))


@router.post("/session", response_model=TokenPair)
async def session_refresh(request: Request, response: Response, db: AsyncSession = Depends(get_db)) -> TokenPair:
    """Browser session bootstrap/refresh using only the httpOnly `verisprint_refresh` cookie."""
    refresh_token = request.cookies.get(USER_REFRESH_COOKIE)
    if not refresh_token:
        raise HTTPException(status_code=401, detail="No refresh session cookie")
    user, pair = await rotate_user_refresh_token(db, refresh_token)
    set_refresh_cookie(response, name=USER_REFRESH_COOKIE, token=pair["refresh_token"], path="/auth")
    return TokenPair(**pair, user=UserOut.model_validate(user))


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    payload: RefreshRequest, response: Response, db: AsyncSession = Depends(get_db)
) -> TokenPair:
    user, pair = await rotate_user_refresh_token(db, payload.refresh_token)
    set_refresh_cookie(response, name=USER_REFRESH_COOKIE, token=pair["refresh_token"], path="/auth")
    return TokenPair(**pair, user=UserOut.model_validate(user))


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Revoke session via either Bearer access token or `verisprint_refresh` cookie."""
    user: User | None = None
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        try:
            claims = decode_token(token, expected_type="access")
            candidate = await db.get(User, uuid.UUID(claims["sub"]))
            if candidate is not None and claims.get("tv") == candidate.token_version:
                user = candidate
        except (TokenError, ValueError):
            pass

    if user is None:
        cookie_token = request.cookies.get(USER_REFRESH_COOKIE)
        if cookie_token:
            try:
                claims = decode_token(cookie_token, expected_type="refresh")
                candidate = await db.get(User, uuid.UUID(claims["sub"]))
                if candidate is not None and claims.get("tv") == candidate.token_version:
                    user = candidate
            except (TokenError, ValueError):
                pass

    if user is not None:
        user.token_version += 1  # instantly revokes this and every other outstanding token
        await revoke_subject_refresh_tokens(db, subject_type="user", subject_id=user.id)
        await record_audit_for_user(db, user=user, action="user.logged_out", entity_type="user", entity_id=str(user.id))
        await db.commit()

    clear_refresh_cookie(response, name=USER_REFRESH_COOKIE, path="/auth")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)


async def _ensure_owner_rules(
    db: AsyncSession, *, actor: User, target: User | None, new_role: UserRole | None, removing: bool = False
) -> None:
    """Owner protections (2.0 roles): only an owner may grant, change or
    remove the owner role or act on an owner, and a workspace must always keep
    at least one owner. 403 for permission, 409 for the last-owner state."""
    touches_owner = new_role == UserRole.OWNER or (target is not None and target.role == UserRole.OWNER)
    if touches_owner and actor.role != UserRole.OWNER:
        raise HTTPException(status_code=403, detail="Only a workspace owner can grant, change or remove the owner role")
    losing_owner = (
        target is not None
        and target.role == UserRole.OWNER
        and target.workspace_id is not None
        and (removing or (new_role is not None and new_role != UserRole.OWNER))
    )
    if losing_owner and target is not None:
        workspace_id = target.workspace_id
        owners = await db.execute(
            select(func.count()).select_from(User).where(User.workspace_id == workspace_id, User.role == UserRole.OWNER)
        )
        if owners.scalar_one() <= 1:
            raise HTTPException(
                status_code=409, detail="A workspace must keep at least one owner. Make someone else owner first."
            )


@router.post("/invite")
async def invite_user(
    payload: InviteUserRequest,
    inviter: User = Depends(require_role(UserRole.WORKSPACE_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if inviter.workspace_id is None:
        raise HTTPException(status_code=400, detail="Your account isn't attached to a workspace")
    try:
        role = UserRole(payload.role)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Unknown role: {payload.role}") from exc
    if role == UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Super Admin accounts can't be granted via workspace invites")

    result = await db.execute(select(User).where(User.email == payload.email))
    invitee = result.scalar_one_or_none()
    same_workspace_member = invitee is not None and invitee.workspace_id == inviter.workspace_id
    await _ensure_owner_rules(db, actor=inviter, target=invitee if same_workspace_member else None, new_role=role)
    if invitee is not None:
        if invitee.workspace_id is not None and invitee.workspace_id != inviter.workspace_id:
            raise HTTPException(status_code=409, detail="This person already belongs to another workspace")
        invitee.workspace_id = inviter.workspace_id
        invitee.role = role
        invitee.name = payload.name or invitee.name
    else:
        invitee = User(email=payload.email, name=payload.name, role=role, workspace_id=inviter.workspace_id)
        db.add(invitee)
    await db.flush()

    action_token = create_action_token(user_id=invitee.id, purpose="invite", token_version=invitee.token_version)
    invite_url = f"{settings.web_base_url}/accept-invite?token={action_token}"
    try:
        await asyncio.to_thread(
            send_email,
            to=payload.email,
            subject="You've been invited to VeriSprint",
            text=f"{inviter.name or inviter.github_login or inviter.email} invited you to their VeriSprint workspace.\n\nAccept: {invite_url}\n\nThis link expires in 7 days.",
        )
    except RuntimeError as exc:
        raise unavailable("Invitation email", exc) from exc
    await record_audit_for_user(
        db, user=inviter, action="user.invited", entity_type="user", entity_id=str(invitee.id),
        after={"email": payload.email, "role": role.value},
    )
    await db.commit()
    return {"ok": True, "email": payload.email}


@router.get("/users", response_model=list[UserOut])
async def list_workspace_users(
    admin: User = Depends(require_role(UserRole.WORKSPACE_ADMIN)), db: AsyncSession = Depends(get_db)
) -> list[User]:
    if admin.workspace_id is None:
        return []
    result = await db.execute(select(User).where(User.workspace_id == admin.workspace_id))
    return list(result.scalars().all())


@router.patch("/users/{user_id}/role")
async def change_user_role(
    user_id: uuid.UUID,
    payload: ChangeRoleRequest,
    admin: User = Depends(require_role(UserRole.WORKSPACE_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    target = await db.get(User, user_id)
    if target is None or target.workspace_id is None:
        raise HTTPException(status_code=404, detail="User not found")
    ensure_workspace_access(admin, target.workspace_id)

    try:
        new_role = UserRole(payload.role)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Unknown role: {payload.role}") from exc
    if new_role == UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Super Admin accounts can't be granted this way")
    if target.id == admin.id and new_role != admin.role:
        raise HTTPException(status_code=400, detail="You can't change your own role")
    await _ensure_owner_rules(db, actor=admin, target=target, new_role=new_role)

    before = {"role": target.role.value}
    target.role = new_role
    target.token_version += 1  # force re-login so the new role takes effect immediately, not after 15 min
    await revoke_subject_refresh_tokens(db, subject_type="user", subject_id=target.id)
    await record_audit_for_user(
        db, user=admin, action="user.role_changed", entity_type="user", entity_id=str(target.id),
        before=before, after={"role": new_role.value},
    )
    await db.commit()
    await db.refresh(target)
    return UserOut.model_validate(target)


@router.delete("/users/{user_id}")
async def remove_user_from_workspace(
    user_id: uuid.UUID,
    admin: User = Depends(require_role(UserRole.WORKSPACE_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    target = await db.get(User, user_id)
    if target is None or target.workspace_id is None:
        raise HTTPException(status_code=404, detail="User not found")
    ensure_workspace_access(admin, target.workspace_id)
    if target.id == admin.id:
        raise HTTPException(status_code=400, detail="You can't remove yourself")
    await _ensure_owner_rules(db, actor=admin, target=target, new_role=None, removing=True)

    before = {"workspace_id": str(target.workspace_id), "role": target.role.value}
    target.workspace_id = None
    target.token_version += 1  # instantly ends any of their active sessions
    await revoke_subject_refresh_tokens(db, subject_type="user", subject_id=target.id)
    await record_audit_for_user(
        db, user=admin, action="user.removed_from_workspace", entity_type="user", entity_id=str(target.id), before=before,
    )
    await db.commit()
    return {"ok": True}


@router.post("/accept-invite", response_model=TokenPair)
async def accept_invite(
    payload: SetPasswordRequest, response: Response, db: AsyncSession = Depends(get_db)
) -> TokenPair:
    try:
        claims = decode_action_token(payload.token, expected_purpose="invite")
    except TokenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = await db.get(User, uuid.UUID(claims["sub"]))
    if user is None or claims.get("tv") != user.token_version:
        raise HTTPException(status_code=400, detail="This invite link is no longer valid")

    user.password_hash = hash_password(payload.password)
    user.token_version += 1
    user.last_login_at = datetime.now(timezone.utc)
    await revoke_subject_refresh_tokens(db, subject_type="user", subject_id=user.id)
    await record_audit_for_user(db, user=user, action="user.accepted_invite", entity_type="user", entity_id=str(user.id))
    pair = await issue_user_token_pair(db, user)
    await db.commit()
    await db.refresh(user)
    set_refresh_cookie(response, name=USER_REFRESH_COOKIE, token=pair["refresh_token"], path="/auth")
    return TokenPair(**pair, user=UserOut.model_validate(user))


@router.post("/request-password-reset")
async def request_password_reset(payload: RequestPasswordResetRequest, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    # Tighter than login — each attempt sends a real email if the account
    # exists, so this doubles as spam/cost control, not just brute-force
    # protection.
    await enforce_rate_limit(key=f"ratelimit:pwreset:ip:{client_ip(request)}", max_attempts=5, window_seconds=3600)
    await enforce_rate_limit(key=f"ratelimit:pwreset:email:{payload.email.lower()}", max_attempts=3, window_seconds=3600)

    # A06: with no email provider configured nothing can be sent to anyone, so
    # say so instead of claiming a link went out. This is a server-wide fact and
    # reveals nothing about whether the address has an account.
    if not settings.resend_api_key:
        raise HTTPException(status_code=503, detail="Password reset by email isn't available on this server yet. "
                                                    "Ask your workspace admin to reset your access.")
    result = await db.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()
    if user is not None:
        action_token = create_action_token(user_id=user.id, purpose="password_reset", token_version=user.token_version)
        reset_url = f"{settings.web_base_url}/reset-password?token={action_token}"
        try:
            await asyncio.to_thread(
                send_email,
                to=payload.email,
                subject="Reset your VeriSprint password",
                text=f"Reset your password: {reset_url}\n\nThis link expires in 1 hour. If you didn't request this, ignore this email.",
            )
        except RuntimeError:
            # Don't reveal via a 503 that this email *did* match an account —
            # log server-side and keep the response uniform either way.
            logger.error("Password reset email failed to send (RESEND_API_KEY not configured?)")
    # Always the same response — don't reveal whether this email has an account.
    return {"ok": True, "message": "If that email has an account, a reset link was sent."}


@router.post("/reset-password", response_model=TokenPair)
async def reset_password(
    payload: SetPasswordRequest, response: Response, db: AsyncSession = Depends(get_db)
) -> TokenPair:
    try:
        claims = decode_action_token(payload.token, expected_purpose="password_reset")
    except TokenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = await db.get(User, uuid.UUID(claims["sub"]))
    if user is None or claims.get("tv") != user.token_version:
        raise HTTPException(status_code=400, detail="This reset link is no longer valid")

    user.password_hash = hash_password(payload.password)
    user.token_version += 1
    await revoke_subject_refresh_tokens(db, subject_type="user", subject_id=user.id)
    await record_audit_for_user(db, user=user, action="user.reset_password", entity_type="user", entity_id=str(user.id))
    pair = await issue_user_token_pair(db, user)
    await db.commit()
    await db.refresh(user)
    set_refresh_cookie(response, name=USER_REFRESH_COOKIE, token=pair["refresh_token"], path="/auth")
    return TokenPair(**pair, user=UserOut.model_validate(user))
