"""
FastAPI-facing auth wiring: `get_current_user` decodes+validates the bearer
access token and loads the real `User` row; `require_role` and
`require_workspace_access` build on top of it for RBAC (spec Section 6).

Task #23 retrofits these onto every existing router. Until then, routers that
don't yet depend on `get_current_user` are unauthenticated by construction —
tracked in each of their docstrings.
"""
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import TokenError, decode_token
from app.db.models import AdminAccount, Repo, Service, User, UserRole, Workspace, WorkspaceStatus
from app.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")

    try:
        claims = decode_token(credentials.credentials, expected_type="access")
    except TokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    try:
        user_id = UUID(claims["sub"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token subject") from exc

    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User no longer exists")

    # token_version mismatch means this access token was issued before a
    # password change / role change / forced logout — reject it even though
    # its signature and expiry are still valid.
    if claims.get("tv") != user.token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has been revoked")

    if user.workspace_id is not None:
        workspace = await db.get(Workspace, user.workspace_id)
        if workspace is not None and workspace.status != WorkspaceStatus.ACTIVE:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Workspace is {workspace.status.value}")

    return user


def require_role(*allowed: UserRole):
    """Dependency factory: 403s unless the current user's role is one of `allowed`.
    No SUPER_ADMIN bypass here — operator/cross-tenant access goes through
    the separate `get_current_admin`/`AdminAccount` path (see its docstring),
    never through a customer `User` row."""

    # OWNER holds every WORKSPACE_ADMIN permission, so any admin-gated route
    # admits owners without each router having to list both.
    effective = set(allowed) | ({UserRole.OWNER} if UserRole.WORKSPACE_ADMIN in allowed else set())

    async def _check(user: User = Depends(get_current_user)) -> User:
        if user.role in effective:
            return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires one of: {', '.join(r.value for r in allowed)}",
        )

    return _check


_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


async def get_internal_user(request: Request, user: User = Depends(get_current_user)) -> User:
    """Gate for every internal (non-public) router — CLIENT is a read-only
    Client Portal role (spec Section 6: "no dashboards, no raw code") and must
    never reach these endpoints, even ones scoped to their own workspace.

    VIEWER is read-only everywhere. Enforced here, centrally, on the HTTP
    method, because many mutating routes are gated only by this dependency;
    a per-route list would silently miss the next new endpoint."""
    if user.role == UserRole.CLIENT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Client accounts can't access this")
    if user.role == UserRole.VIEWER and request.method.upper() not in _SAFE_METHODS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewer accounts are read-only")
    return user


def is_workspace_admin(user: User) -> bool:
    """Owner or admin — use instead of comparing to WORKSPACE_ADMIN directly."""
    return user.role in (UserRole.OWNER, UserRole.WORKSPACE_ADMIN)


def ensure_workspace_access(user: User, workspace_id: UUID) -> None:
    """Raise 403 unless `user` may act within `workspace_id` — must have that
    exact workspace_id embedded on their own User row. No SUPER_ADMIN bypass:
    cross-tenant reads go through the separate `/admin/*` API surface
    (AdminAccount-authenticated), never through this customer-facing path."""
    if user.workspace_id != workspace_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this workspace")


async def get_repo_for_user(
    repo_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> Repo:
    """Resolve `repo_id` (path or query param — FastAPI matches either the same
    way) to a `Repo`, 404ing if it doesn't exist and 403ing if it belongs to a
    workspace the caller isn't a member of. Use as `repo: Repo =
    Depends(get_repo_for_user)` on any endpoint that takes a bare `repo_id`."""
    repo = await db.get(Repo, repo_id)
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repo not found")
    ensure_workspace_access(user, repo.workspace_id)
    return repo


async def get_repo_ids_for_scope(
    repo_id: UUID | None = None,
    service_id: UUID | None = None,
    user: User = Depends(get_internal_user),
    db: AsyncSession = Depends(get_db),
) -> list[UUID]:
    """
    Resolve either a single `repo_id` or a `service_id` (Phase 7 Service
    segmentation — a named multi-repo grouping, see Service/Repo.service_id)
    to a `list[UUID]`, for endpoints whose underlying computation already
    takes `repo_ids: list[UUID]` (compute_efficiency_metrics,
    compute_investment_profile). Exactly one of the two must be given —
    there's no "all repos" default, same discipline as `get_repo_for_user`
    never guessing a repo.
    """
    if (repo_id is None) == (service_id is None):
        raise HTTPException(status_code=400, detail="Provide exactly one of repo_id or service_id")
    if repo_id is not None:
        repo = await get_repo_for_user(repo_id, user, db)
        return [repo.id]

    service = await db.get(Service, service_id)
    if service is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found")
    ensure_workspace_access(user, service.workspace_id)
    result = await db.execute(
        select(Repo.id).where(Repo.service_id == service.id, Repo.workspace_id == service.workspace_id)
    )
    return [r for (r,) in result.all()]


async def get_workspace_for_user(
    workspace_id: UUID, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> Workspace:
    workspace = await db.get(Workspace, workspace_id)
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    ensure_workspace_access(user, workspace.id)
    return workspace


def require_feature_flag(key: str):
    """Dependency factory: 403s unless `key` is enabled for the caller's own
    workspace (spec Section 7's FeatureFlag gating — used to roll out Phase
    2/3 features per-plan-tier or per-workspace allowlist)."""

    async def _check(user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)) -> User:
        from app.feature_flags import is_feature_enabled_for_user  # local import avoids a circular module load

        if not await is_feature_enabled_for_user(db, key=key, user=user):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"'{key}' isn't enabled for your workspace")
        return user

    return _check


async def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """Same as `get_current_user` but returns None instead of 401ing — for
    endpoints (e.g. the marketing site's feature-flag probe) that behave
    correctly either way."""
    if credentials is None:
        return None
    try:
        return await get_current_user(credentials, db)
    except HTTPException:
        return None


async def get_current_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> AdminAccount:
    """Operator Console auth gate — every `/admin/*` route depends on this,
    never on `get_current_user`/`require_role`. Only ever accepts an
    `admin_access` token (see app/auth/security.py's create_admin_access_token),
    so a customer's own access token — even one somehow carrying a stale
    SUPER_ADMIN role — is rejected outright by decode_token's type check
    before an AdminAccount row is ever looked up."""
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")

    try:
        claims = decode_token(credentials.credentials, expected_type="admin_access")
    except TokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    try:
        admin_id = UUID(claims["sub"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token subject") from exc

    admin = await db.get(AdminAccount, admin_id)
    if admin is None or not admin.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin account no longer exists")
    if claims.get("tv") != admin.token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has been revoked")

    return admin
