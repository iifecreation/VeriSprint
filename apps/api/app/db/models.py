"""
Core domain models for VeriSprint.

Maps to the MVP build order in the brief:
  Step 1: Workspace, Repo, User
  Step 2: Commit, PullRequest (+ raw diff pointer into object storage)
  Step 3: EvidenceItem (LLM-derived: tests/TODOs/dead code/call graph/summary)
  Step 4: ConfidenceScore (aggregated per ticket)
  Step 5: Ticket, ReconciliationFlag (claimed vs. shipped)
  Step 6: StandupUpdate (auto-drafted, reuses EvidenceItem output)

Plus the v3 "production" additions (spec Sections 6/7/11): multi-tenant
Workspace as the real tenant boundary, User roles/auth fields, and the
operator-facing entities (AuditLogEntry, ErrorEvent, SystemMetric,
Subscription, FeatureFlag, ClientPortalLink).
"""
import enum
import uuid
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    FetchedValue,
    JSON,
    BigInteger,
    Date,
    Enum,
    Float,
    Identity,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _tenant_workspace_id() -> Mapped[uuid.UUID | None]:
    """Denormalised tenant key set by the database (see migration d7e1f4b9a3c6):
    the ORM never writes it, and reads back the trigger's value after insert."""
    return mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id"), index=True, nullable=True,
        server_default=FetchedValue(), server_onupdate=FetchedValue(),
    )


class UserRole(str, enum.Enum):
    """Spec Section 6 — customer-facing roles, least-privilege by default.

    SUPER_ADMIN is kept defined (never assignable, never checked by any
    authorization path) purely so pre-migration `users` rows that still carry
    it deserialize without error — operator/platform-admin access moved
    entirely to the separate `AdminAccount` table + `/admin/auth/*` login,
    decoupled from the customer `users` table on purpose (a breach of one
    can't reach the other). See AdminAccount's docstring."""

    SUPER_ADMIN = "super_admin"  # deprecated/historical only — see docstring above
    # 2.0 roles (01_PRODUCT_REQUIREMENTS §3). Additive: existing values keep
    # their meaning. Spec "Admin" = WORKSPACE_ADMIN, "Engineer" = DEVELOPER;
    # MANAGER is kept for existing members.
    OWNER = "owner"  # everything WORKSPACE_ADMIN can do; only owners grant/remove owner; never zero owners
    WORKSPACE_ADMIN = "workspace_admin"  # full control within their own workspace: billing, integrations, users
    MANAGER = "manager"  # full read access to dashboards/alerts/reports; cannot manage billing
    DEVELOPER = "developer"  # own Evidence Ledger + standup drafts; read-only team dashboard
    CLIENT = "client"  # read-only single Client Portal; no dashboards, no raw code
    REVIEWER = "reviewer"  # reads like an internal member; records milestone accept/reject decisions
    VIEWER = "viewer"  # read-only: every mutating request is rejected centrally (get_internal_user)


class User(Base):
    """A person with real login access — auth fields live here (see app/auth/)."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("sso_provider", "sso_subject", name="uq_users_sso_provider_subject"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    # GitHub OAuth is the primary sign-in path; nullable so an invited
    # email/password or SSO user doesn't need one.
    github_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, index=True)
    github_login: Mapped[str | None] = mapped_column(String(255), index=True)
    name: Mapped[str | None] = mapped_column(String(255))
    avatar_url: Mapped[str | None] = mapped_column(String(1024))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.DEVELOPER, index=True)
    # Nullable: Super Admins aren't scoped to a workspace; a User row created
    # ahead of first login (invite flow) may not have one yet either.
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("workspaces.id"), nullable=True, index=True)
    slack_user_id: Mapped[str | None] = mapped_column(String(64))
    # Email/password fallback login (spec 6: "email/password as fallback").
    # Null for GitHub-OAuth-only / SSO-only accounts — never a placeholder hash.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # Bumped to invalidate every outstanding refresh token for this user
    # (password change, role change, manual revoke) without a token blacklist table.
    token_version: Mapped[int] = mapped_column(default=0)
    last_login_at: Mapped[datetime | None]
    # SSO (Enterprise tier): populated on first login via an OIDC identity
    # provider instead of (or alongside) GitHub OAuth / password. Identity is
    # composite (sso_provider, sso_subject) because OIDC `sub` is only unique
    # within a given issuer.
    sso_subject: Mapped[str | None] = mapped_column(String(255), index=True)
    sso_provider: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    workspace: Mapped["Workspace | None"] = relationship(back_populates="users", foreign_keys=[workspace_id])


class AdminAccount(Base):
    """
    Platform operator identity — the Operator Console's (`apps/admin`) own
    login, deliberately a separate table and separate token type
    (`app/auth/security.py`'s create_admin_access_token, `"admin_access"` /
    `"admin_refresh"`) from the customer-facing `User`/`users` table. Nothing
    cross-tenant (workspace status, billing, feature flags, impersonating a
    workspace) is reachable with a regular user's token, and a regular
    customer login is never reachable with an admin token, even though both
    happen to be signed with the same JWT secret — the `type` claim alone
    makes them mutually unusable against each other's endpoints.

    Deliberately minimal: one flat permission level (every row here is a full
    operator) rather than a role column — add one if/when a narrower
    "support-only" tier is actually needed.
    """

    __tablename__ = "admin_accounts"
    # The table was created with both a unique constraint and a unique index on email (f3a8c91e5b7d).
    __table_args__ = (UniqueConstraint("email"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(255))
    # Never null, unlike User.password_hash — admin accounts have no OAuth
    # path, email/password is the only way in.
    password_hash: Mapped[str] = mapped_column(String(255))
    token_version: Mapped[int] = mapped_column(default=0)
    is_active: Mapped[bool] = mapped_column(default=True)
    last_login_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Operator MFA (R07, app/auth/totp.py). The TOTP secret is Fernet-encrypted
    # (enc:v1:...); a pending secret is set during enrollment and only becomes
    # `mfa_secret` once a code from it is confirmed. `mfa_last_step` blocks
    # replay of an accepted code; recovery codes are SHA-256 digests.
    mfa_secret: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mfa_pending_secret: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mfa_enabled_at: Mapped[datetime | None] = mapped_column(nullable=True)
    mfa_last_step: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    mfa_recovery_hashes: Mapped[list] = mapped_column(JSON, default=list)


class WorkspacePlanTier(str, enum.Enum):
    FREE = "free"
    TEAM = "team"
    GROWTH = "growth"
    AGENCY = "agency"
    ENTERPRISE = "enterprise"


class WorkspaceStatus(str, enum.Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    CANCELED = "canceled"


class Workspace(Base):
    """
    The tenant boundary (spec Section 11) — one per customer team, one per
    GitHub App installation. Everything else in the schema scopes to a
    workspace, directly or via `Repo.workspace_id`.

    Also carries what used to be the single-row `WorkspaceSettings` config
    (branding + ROI inputs) — now genuinely per-tenant instead of a
    singleton, now that there's more than one tenant.
    """

    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(255))
    github_installation_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    account_login: Mapped[str] = mapped_column(String(255))
    installed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", use_alter=True))
    plan_tier: Mapped[WorkspacePlanTier] = mapped_column(Enum(WorkspacePlanTier), default=WorkspacePlanTier.FREE)
    status: Mapped[WorkspaceStatus] = mapped_column(Enum(WorkspaceStatus), default=WorkspaceStatus.ACTIVE)
    # Denormalized current MRR for fast Super-Admin queries — Subscription
    # rows below are the source of truth on any billing-event write.
    mrr: Mapped[float] = mapped_column(Float, default=0.0)
    # Client Portal white-label branding.
    logo_url: Mapped[str | None] = mapped_column(String(1024))
    primary_color_hex: Mapped[str] = mapped_column(String(7), default="#111827")
    # ROI calculator inputs — hourly_rate_usd never defaults; see routers/roi.py.
    avg_standup_minutes: Mapped[int] = mapped_column(default=15)
    hourly_rate_usd: Mapped[float | None] = mapped_column(Float)
    # A real, random per-workspace bearer token for the MCP server (see
    # app/mcp_server.py) — an external MCP client (Claude Desktop, Cursor,
    # etc.) authenticates a tool call with this, same rotate-not-recover
    # discipline as WorkspaceSSOConfig.scim_token_hash. Null until generated.
    # Stores only the SHA-256 digest (app.auth.security.hash_api_token); the
    # plaintext is returned once on rotation and never persisted.
    mcp_token_hash: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    # Set once, at creation (see app/routers/github_app.py::_handle_installation_created)
    # to created_at + 2 days — never extended automatically. A workspace's
    # real, effective access is `app.billing_access.workspace_has_active_access`,
    # which also honors `plan_tier != FREE` (a real paid plan); this column
    # alone is just the trial clock.
    trial_ends_at: Mapped[datetime | None]
    # Set when a renewal payment fails; paid access ends after it (Phase 6).
    billing_grace_ends_at: Mapped[datetime | None]
    # Onboarding (VS-01). use_case is one of app.onboarding.USE_CASES. No
    # history is imported until an admin confirms the import budget.
    use_case: Mapped[str | None] = mapped_column(String(32))
    import_confirmed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    repos: Mapped[list["Repo"]] = relationship(back_populates="workspace")
    users: Mapped[list["User"]] = relationship(back_populates="workspace", foreign_keys="User.workspace_id")


class Repo(Base):
    """A GitHub repository selected for ingestion. Read-only access, MVP scope."""

    __tablename__ = "repos"
    __table_args__ = (UniqueConstraint("workspace_id", "github_repo_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    github_repo_id: Mapped[int] = mapped_column(BigInteger, index=True)
    full_name: Mapped[str] = mapped_column(String(512))  # e.g. "org/repo"
    default_branch: Mapped[str] = mapped_column(String(255), default="main")
    is_active: Mapped[bool] = mapped_column(default=True)
    # is_active tracks GitHub access; analysis_enabled is the admin's choice
    # of which repos VeriSprint analyses. The plan cap ranks only repos with both.
    analysis_enabled: Mapped[bool] = mapped_column(default=True, server_default="true")
    # not_started | queued | running | done | failed | not_in_plan
    import_status: Mapped[str] = mapped_column(String(16), default="not_started", server_default="not_started")
    import_error: Mapped[str | None] = mapped_column(String(255))
    import_finished_at: Mapped[datetime | None]
    # R06: commits in this import run and how many are stored so far. Each
    # batch commits on its own, so a retried import resumes where it stopped.
    import_total: Mapped[int | None]
    import_done: Mapped[int] = mapped_column(default=0, server_default="0")
    # Set via PATCH /repos/{id} — when present, the daily digest cron job
    # posts here. Left unset, no Slack digest is sent for this repo (we never
    # guess a channel).
    slack_channel_id: Mapped[str | None] = mapped_column(String(64))
    # Set via PATCH /repos/{id} (Phase 7 Service segmentation) — which named
    # Service this repo's code belongs to, if any. Null means "ungrouped,"
    # not an error; most workspaces won't bother grouping a single repo.
    service_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("services.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    workspace: Mapped[Workspace] = relationship(back_populates="repos")
    commits: Mapped[list["Commit"]] = relationship(back_populates="repo")
    pull_requests: Mapped[list["PullRequest"]] = relationship(back_populates="repo")


class PullRequest(Base):
    """A GitHub pull request tracked for a repo."""

    __tablename__ = "pull_requests"
    __table_args__ = (UniqueConstraint("repo_id", "number"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    number: Mapped[int]
    title: Mapped[str] = mapped_column(Text)
    author_github_login: Mapped[str] = mapped_column(String(255))
    state: Mapped[str] = mapped_column(String(32))  # open | closed | merged
    merged_at: Mapped[datetime | None]
    opened_at: Mapped[datetime]
    # Set on the `closed` webhook action regardless of merge outcome — lets a
    # closed-without-merge PR be told apart from one that's still open,
    # without overloading `merged_at`.
    closed_at: Mapped[datetime | None]
    body: Mapped[str | None] = mapped_column(Text)
    linked_ticket_key: Mapped[str | None] = mapped_column(String(64), index=True)
    # PR-size fields (Phase 3 Git Efficiency Metrics): read directly off
    # GitHub's own `pull_request` webhook payload — not derived by summing
    # synthetic Commit rows, which only exist for the pipeline's own
    # evidence-analysis purposes and don't carry a complete diff stat.
    additions: Mapped[int] = mapped_column(default=0)
    deletions: Mapped[int] = mapped_column(default=0)
    changed_files: Mapped[int] = mapped_column(default=0)
    # First time GitHub told us a reviewer was requested on this PR (the
    # `pull_request` webhook's `review_requested` action carries no event
    # timestamp of its own, so this is "when our webhook received it" —
    # close enough for a Pickup Time metric, not claimed to be exact to the
    # second). Null until a reviewer has ever been requested.
    first_review_requested_at: Mapped[datetime | None]
    # The commit GitHub actually merged into the base branch — the join key
    # for matching this PR to the Deployment that shipped it (Deploy Time).
    # Null for PRs closed without merging, and for PRs ingested before this
    # field existed (merge_commit_sha isn't backfilled).
    merge_commit_sha: Mapped[str | None] = mapped_column(String(40))
    # PR Workflow Automation bookkeeping (Phase 4 competitor-parity — see
    # app/pr_policy.py, app/workers/pr_policy.py). Idempotency, not a cache:
    # labels/reviewers already recorded here are never re-sent to GitHub, and
    # `policy_auto_approved_sha` ties an auto-approval to the exact head
    # commit it was granted for — a new push (new sha) is never silently
    # treated as still-approved.
    policy_labels_applied: Mapped[list[str]] = mapped_column(JSON, default=list)
    policy_reviewers_requested: Mapped[list[str]] = mapped_column(JSON, default=list)
    policy_auto_approved_sha: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    repo: Mapped[Repo] = relationship(back_populates="pull_requests")
    commits: Mapped[list["Commit"]] = relationship(back_populates="pull_request")
    snapshots: Mapped[list["PullRequestSnapshot"]] = relationship(back_populates="pull_request")
    reviews: Mapped[list["PullRequestReview"]] = relationship(back_populates="pull_request", order_by="PullRequestReview.submitted_at")


class Commit(Base):
    """A single commit's ingested diff + metadata."""

    __tablename__ = "commits"
    __table_args__ = (UniqueConstraint("repo_id", "sha"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    pull_request_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pull_requests.id"))
    sha: Mapped[str] = mapped_column(String(40), index=True)
    author_github_login: Mapped[str] = mapped_column(String(255), index=True)
    message: Mapped[str] = mapped_column(Text)
    committed_at: Mapped[datetime]
    # Pointer to the raw diff blob in object storage (OBJECT_STORAGE_BUCKET), not stored in Postgres.
    raw_diff_object_key: Mapped[str] = mapped_column(String(1024))
    files_changed: Mapped[int] = mapped_column(default=0)
    additions: Mapped[int] = mapped_column(default=0)
    deletions: Mapped[int] = mapped_column(default=0)
    # File paths this commit touched (added/modified/removed) — straight off
    # the push webhook payload for push-ingested commits; empty for the
    # synthetic per-PR commit ingest_pull_request creates (that one exists
    # for the evidence-analysis pipeline, not as a source of file-level
    # Rework/Refactor Rate data — see app/metrics.py). Plain JSON list, not a
    # separate table: this never needs to be queried by individual path.
    touched_file_paths: Mapped[list[str]] = mapped_column(JSON, default=list)
    linked_ticket_key: Mapped[str | None] = mapped_column(String(64), index=True)
    # Ingestion/analysis pipeline status for this commit.
    status: Mapped[str] = mapped_column(String(32), default="ingested")
    # queued -> ingested -> analyzed -> failed
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # Code Provenance (app/code_provenance.py) — a per-commit line-count
    # breakdown, nullable until app/workers/code_provenance.py's
    # classify_code_provenance job has run (None means "not yet analyzed",
    # never conflated with a real 0). Deliberately NOT a content-based guess
    # at who/what wrote a line — see that module's docstring for exactly
    # what each bucket does and doesn't claim.
    original_engineering_lines: Mapped[int | None] = mapped_column(nullable=True)
    ai_disclosed_lines: Mapped[int | None] = mapped_column(nullable=True)
    duplicate_or_boilerplate_lines: Mapped[int | None] = mapped_column(nullable=True)

    repo: Mapped[Repo] = relationship(back_populates="commits")
    pull_request: Mapped[PullRequest | None] = relationship(back_populates="commits")
    evidence_items: Mapped[list["EvidenceItem"]] = relationship(back_populates="commit")


class PullRequestSnapshot(Base):
    """
    A PR-level diff snapshot captured on `pull_request` opened/synchronize events.
    Kept separate from `Commit` so cumulative PR diffs never collide with
    real push-ingested commits on `(repo_id, sha)` or pollute commit metrics.
    """

    __tablename__ = "pull_request_snapshots"
    __table_args__ = (UniqueConstraint("pull_request_id", "head_sha", name="uq_pr_snapshots_pr_head_sha"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    pull_request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pull_requests.id"), index=True)
    head_sha: Mapped[str] = mapped_column(String(40), index=True)
    author_github_login: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)
    raw_diff_object_key: Mapped[str] = mapped_column(String(1024))
    # Files the PR changes, from GitHub. NULL = not recorded (older snapshots,
    # or GitHub didn't answer), which is different from an empty list.
    touched_file_paths: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))
    linked_ticket_key: Mapped[str | None] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="ingested")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    repo: Mapped[Repo] = relationship()
    pull_request: Mapped[PullRequest] = relationship(back_populates="snapshots")
    evidence_items: Mapped[list["EvidenceItem"]] = relationship(back_populates="pull_request_snapshot")


class CodeLineFingerprint(Base):
    """
    Real, per-repo copy-paste detection backing Code Provenance's
    "duplicate" bucket (app/code_provenance.py) — a SHA-256 of each
    meaningful added line's normalized content, the first time it was ever
    added to this repo's tracked history. A later commit adding a line whose
    hash already exists here is flagged as a duplicate of its own earlier
    work, not of anything outside this repo — never compared across repos or
    workspaces, so this can never leak one tenant's code into another's.

    Deliberately stores a hash, not the line itself: enough to detect reuse,
    never enough to reconstruct the original source from this table alone.
    """

    __tablename__ = "code_line_fingerprints"
    __table_args__ = (UniqueConstraint("repo_id", "line_hash"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    line_hash: Mapped[str] = mapped_column(String(64), index=True)
    first_seen_commit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("commits.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PullRequestReview(Base):
    """
    A single GitHub PR review event (Phase 3 Git Efficiency Metrics), from the
    `pull_request_review` webhook's `submitted` action. Backs PR Pickup Time
    (PR opened -> first review activity), PR Review Time (first review ->
    merge), and Review Depth (reviews/comments per PR) — none of which are
    derivable from PullRequest/Commit alone.
    """

    __tablename__ = "pull_request_reviews"
    __table_args__ = (UniqueConstraint("pull_request_id", "github_review_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    pull_request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pull_requests.id"), index=True)
    github_review_id: Mapped[int] = mapped_column(BigInteger)
    reviewer_github_login: Mapped[str] = mapped_column(String(255))
    state: Mapped[str] = mapped_column(String(32))  # approved | changes_requested | commented
    submitted_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    pull_request: Mapped[PullRequest] = relationship(back_populates="reviews")


class Deployment(Base):
    """
    A GitHub Deployments API deployment + its terminal status (Phase 3 Git
    Efficiency Metrics), from the `deployment`/`deployment_status` webhooks.
    The real, non-guessed basis for Change Failure Rate and Mean Time to
    Restore — both previously hardcoded null in DORAMetrics (see dora.py) for
    lack of any deployment data. A repo that never uses GitHub Deployments
    (Actions/Releases-based or otherwise) simply never populates this table,
    and CFR/MTTR stay null for it rather than being guessed from PR activity.
    """

    __tablename__ = "deployments"
    __table_args__ = (UniqueConstraint("repo_id", "github_deployment_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    github_deployment_id: Mapped[int] = mapped_column(BigInteger)
    environment: Mapped[str] = mapped_column(String(128), default="production")
    sha: Mapped[str] = mapped_column(String(40), index=True)
    # pending -> success | failure | error (terminal states only count toward CFR/MTTR)
    state: Mapped[str] = mapped_column(String(32), default="pending")
    created_at_gh: Mapped[datetime]
    # Set when `state` first reaches a terminal value — the timestamp CFR/MTTR
    # windowing and restore-time math both key off, not `created_at_gh`.
    resolved_at_gh: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    repo: Mapped[Repo] = relationship()


class EvidenceKind(str, enum.Enum):
    SUMMARY = "summary"
    TEST_ADDED = "test_added"
    TEST_MISSING = "test_missing"
    TODO_FOUND = "todo_found"
    DEAD_CODE = "dead_code"
    CALL_GRAPH_CHANGE = "call_graph_change"
    RISK = "risk"


class EvidenceItem(Base):
    """
    An atomic, LLM-derived fact about a commit/PR: a plain-English summary line,
    a detected test, a TODO, dead code, or a call-graph change. These are the
    building blocks of the Evidence Ledger shown per ticket.
    """

    __tablename__ = "evidence_items"

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    commit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("commits.id"), nullable=True, index=True)
    pull_request_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("pull_request_snapshots.id"), nullable=True, index=True
    )
    ticket_key: Mapped[str | None] = mapped_column(String(64), index=True)
    kind: Mapped[EvidenceKind] = mapped_column(Enum(EvidenceKind))
    description: Mapped[str] = mapped_column(Text)
    file_path: Mapped[str | None] = mapped_column(String(1024))
    line_range: Mapped[str | None] = mapped_column(String(32))
    # Raw structured payload from the LLM call (citations, snippet, confidence, etc.)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    # Embedding of `description` for Repo Chat semantic retrieval.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    commit: Mapped[Commit | None] = relationship(back_populates="evidence_items")
    pull_request_snapshot: Mapped[PullRequestSnapshot | None] = relationship(back_populates="evidence_items")


class Ticket(Base):
    """A Jira/Linear ticket, synced via API or entered manually for the demo."""

    __tablename__ = "tickets"
    __table_args__ = (UniqueConstraint("repo_id", "key"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    key: Mapped[str] = mapped_column(String(64), index=True)  # e.g. "ENG-123"
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(64))  # todo | in_progress | in_review | done
    assignee_github_login: Mapped[str | None] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(32), default="manual")  # jira | linear | manual
    # What the ticket says should be true when it's done — the baseline the
    # Ticket Drift Detector compares real shipped evidence against.
    acceptance_criteria: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    confidence_scores: Mapped[list["ConfidenceScore"]] = relationship(back_populates="ticket")
    reconciliation_flags: Mapped[list["ReconciliationFlag"]] = relationship(back_populates="ticket")


class ConfidenceScore(Base):
    """
    Aggregated confidence that a ticket's claimed work is actually done,
    computed from its linked commits' EvidenceItems.
    """

    __tablename__ = "confidence_scores"

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tickets.id"), index=True)
    score: Mapped[int]  # 0-100
    rationale: Mapped[str] = mapped_column(Text)
    # Ordered list of evidence_item IDs (as strings) that most influenced the score.
    evidence_item_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    computed_at: Mapped[datetime] = mapped_column(server_default=func.now())

    ticket: Mapped[Ticket] = relationship(back_populates="confidence_scores")


class ReconciliationFlagType(str, enum.Enum):
    CLAIMED_NOT_SHIPPED = "claimed_not_shipped"  # ticket marked done, no matching commits
    SHIPPED_NOT_CLAIMED = "shipped_not_claimed"  # commits exist, ticket not updated
    LOW_CONFIDENCE = "low_confidence"  # commits exist but evidence is thin/contradictory
    TICKET_DRIFT = "ticket_drift"  # real scope grew/changed vs. acceptance criteria
    ORPHAN_COMMIT = "orphan_commit"  # real work with no linked ticket at all
    ANOMALY_ACTIVITY_DROP = "anomaly_activity_drop"  # person's activity dropped vs. their own baseline
    POSSIBLE_BLOCKER = "possible_blocker"  # ticket sitting in a non-terminal status with no new commits in a while


class ReconciliationFlag(Base):
    """
    A claimed-vs-shipped mismatch, phrased as a question for the standup/dashboard —
    never as an accusation.

    Scoped by *either* a ticket (claimed-vs-shipped, drift, low-confidence) *or*
    a repo/person pair (orphan commits, activity-drop nudges) — per the data
    model's "ticket_id or person_id" note. `ticket_id` is therefore nullable.
    """

    __tablename__ = "reconciliation_flags"

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tickets.id"), nullable=True, index=True)
    repo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("repos.id"), nullable=True, index=True)
    person_github_login: Mapped[str | None] = mapped_column(String(255), index=True)
    commit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("commits.id"), nullable=True)
    flag_type: Mapped[ReconciliationFlagType] = mapped_column(Enum(ReconciliationFlagType))
    question: Mapped[str] = mapped_column(Text)  # e.g. "ENG-123 is marked Done — should the tests in ... be added?"
    detail_json: Mapped[dict] = mapped_column(JSON, default=dict)  # e.g. baseline/observed numbers behind the flag
    is_resolved: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    ticket: Mapped[Ticket | None] = relationship(back_populates="reconciliation_flags")


class StandupUpdate(Base):
    """An auto-drafted standup entry for one person, one day, built from their commits."""

    __tablename__ = "standup_updates"
    __table_args__ = (
        UniqueConstraint("author_github_login", "repo_id", "date"),
        Index("ix_standup_repo_date", "repo_id", "date"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    author_github_login: Mapped[str] = mapped_column(String(255), index=True)
    date: Mapped[datetime]  # date this update covers
    draft_text: Mapped[str] = mapped_column(Text)
    commit_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    posted_to_slack: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ChatQuery(Base):
    """Log of every AI Repo Chat interaction, for auditability and improvement."""

    __tablename__ = "chat_queries"

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    asked_by: Mapped[str | None] = mapped_column(String(255))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    cited_evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class Sprint(Base):
    """A planned window of ticket work — the basis for sprint rollups and the confidence-weighted burndown."""

    __tablename__ = "sprints"
    __table_args__ = (UniqueConstraint("repo_id", "name"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    start_date: Mapped[datetime]
    end_date: Mapped[datetime]
    planned_ticket_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ReportType(str, enum.Enum):
    CLIENT_PORTAL = "client_portal"
    INVESTOR_UPDATE = "investor_update"
    SPRINT_ROLLUP = "sprint_rollup"
    ONBOARDING_DOC = "onboarding_doc"
    # Report Builder: a workspace picks which real sections go in, instead of
    # a fixed template — see `custom_sections` below and
    # app/workers/reports.py's `generate_custom_report`. Deterministically
    # assembled from real rows, no LLM narrative step, unlike the other types.
    CUSTOM = "custom"
    # VS-08: an immutable, versioned snapshot of an assurance project
    # (app/assurance_report.py). Exports and the UI both render snapshot_json.
    ASSURANCE = "assurance"


class ReportDocument(Base):
    """
    A generated, stakeholder-facing document: sprint rollup, investor update,
    onboarding doc, or a Client Proof-of-Work Portal report. `summary_text` is
    always drafted from real Commit/EvidenceItem/ConfidenceScore rows — the
    generating worker never fabricates activity that isn't in the database.
    """

    __tablename__ = "report_documents"
    __table_args__ = (UniqueConstraint("project_id", "version", name="uq_report_documents_project_version"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    report_type: Mapped[ReportType] = mapped_column(Enum(ReportType), index=True)
    period_start: Mapped[datetime | None]
    period_end: Mapped[datetime | None]
    title: Mapped[str] = mapped_column(String(512))
    summary_text: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="generating")  # generating | ready | failed
    # Set only for CLIENT_PORTAL reports — the unauthenticated, unguessable
    # token a client uses to view their portal without any login sharing.
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    # Assurance reports only (report_type ASSURANCE); null for the narrative types.
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assurance_projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    version: Mapped[int | None]
    snapshot_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    input_hash: Mapped[str | None] = mapped_column(String(64))
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # Report Builder only (ReportType.CUSTOM): the ordered list of section
    # keys the workspace picked (e.g. ["shipped_activity", "cost_capitalization"]).
    # Null for every other report type.
    custom_sections: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AuditLogEntry(Base):
    """
    Compliance & Audit Trail mode: an append-only, timestamped record of every
    meaningful state change — ticket status edits, flags raised/resolved,
    confidence recomputed, standups posted, reports generated, chat queries
    answered. Exportable via GET /audit/export for regulated-industry customers.
    """

    __tablename__ = "audit_log_entries"

    id: Mapped[uuid.UUID] = _uuid_pk()
    repo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("repos.id"), nullable=True, index=True)
    # v3: real actor/tenant references, additive alongside the original
    # display-friendly `actor` string so existing entries stay readable.
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("workspaces.id"), nullable=True, index=True)
    actor: Mapped[str] = mapped_column(String(255))  # github_login, email, or "system" for worker-initiated actions
    action: Mapped[str] = mapped_column(String(128), index=True)  # e.g. "ticket.status_changed"
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[str] = mapped_column(String(64))
    before_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class ErrorSeverity(str, enum.Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ErrorEvent(Base):
    """
    Feeds the Super-Admin error monitoring panel (spec Section 7): every
    ingestion failure, LLM timeout, failed webhook delivery, and auth error,
    with enough context to jump straight to the affected workspace.
    """

    __tablename__ = "error_events"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("workspaces.id"), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(64), index=True)  # ingestion | llm | webhook | auth | billing | api
    severity: Mapped[ErrorSeverity] = mapped_column(Enum(ErrorSeverity), index=True)
    message: Mapped[str] = mapped_column(Text)
    # A correlation id (request id / job id) to look up full context in logs —
    # deliberately not a full stack trace blob stored in the DB.
    stack_ref: Mapped[str | None] = mapped_column(String(255))
    resolved_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class SystemMetric(Base):
    """Time-series feeding the Super-Admin system-health panel: uptime/latency, queue depth, LLM cost, webhook status."""

    __tablename__ = "system_metrics"

    id: Mapped[uuid.UUID] = _uuid_pk()
    metric_name: Mapped[str] = mapped_column(String(128), index=True)
    value: Mapped[float] = mapped_column(Float)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("workspaces.id"), nullable=True, index=True)
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class SubscriptionStatus(str, enum.Enum):
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELED = "canceled"


class Subscription(Base):
    """
    Billing state synced from Stripe webhooks — the detailed record behind
    `Workspace.plan_tier`/`Workspace.mrr` (which stay denormalized for fast
    Super-Admin queries and feature-gating checks).
    """

    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), unique=True, index=True)
    plan_tier: Mapped[WorkspacePlanTier] = mapped_column(Enum(WorkspacePlanTier), default=WorkspacePlanTier.FREE)
    status: Mapped[SubscriptionStatus] = mapped_column(Enum(SubscriptionStatus), default=SubscriptionStatus.TRIALING)
    mrr: Mapped[float] = mapped_column(Float, default=0.0)
    renewed_at: Mapped[datetime | None]
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), index=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    payment_provider_ref: Mapped[str | None] = mapped_column(String(255))
    # Which processor this workspace actually pays through — "stripe" (the
    # original, default) or "paystack" (added for workspaces whose business
    # is based somewhere Stripe can't pay out to, e.g. most of Africa;
    # Paystack is itself a Stripe subsidiary built for exactly that gap).
    # A workspace has at most one active provider at a time — switching
    # providers means canceling and re-subscribing, not a dual-bill state.
    payment_provider: Mapped[str] = mapped_column(String(20), default="stripe")
    paystack_customer_code: Mapped[str | None] = mapped_column(String(255), index=True)
    paystack_subscription_code: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    # Time of the newest provider state applied (event `created`, or fetch time
    # for an authoritative read). Older webhook events are ignored (A17).
    provider_state_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class FeatureFlag(Base):
    """Per-workspace/per-plan rollout control (spec Section 7) — a kill-switch for any Phase 2/3 feature."""

    __tablename__ = "feature_flags"

    id: Mapped[uuid.UUID] = _uuid_pk()
    key: Mapped[str] = mapped_column(String(128), unique=True, index=True)  # e.g. "dora_panel", "risk_radar"
    description: Mapped[str | None] = mapped_column(Text)
    enabled_globally: Mapped[bool] = mapped_column(default=False)
    enabled_workspace_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Convenience gate: auto-enabled for workspaces at or above this plan tier
    # (in WorkspacePlanTier order), independent of the explicit allowlist above.
    min_plan_tier: Mapped[WorkspacePlanTier | None] = mapped_column(Enum(WorkspacePlanTier), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class ClientPortalLink(Base):
    """
    Scoped, revocable access to one Client Proof-of-Work Portal report (spec
    Section 6/11) — the production replacement for a bare `share_token` on
    the report itself, since a link needs to expire and revoke independently
    of the report it points to.
    """

    __tablename__ = "client_portal_links"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("report_documents.id"), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime | None]
    revoked: Mapped[bool] = mapped_column(default=False)
    # summary: no file paths or evidence references; full: everything in the snapshot.
    scope: Mapped[str] = mapped_column(String(16), default="summary", server_default="summary")
    revoked_at: Mapped[datetime | None]
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TeamGoal(Base):
    """
    Team Goals & Targets (Phase 2 competitor-parity, OKR cascade added in
    Phase 3): a target on a metric VeriSprint already computes for real (avg
    Confidence Score, reconciliation accuracy, etc.) — progress is always
    read live from that metric, never a manually-updated percentage.

    `repo_id is None` is this goal's existing "org-level" signal (workspace-
    wide, not scoped to one repo); `parent_goal_id` additionally lets a
    repo-scoped "team" goal (a Key Result) point back at the org-level
    Objective it cascades from, for roll-up display — see
    app/routers/goals.py and app/goals.py (direction-aware progress/breach
    logic) and app/workers/goal_alerts.py (breach alerting).
    """

    __tablename__ = "team_goals"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    repo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("repos.id"), nullable=True, index=True)
    # Self-referential — null for a top-level (typically org) goal, set for a
    # goal that cascades from another. Not enforced to be a different scope
    # than its parent; that's a UI/process convention, not a DB constraint.
    parent_goal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("team_goals.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    # One of the metric keys app/goals.py knows how to compute live — see
    # GOAL_METRIC_COMPUTERS there. Kept as a plain string (not an enum) so new
    # metric keys don't need a migration to add.
    metric_key: Mapped[str] = mapped_column(String(64))
    target_value: Mapped[float] = mapped_column(Float)
    period_start: Mapped[datetime]
    period_end: Mapped[datetime]
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Set by app/workers/goal_alerts.py the last time this goal was flagged
    # as breaching and an alert was actually sent — both an audit trail and
    # the throttle that keeps the daily cron from re-sending the same alert
    # every run.
    last_alert_sent_at: Mapped[datetime | None]


class IntegrationStatus(str, enum.Enum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"


class Integration(Base):
    """
    Open Integration Framework scaffolding (Phase 2 competitor-parity): a
    per-workspace registry of configured integrations beyond the ones with
    dedicated first-class support (GitHub, Slack, Jira/Linear ticket sync).
    `config_json` never stores secrets in plaintext-visible API responses —
    see app/integrations_registry.py's redaction on read.
    """

    __tablename__ = "integrations"
    __table_args__ = (UniqueConstraint("workspace_id", "provider"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    provider: Mapped[str] = mapped_column(String(64))  # e.g. "linear", "jira", "pagerduty", "datadog"
    status: Mapped[IntegrationStatus] = mapped_column(Enum(IntegrationStatus), default=IntegrationStatus.DISCONNECTED)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    connected_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class TicketStatusChange(Base):
    """
    Value Stream View (Phase 3 competitor-parity): a real transition log,
    written by `tickets.py`'s update endpoint whenever `status` actually
    changes. Time-in-stage is only ever computed from these rows — a ticket
    that predates this table simply has no stage history yet, shown as such
    rather than backfilled with a guess.
    """

    __tablename__ = "ticket_status_changes"

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tickets.id"), index=True)
    from_status: Mapped[str] = mapped_column(String(64))
    to_status: Mapped[str] = mapped_column(String(64))
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class PulseSurvey(Base):
    """Pulse Surveys & Working Agreements (Phase 3 competitor-parity): a single question sent to a workspace, closed on a real date."""

    __tablename__ = "pulse_surveys"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    closes_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PulseSurveyResponse(Base):
    """
    One person's response to a PulseSurvey. `user_id` exists only to enforce
    one response per person — every read path aggregates across responses
    and never returns a single response tied back to a person, so results
    are genuinely anonymous to anyone consuming the API.
    """

    __tablename__ = "pulse_survey_responses"
    __table_args__ = (UniqueConstraint("survey_id", "user_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    survey_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pulse_surveys.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    score: Mapped[int]  # 1-5
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class WorkingAgreement(Base):
    """A team-authored, versioned working agreement (Phase 3 competitor-parity) — real text a workspace wrote, never LLM-generated on its behalf."""

    __tablename__ = "working_agreements"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    repo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("repos.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    body_markdown: Mapped[str] = mapped_column(Text)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class WorkspaceSSOConfig(Base):
    """
    Per-workspace OIDC SSO config (Phase 3 competitor-parity extension of spec
    Section 5.11's SSO): the process-global OIDC_* env vars remain the
    fallback for a single-tenant/self-hosted deployment; a row here overrides
    them for that one workspace on a shared/multi-tenant deployment. SAML is
    not implemented — this extends the existing OIDC path to be per-workspace,
    it does not add a second protocol.
    """

    __tablename__ = "workspace_sso_configs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), unique=True, index=True)
    issuer: Mapped[str] = mapped_column(String(512))
    client_id: Mapped[str] = mapped_column(String(255))
    client_secret: Mapped[str] = mapped_column(String(255))
    enabled: Mapped[bool] = mapped_column(default=True)
    # A real, random per-workspace bearer token for SCIM provisioning requests
    # (Phase 3: "SSO/SAML+SCIM extension") — rotate via the settings endpoint,
    # never returned again after creation except on explicit rotation.
    # SHA-256 digest only (app.auth.security.hash_api_token).
    scim_token_hash: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class ContactMessage(Base):
    """
    A real submission from the public marketing site's Contact page — not
    tied to any workspace (the sender isn't a VeriSprint user yet, that's
    the point of the form). Surfaces in the Super-Admin Dashboard so a real
    person sees it, and best-effort emails the internal team the moment it
    arrives — see `POST /contact`.
    """

    __tablename__ = "contact_messages"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255), index=True)
    reason: Mapped[str] = mapped_column(String(64))  # demo_request | enterprise | security | bug_report | other
    message: Mapped[str] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(nullable=True)
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class AIToolSubscription(Base):
    """
    A workspace's own AI coding tool spend — GitHub Copilot, Cursor, Claude
    Code, Windsurf, etc. — entered by the workspace, not inferred. This is
    deliberately scoped to a workspace's own subscriptions and never makes a
    comparative claim about any vendor's product; it exists to sit next to
    the AI Contribution Tracker's adoption percentage (app/routers/contributions.py)
    and Cost Capitalization (app/routers/capitalization.py) so a workspace can
    see what it's paying for AI tooling next to what it's measurably getting
    from it — see `GET /ai-tool-costs/report`.
    """

    __tablename__ = "ai_tool_subscriptions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    tool_name: Mapped[str] = mapped_column(String(120))
    seat_count: Mapped[int] = mapped_column(default=1)
    cost_per_seat_usd: Mapped[float] = mapped_column(Float)
    billing_period: Mapped[str] = mapped_column(String(16))  # monthly | annual
    started_on: Mapped[date] = mapped_column(Date)
    ended_on: Mapped[date | None] = mapped_column(Date, nullable=True)  # null = still active
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class PricingPlan(Base):
    """
    The live, admin-editable price for one self-serve WorkspacePlanTier
    (team/growth/agency — FREE and ENTERPRISE are never sold through
    Checkout, see app/routers/billing.py). This table is the single source
    of truth for "how much does this tier cost" — `apps/marketing`'s pricing
    page and the Checkout flow both read it live, and a Super Admin edit
    here is what should ever change a price, never a manual edit to a
    provider's dashboard or an env var redeploy.

    Editing `price_usd` does not mutate a provider's existing Price/Plan
    object in place — Stripe Prices are immutable by design, and even where
    a provider allows in-place edits (Paystack does), silently reprising an
    object a currently-subscribed customer is already attached to would
    change what they're charged without their consent. Instead, saving a
    new price creates a *new* provider-side Price/Plan and repoints
    `stripe_price_id`/`paystack_plan_code` at it — new Checkout sessions use
    the new price; existing subscriptions keep their original price until
    that customer changes plans through the Billing Portal.
    """

    __tablename__ = "pricing_plans"

    id: Mapped[uuid.UUID] = _uuid_pk()
    tier: Mapped[WorkspacePlanTier] = mapped_column(Enum(WorkspacePlanTier), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    price_usd: Mapped[float] = mapped_column(Float)
    billing_interval: Mapped[str] = mapped_column(String(16), default="month")  # month | year
    is_active: Mapped[bool] = mapped_column(default=True)
    # Provider-side objects auto-created/rotated by app/routers/pricing.py
    # whenever price_usd changes — never hand-entered.
    stripe_price_id: Mapped[str | None] = mapped_column(String(255))
    paystack_plan_code: Mapped[str | None] = mapped_column(String(255))
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Service(Base):
    """
    Data segmentation (Phase 7 competitor-parity): a named multi-repo
    grouping — "which repos make up this logical service" — the Repo
    dimension every panel already filters by, extended to span more than one
    repo at a time. A repo belongs to at most one Service (`Repo.service_id`);
    there's no many-to-many here because a repo being one team's one
    service's code is the common case this is built for, not a repo shared
    across services.
    """

    __tablename__ = "services"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Team(Base):
    """
    Data segmentation (Phase 7 competitor-parity): a named group of GitHub
    logins — the People dimension (see app/metrics.py's `authors` filter)
    extended to a whole team at once instead of one person at a time. Plain
    JSON list of logins, not a join table to `User` rows: most GitHub
    contributors a workspace wants to group were never required to create a
    VeriSprint account (same reasoning as Sprint.planned_ticket_keys being a
    plain list rather than a join table).
    """

    __tablename__ = "teams"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    member_github_logins: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RefreshToken(Base):
    """
    Issued refresh token tracking for single-use rotation with family-level
    reuse detection. Replaying an already-used `jti` immediately revokes the
    entire `family_id`.
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = _uuid_pk()
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    subject_type: Mapped[str] = mapped_column(String(16), index=True)  # user | admin
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None] = mapped_column(nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(nullable=True)
    replaced_by_jti: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class WebhookEvent(Base):
    """
    Idempotent webhook inbox for Stripe, Paystack, and GitHub deliveries.
    Stores payload + delivery state so duplicate deliveries short-circuit and
    failed events can be retried or replayed by operators.
    """

    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint("provider", "event_id", name="uq_webhook_events_provider_event_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    provider: Mapped[str] = mapped_column(String(32), index=True)  # stripe | paystack | github
    event_id: Mapped[str] = mapped_column(String(255))
    event_type: Mapped[str] = mapped_column(String(128))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="received", index=True)  # received | processed | failed
    attempts: Mapped[int] = mapped_column(default=1)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
    processed_at: Mapped[datetime | None] = mapped_column(nullable=True)


class OutboxEvent(Base):
    """
    Transactional outbox for background worker jobs. Inserted in the same DB
    transaction as domain writes and dispatched to Redis/arq only after commit.
    """

    __tablename__ = "outbox_events"

    id: Mapped[uuid.UUID] = _uuid_pk()
    job_name: Mapped[str] = mapped_column(String(128), index=True)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)  # pending | dispatched | failed
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    dispatched_at: Mapped[datetime | None] = mapped_column(nullable=True)


class AssuranceProject(Base):
    """
    Phase 2 Software Delivery Assurance: a verification scope pairing one
    connected repository with an uploaded PRD / README / specification and an
    optional staging URL. Requirements extracted from the spec are verified
    against real repository commits, tests, and evidence items.
    """

    __tablename__ = "assurance_projects"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    spec_markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    staging_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    contractor_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    milestone_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contract_value_usd: Mapped[float | None] = mapped_column(nullable=True)
    milestone_amount_usd: Mapped[float | None] = mapped_column(nullable=True)
    approval_status: Mapped[str] = mapped_column(String(32), default="pending_review")  # pending_review | approved | changes_requested | disputed
    approval_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(nullable=True)
    last_audited_at: Mapped[datetime | None] = mapped_column(nullable=True)
    last_runtime_audited_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class ProjectRequirement(Base):
    """
    An individual verifiable requirement belonging to an AssuranceProject —
    either extracted from a PRD/README/spec or entered/edited directly by the user.
    """

    __tablename__ = "project_requirements"
    __table_args__ = (
        UniqueConstraint("project_id", "key", name="uq_project_requirements_project_key"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assurance_projects.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(64))  # e.g. "REQ-1"
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(64), default="general")  # auth | billing | api | ui | data | security | general
    priority: Mapped[str] = mapped_column(String(32), default="must")  # must | should | could
    source_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Requirement baselines (Phase 3, VS-02): the confirmed baseline that last set
    # this row, its acceptance criteria and exact source excerpt, a hash of its
    # content (unchanged across versions = results carried over), and when a
    # newer baseline dropped it (retired rows keep their verification history).
    baseline_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("requirement_baselines.id", ondelete="SET NULL"), nullable=True, index=True
    )
    acceptance_criteria: Mapped[list | None] = mapped_column(JSON, nullable=True)
    source_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    retired_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class RequirementBaseline(Base):
    """One version of a project's requirements source (Phase 3, VS-02, A01).

    Holds the exact source text and its SHA-256 plus the candidate
    requirements extracted from it. Drafts are reviewed (ambiguous candidates
    edited or explicitly accepted) and confirmed by a reviewer or admin with an
    optimistic `lock_version`; confirming makes them the project's live
    requirements and supersedes the previous confirmed version, which stays
    as history.
    """

    __tablename__ = "requirement_baselines"
    __table_args__ = (UniqueConstraint("project_id", "version", name="uq_requirement_baselines_project_version"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assurance_projects.id", ondelete="CASCADE"), index=True)
    version: Mapped[int]
    status: Mapped[str] = mapped_column(String(16))  # draft | confirmed | superseded
    source_kind: Mapped[str] = mapped_column(String(16))  # markdown | text | migrated
    source_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_text: Mapped[str] = mapped_column(Text)
    source_sha256: Mapped[str] = mapped_column(String(64))
    requirements_json: Mapped[list] = mapped_column(JSON, default=list)
    lock_version: Mapped[int] = mapped_column(default=1, server_default="1")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    confirmed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RequirementVerification(Base):
    """
    Append-style verification snapshot for a ProjectRequirement. Every verdict
    carries its verification method (`static_evidence`, `llm_and_static`,
    `manual`), confidence band, matched file paths, and explicit gaps.
    """

    __tablename__ = "requirement_verifications"

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project_requirements.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)  # verified | partial | missing | unverifiable | pending
    confidence_band: Mapped[str] = mapped_column(String(16), default="low")  # high | medium | low
    score: Mapped[int] = mapped_column(default=0)
    method: Mapped[str] = mapped_column(String(32), default="static_evidence")  # static_evidence | llm_and_static | manual
    rationale: Mapped[str] = mapped_column(Text, default="")
    evidence_item_ids: Mapped[list] = mapped_column(JSON, default=list)
    matched_files: Mapped[list] = mapped_column(JSON, default=list)
    gaps: Mapped[list] = mapped_column(JSON, default=list)
    engine_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    verdict_details_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    verified_at: Mapped[datetime] = mapped_column(server_default=func.now())


class VerdictReview(Base):
    """
    Append-only human review of one requirement verdict (VS-07 / spec §18).

    A reviewer confirms the engine's verdict, overrides it with a written
    reason, or asks for a recheck. Rows are never updated or deleted: an
    override also writes a new `manual` RequirementVerification so the history
    shows both the engine's result and the human decision. The engine and AI
    models can never create these rows; only an authenticated human can.
    """

    __tablename__ = "verdict_reviews"
    __table_args__ = (
        CheckConstraint("decision in ('confirm','override','request_recheck')", name="ck_verdict_reviews_decision"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    verification_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("requirement_verifications.id", ondelete="CASCADE"), index=True
    )
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project_requirements.id", ondelete="CASCADE"), index=True
    )
    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    decision: Mapped[str] = mapped_column(String(24))  # confirm | override | request_recheck
    original_status: Mapped[str] = mapped_column(String(32))
    final_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class VerificationShadowResult(Base):
    """
    Engine v3 result recorded in shadow mode (ADR-0008).

    The primary verdict a customer sees still comes from the configured
    engine (RequirementVerification); this row records what the evidence-first
    engine concluded for the same requirement at the same time, so the two can
    be compared before v3 is trusted. Never read by verdict display, coverage,
    PR checks or reports. Rows are written by the engine only, never edited.
    """

    __tablename__ = "verification_shadow_results"
    __table_args__ = (
        CheckConstraint(
            "status in ('verified','partial','missing','contradicted','inconclusive','unverifiable','blocked')",
            name="ck_verification_shadow_results_status",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project_requirements.id", ondelete="CASCADE"), index=True
    )
    primary_verification_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("requirement_verifications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    engine_version: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))            # v3 status incl. blocked
    confidence: Mapped[str] = mapped_column(String(16))
    primary_engine_version: Mapped[str] = mapped_column(String(32))
    primary_status: Mapped[str] = mapped_column(String(32))
    snapshot_complete: Mapped[bool] = mapped_column(default=False)
    latency_ms: Mapped[int] = mapped_column(default=0)
    ai_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    details_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RuntimeTestTarget(Base):
    """
    A URL the workspace has confirmed is a test environment (ADR-0009).

    HTTP and browser runtime jobs may only point at a confirmed, unrevoked
    target, referenced by id; a job never takes a raw URL. Observations from a
    job are `authorized` only through this record.
    """

    __tablename__ = "runtime_test_targets"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    label: Mapped[str] = mapped_column(String(120))
    base_url: Mapped[str] = mapped_column(String(512))
    confirmed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    confirmed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(nullable=True)
    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class RuntimeJob(Base):
    """
    One isolated execution of a customer repository at a commit (ADR-0009).

    The API only records the request; execution happens on the separate runner
    fleet through `app.runtime_runner`. `state` moves only through
    `app.runtime_runner.states.transition`. Secrets are never stored: only
    their names, in `secret_names`.
    """

    __tablename__ = "runtime_jobs"
    # Mirrors c4e8a2f61d97 so the models and the migrated schema agree (tests/test_schema_drift.py).
    __table_args__ = (
        CheckConstraint("state in ('queued', 'dispatched', 'running', 'cancelling', 'completed', 'failed', "
                        "'timed_out', 'cancelled')", name="ck_runtime_jobs_state"),
        CheckConstraint("target_kind in ('tests', 'http', 'browser')", name="ck_runtime_jobs_target_kind"),
        CheckConstraint("cleanup_status in ('pending', 'confirmed', 'failed', 'not_needed')",
                        name="ck_runtime_jobs_cleanup_status"),
        CheckConstraint("vcpus > 0 and memory_mb > 0 and disk_mb > 0 and wall_clock_seconds > 0",
                        name="ck_runtime_jobs_limits_positive"),
        CheckConstraint("target_url is null or target_id is not null", name="ck_runtime_jobs_external_target"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assurance_projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    commit_sha: Mapped[str] = mapped_column(String(64))
    target_kind: Mapped[str] = mapped_column(String(16))  # tests | http | browser
    target_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("runtime_test_targets.id"), nullable=True)
    target_url: Mapped[str | None] = mapped_column(String(512), nullable=True)  # None = app started inside the sandbox
    target_authorized: Mapped[bool] = mapped_column(default=False)
    state: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    spec_json: Mapped[dict] = mapped_column(JSON, default=dict)
    vcpus: Mapped[int] = mapped_column()
    memory_mb: Mapped[int] = mapped_column()
    disk_mb: Mapped[int] = mapped_column()
    wall_clock_seconds: Mapped[int] = mapped_column()
    egress_allowlist: Mapped[list] = mapped_column(JSON, default=list)
    secret_names: Mapped[list] = mapped_column(JSON, default=list)
    runner_job_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_requested_at: Mapped[datetime | None] = mapped_column(nullable=True)
    cancel_requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    cleanup_status: Mapped[str] = mapped_column(String(16), default="not_needed")  # pending|confirmed|failed|not_needed
    cleanup_attempts: Mapped[int] = mapped_column(default=0)
    artifact_hashes: Mapped[list] = mapped_column(JSON, default=list)
    test_results_json: Mapped[list] = mapped_column(JSON, default=list)
    observations_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    dispatched_at: Mapped[datetime | None] = mapped_column(nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(nullable=True)
    deadline_at: Mapped[datetime | None] = mapped_column(nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(nullable=True)
    cleaned_up_at: Mapped[datetime | None] = mapped_column(nullable=True)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class RuntimeJobArtifact(Base):
    """An evidence file a runtime job produced, stored by sha256 (verified by the API on download)."""

    __tablename__ = "runtime_job_artifacts"
    __table_args__ = (UniqueConstraint("job_id", "sha256", name="uq_runtime_job_artifacts_job_sha"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runtime_jobs.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(512))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    content_type: Mapped[str] = mapped_column(String(128))
    storage_key: Mapped[str] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RuntimeJobEvent(Base):
    """Append-only execution audit log of a runtime job (state changes, runner steps, teardown)."""

    __tablename__ = "runtime_job_events"

    id: Mapped[uuid.UUID] = _uuid_pk()
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runtime_jobs.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    actor: Mapped[str] = mapped_column(String(64))  # orchestrator | runner | reaper | user:<id>
    event: Mapped[str] = mapped_column(String(64))
    from_state: Mapped[str | None] = mapped_column(String(16), nullable=True)
    to_state: Mapped[str | None] = mapped_column(String(16), nullable=True)
    detail_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())


class AssuranceFinding(Base):
    """
    Phase 3a Static Application Auditor finding scoped to an AssuranceProject.
    Captures concrete placeholder/mock code, hardcoded secrets, missing tests,
    dead code/TODOs, risk signals, and unreviewed merged PRs with file paths
    and actionable recommendations.
    """

    __tablename__ = "assurance_findings"

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assurance_projects.id", ondelete="CASCADE"), index=True)
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    severity: Mapped[str] = mapped_column(String(16), index=True)  # critical | high | medium | low
    category: Mapped[str] = mapped_column(String(32), index=True)  # placeholder_mock | security_secret | missing_tests | dead_code_todo | unreviewed_pr
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    evidence_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    method: Mapped[str] = mapped_column(String(32), default="static_scan")
    recommendation: Mapped[str] = mapped_column(Text, default="")
    detected_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AssuranceAuditRun(Base):
    """
    Phase 4 per-audit cost and compute telemetry record for an AssuranceProject.
    Measures duration, scanned volume, runtime probes, and LLM token usage so
    pricing tiers and audit cost caps are grounded in real unit economics.
    """

    __tablename__ = "assurance_audit_runs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assurance_projects.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"))
    run_type: Mapped[str] = mapped_column(String(32))  # requirement_verify | static_audit | runtime_probe
    duration_ms: Mapped[int] = mapped_column(default=0)
    commits_scanned: Mapped[int] = mapped_column(default=0)
    diffs_scanned: Mapped[int] = mapped_column(default=0)
    bytes_scanned: Mapped[int] = mapped_column(default=0)
    probes_executed: Mapped[int] = mapped_column(default=0)
    llm_input_tokens: Mapped[int] = mapped_column(default=0)
    llm_output_tokens: Mapped[int] = mapped_column(default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(default=0.0)
    # A18: a run that hit the monthly cost cap stops between work items, keeps
    # what it finished and records it here. status: completed | stopped_budget
    status: Mapped[str] = mapped_column(String(24), default="completed", server_default="completed")
    stop_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    items_planned: Mapped[int] = mapped_column(default=0, server_default="0")
    items_completed: Mapped[int] = mapped_column(default=0, server_default="0")
    budget_remaining_usd: Mapped[float | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AssuranceSnapshot(Base):
    """
    Phase 6 continuous assurance snapshot capturing point-in-time readiness,
    requirement statuses, and finding fingerprints so subsequent runs can
    detect regressions ("was ready yesterday, isn't today").
    """

    __tablename__ = "assurance_snapshots"

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Filled by a DB trigger from the parent row (migration d7e1f4b9a3c6, M3);
    # a write naming a different workspace than the parent's is rejected.
    workspace_id: Mapped[uuid.UUID | None] = _tenant_workspace_id()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assurance_projects.id", ondelete="CASCADE"), index=True)
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"), index=True)
    trigger: Mapped[str] = mapped_column(String(32))  # requirement_verify | static_audit | runtime_probe | push_webhook
    readiness_status: Mapped[str] = mapped_column(String(32))
    coverage_pct: Mapped[float] = mapped_column(default=0.0)
    verified_count: Mapped[int] = mapped_column(default=0)
    partial_count: Mapped[int] = mapped_column(default=0)
    missing_count: Mapped[int] = mapped_column(default=0)
    critical_findings: Mapped[int] = mapped_column(default=0)
    high_findings: Mapped[int] = mapped_column(default=0)
    medium_findings: Mapped[int] = mapped_column(default=0)
    requirement_statuses_json: Mapped[dict] = mapped_column(JSON, default=dict)
    finding_keys_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


@event.listens_for(EvidenceItem, "before_update")
def _prevent_evidence_item_mutation(mapper, connection, target) -> None:
    raise ValueError("EvidenceItem records are append-only and cannot be mutated")


class Milestone(Base):
    """A delivery milestone on an assurance project (Phase 4, VS-07).

    Holds the agreed scope (the confirmed requirements baseline version at
    creation), due date and optional contract reference. Status moves only
    through the milestone endpoints; every change is also a MilestoneEvent.
    """

    __tablename__ = "milestones"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assurance_projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    due_date: Mapped[date | None] = mapped_column(nullable=True)
    contract_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    baseline_version: Mapped[int | None] = mapped_column(nullable=True)
    # open | submitted | changes_requested | accepted | rejected | disputed
    status: Mapped[str] = mapped_column(String(24), default="open", server_default="open")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class MilestoneSubmission(Base):
    """An immutable delivery claim: a resolved commit SHA, never a branch name."""

    __tablename__ = "milestone_submissions"
    __table_args__ = (UniqueConstraint("milestone_id", "version", name="uq_milestone_submissions_version"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    milestone_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("milestones.id", ondelete="CASCADE"), index=True)
    version: Mapped[int]
    delivery_ref: Mapped[str] = mapped_column(String(64))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class MilestoneCheck(Base):
    """One verification of a submission, frozen as a report version. A recheck
    adds a new attempt; earlier attempts are never changed."""

    __tablename__ = "milestone_checks"
    __table_args__ = (UniqueConstraint("submission_id", "attempt", name="uq_milestone_checks_attempt"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    submission_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("milestone_submissions.id", ondelete="CASCADE"), index=True)
    attempt: Mapped[int]
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("report_documents.id"))
    readiness: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    triggered_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class MilestoneEvent(Base):
    """Append-only milestone history (submissions, checks, decisions, comments,
    disputes, recheck requests). A database trigger rejects UPDATE and DELETE."""

    __tablename__ = "milestone_events"

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Insertion order: events in one transaction share created_at.
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), unique=True)
    milestone_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("milestones.id", ondelete="CASCADE"), index=True)
    submission_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("milestone_submissions.id"), nullable=True)
    check_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("milestone_checks.id"), nullable=True)
    # created | submitted | checked | decision | comment | dispute | recheck_requested | client_access_granted | client_access_revoked
    kind: Mapped[str] = mapped_column(String(32))
    decision: Mapped[str | None] = mapped_column(String(24), nullable=True)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_label: Mapped[str] = mapped_column(String(255))
    actor_role: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class MilestoneClientAccess(Base):
    """Grants one CLIENT user access to one milestone. Revoked or expired
    grants deny everything, including report PDFs (A14)."""

    __tablename__ = "milestone_client_access"

    id: Mapped[uuid.UUID] = _uuid_pk()
    milestone_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("milestones.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    granted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class FindingHistory(Base):
    """Identity of a finding across audit runs (Phase 5, VS-06, A20).

    `assurance_findings` holds only what the latest run found; this table keeps
    each fingerprint's lifecycle: open, resolved when a run no longer finds it,
    reopened (with the new evidence) when it comes back.
    """

    __tablename__ = "finding_history"
    __table_args__ = (UniqueConstraint("project_id", "fingerprint", name="uq_finding_history_project_fp"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assurance_projects.id", ondelete="CASCADE"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))  # sha256 of severity:category:file:title
    severity: Mapped[str] = mapped_column(String(16))
    category: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    state: Mapped[str] = mapped_column(String(16), default="open")  # open | resolved
    first_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(nullable=True)
    reopened_count: Mapped[int] = mapped_column(default=0, server_default="0")
    last_evidence_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_revision: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AssuranceAlert(Base):
    """One alert item, unique by `dedupe_key` so a repeated run never alerts
    twice for the same finding episode or the same revision's regression."""

    __tablename__ = "assurance_alerts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assurance_projects.id", ondelete="CASCADE"), index=True)
    dedupe_key: Mapped[str] = mapped_column(String(160), unique=True)
    kind: Mapped[str] = mapped_column(String(32))  # finding_opened | finding_reopened | requirement_regressed
    detail: Mapped[str] = mapped_column(Text)
    revision: Mapped[str | None] = mapped_column(String(64), nullable=True)
    delivered_via: Mapped[list | None] = mapped_column(JSON, nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class UsageLedgerEntry(Base):
    """One charge per logical run (A11). `idempotency_key` is unique, so a
    duplicate webhook or a restarted worker can't charge or run twice."""

    __tablename__ = "usage_ledger"

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True)
    kind: Mapped[str] = mapped_column(String(32))  # push_reverify | pr_check
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assurance_projects.id", ondelete="SET NULL"), nullable=True)
    revision: Mapped[str | None] = mapped_column(String(64), nullable=True)
    units: Mapped[int] = mapped_column(default=1, server_default="1")
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PrCheckRun(Base):
    """A claim/diff check tied to one pull request head SHA (A10). When the PR
    gets a new head, earlier runs become stale and point at the newer SHA."""

    __tablename__ = "pr_check_runs"
    __table_args__ = (Index("ix_pr_check_runs_repo_pr", "repo_id", "pr_number"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    repo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repos.id"))
    pr_number: Mapped[int | None] = mapped_column(nullable=True)
    head_sha: Mapped[str] = mapped_column(String(64))
    input_hash: Mapped[str] = mapped_column(String(64))
    passed: Mapped[bool]
    requires_human_approval: Mapped[bool]
    summary: Mapped[str] = mapped_column(Text)
    result_json: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="current")  # current | stale
    superseded_by_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stale_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # GitHub check publishing needs GitHub App credentials; without them this
    # stays "not_published" with the reason, never "published".
    publish_status: Mapped[str] = mapped_column(String(24), default="not_published")
    publish_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


@event.listens_for(MilestoneEvent, "before_update")
def _prevent_milestone_event_mutation(mapper, connection, target) -> None:
    raise ValueError("MilestoneEvent records are append-only and cannot be mutated")


@event.listens_for(AuditLogEntry, "before_update")
def _prevent_audit_log_mutation(mapper, connection, target) -> None:
    raise ValueError("AuditLogEntry records are append-only and cannot be mutated")
