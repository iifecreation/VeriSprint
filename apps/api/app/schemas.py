"""Pydantic (API) schemas — request/response shapes, kept separate from ORM models."""
import re
import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.verification.contract import CONTRACT_VERSION, ENFORCEMENT
from app.verification.contract import view as contract_view


class RepoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    default_branch: str
    is_active: bool
    slack_channel_id: str | None = None
    service_id: uuid.UUID | None = None


class RepoUpdate(BaseModel):
    slack_channel_id: str | None = None
    service_id: uuid.UUID | None = None


class EvidenceItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    commit_id: uuid.UUID | None = None
    pull_request_snapshot_id: uuid.UUID | None = None
    ticket_key: str | None
    kind: str
    description: str
    file_path: str | None
    line_range: str | None
    created_at: datetime


class ConfidenceScoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_id: uuid.UUID
    score: int
    rationale: str
    evidence_item_ids: list[str]
    computed_at: datetime


class ReconciliationFlagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_id: uuid.UUID | None
    repo_id: uuid.UUID | None
    person_github_login: str | None
    commit_id: uuid.UUID | None
    flag_type: str
    question: str
    detail_json: dict
    is_resolved: bool
    created_at: datetime


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    title: str
    status: str
    assignee_github_login: str | None
    acceptance_criteria: str | None = None
    confidence: ConfidenceScoreOut | None = None
    flags: list[ReconciliationFlagOut] = []


class TicketCreate(BaseModel):
    repo_id: uuid.UUID
    key: str
    title: str
    description: str | None = None
    status: str
    assignee_github_login: str | None = None
    source: str = "manual"


class StandupUpdateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repo_id: uuid.UUID
    author_github_login: str
    date: datetime
    draft_text: str
    posted_to_slack: bool


class StandupDraftUpdate(BaseModel):
    """Editable fields of an auto-drafted standup — just the text. The
    author polishes the auto-draft into what they actually post; commit
    provenance and date are facts, not edits."""
    draft_text: str


class RepoChatQuery(BaseModel):
    repo_id: uuid.UUID
    question: str = Field(min_length=1, max_length=2000)
    # The asker is always the authenticated user; a client-sent `asked_by` is ignored.


class ChatCitation(BaseModel):
    n: int  # the [n] marker used in the answer text
    evidence_id: uuid.UUID
    kind: str
    description: str
    ticket_key: str | None
    file_path: str | None
    line_range: str | None
    ref: str | None  # "commit 1a2b3c4" or "PR #12"
    created_at: datetime


class RepoChatAnswer(BaseModel):
    answer: str
    abstained: bool
    abstain_reason: Literal["no_relevant_evidence", "not_supported"] | None
    citations: list[ChatCitation]


class ChatQueryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repo_id: uuid.UUID
    asked_by: str | None
    question: str
    answer: str
    cited_evidence_ids: list[str]
    created_at: datetime


class TicketUpdate(BaseModel):
    status: str | None = None
    title: str | None = None
    description: str | None = None
    acceptance_criteria: str | None = None
    assignee_github_login: str | None = None


class SprintCreate(BaseModel):
    repo_id: uuid.UUID
    name: str
    start_date: datetime
    end_date: datetime
    planned_ticket_keys: list[str] = []


class SprintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repo_id: uuid.UUID
    name: str
    start_date: datetime
    end_date: datetime
    planned_ticket_keys: list[str]
    created_at: datetime


class BurndownPoint(BaseModel):
    day: datetime
    planned_tickets: int
    confidence_weighted_complete: float  # sum of (score/100) across planned tickets as of this day
    fully_shipped: int  # tickets with a confidence score >= 75 as of this day


class BurndownOut(BaseModel):
    sprint: SprintOut
    points: list[BurndownPoint]


class ReportDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repo_id: uuid.UUID
    report_type: str
    period_start: datetime | None
    period_end: datetime | None
    title: str
    summary_text: str
    status: str
    share_token: str | None
    custom_sections: list[str] | None = None
    created_at: datetime
    # Assurance reports (report_type "assurance") only.
    project_id: uuid.UUID | None = None
    version: int | None = None
    input_hash: str | None = None
    snapshot_json: dict | None = None


class GenerateReportRequest(BaseModel):
    repo_id: uuid.UUID
    title: str | None = None
    period_start: datetime | None = None  # required except for onboarding_doc
    period_end: datetime | None = None  # required except for onboarding_doc
    sprint_id: uuid.UUID | None = None  # required for sprint_rollup


class GenerateCustomReportRequest(BaseModel):
    repo_id: uuid.UUID
    title: str | None = None
    period_start: datetime
    period_end: datetime
    sections: list[str] = Field(min_length=1)


class ReportSectionOption(BaseModel):
    key: str
    label: str
    description: str


class ReportTemplateOption(BaseModel):
    key: str
    label: str
    description: str
    sections: list[str]


class CalibrationMonth(BaseModel):
    """One month of claim calibration for a whole repository. Deliberately
    carries no person: VeriSprint 2.0 doesn't rank individuals."""
    month: str  # YYYY-MM
    tickets_checked: int  # tickets with an evidence score computed that month
    tickets_supported: int  # latest score >= SUPPORTED_MIN and no open delivery flag
    tickets_with_open_flags: int
    avg_confidence_score: float
    supported_pct: float


class ROISummary(BaseModel):
    period_start: datetime
    period_end: datetime
    team_report_days: int  # distinct (repo, day) with a full team standup generated
    people_covered: int
    avg_standup_minutes: int
    hours_saved: float
    hourly_rate_usd: float | None
    dollars_saved: float | None  # null unless hourly_rate_usd is configured — never fabricated


class OrphanCommitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sha: str
    author_github_login: str
    message: str
    committed_at: datetime
    files_changed: int


class LogicalWorkUnit(BaseModel):
    ticket_key: str
    repo_full_names: list[str]
    commit_count: int
    commit_ids: list[uuid.UUID]
    first_committed_at: datetime
    last_committed_at: datetime


class ImpactMapEntry(BaseModel):
    file_path: str
    evidence_count: int
    kinds: list[str]


class AuditLogEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repo_id: uuid.UUID | None
    actor: str
    action: str
    entity_type: str
    entity_id: str
    before_json: dict | None
    after_json: dict | None
    created_at: datetime


class WorkspaceSettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    logo_url: str | None
    primary_color_hex: str
    avg_standup_minutes: int
    hourly_rate_usd: float | None
    updated_at: datetime


class PortalBranding(BaseModel):
    name: str
    logo_url: str | None
    primary_color_hex: str


class PublicPortalReportOut(BaseModel):
    title: str
    status: str
    summary_text: str | None
    version: int | None = None
    input_hash: str | None = None
    pdf_available: bool = False  # GET /portal/{token}/pdf
    period_start: datetime | None
    period_end: datetime | None
    branding: PortalBranding


_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def safe_logo_url(value: str | None) -> str | None:
    """A logo shown on public client portals: absolute https only, no
    credentials, bounded length. Anything else is refused (R18)."""
    if value is None or not value.strip():
        return None
    value = value.strip()
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or len(value) > 2048:
        raise ValueError("Logo URL must be an https:// address (up to 2048 characters).")
    return value


class WorkspaceSettingsUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    logo_url: str | None = None
    primary_color_hex: str | None = None
    avg_standup_minutes: int | None = Field(default=None, ge=1, le=240)
    # Was missing: the settings page sent it and it was silently dropped.
    hourly_rate_usd: float | None = Field(default=None, gt=0, le=10_000)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("Name can't be blank.")
        return v.strip() if v else v

    @field_validator("logo_url")
    @classmethod
    def _logo(cls, v: str | None) -> str | None:
        return safe_logo_url(v)

    @field_validator("primary_color_hex")
    @classmethod
    def _color(cls, v: str | None) -> str | None:
        if v is not None and not _HEX_COLOR.match(v):
            raise ValueError("Primary color must be a hex color like #1a2b3c.")
        return v


# --- Auth (spec Section 6) ---------------------------------------------------

class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str | None
    github_login: str | None
    name: str | None
    avatar_url: str | None
    role: str
    workspace_id: uuid.UUID | None
    last_login_at: datetime | None


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    user: UserOut


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class RefreshRequest(BaseModel):
    refresh_token: str


class SetPasswordRequest(BaseModel):
    token: str
    password: str = Field(min_length=10, max_length=256)


class RequestPasswordResetRequest(BaseModel):
    email: EmailStr


class InviteUserRequest(BaseModel):
    email: EmailStr
    role: str
    name: str | None = None


class ChangeRoleRequest(BaseModel):
    role: str


# --- Super-Admin Dashboard (spec Section 7) -----------------------------------

class AdminWorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    account_login: str
    plan_tier: str
    status: str
    mrr: float
    repo_count: int
    user_count: int
    created_at: datetime


class AdminWorkspaceUpdate(BaseModel):
    status: str | None = None
    plan_tier: str | None = None


class AdminAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    name: str | None
    last_login_at: datetime | None
    created_at: datetime
    mfa_enabled: bool = False

    @model_validator(mode="before")
    @classmethod
    def _mfa_flag(cls, data: Any) -> Any:
        # Never expose the secret; derive the flag from the ORM row.
        if hasattr(data, "mfa_enabled_at"):
            return {
                "id": data.id, "email": data.email, "name": data.name, "last_login_at": data.last_login_at,
                "created_at": data.created_at, "mfa_enabled": data.mfa_enabled_at is not None,
            }
        return data


class AdminLoginRequest(LoginRequest):
    # 6-digit authenticator code, or a recovery code (xxxxxxxx-xxxxxxxx).
    otp: str | None = Field(default=None, max_length=32)


class AdminMfaSetupOut(BaseModel):
    secret: str
    otpauth_uri: str


class AdminMfaCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class AdminMfaConfirmOut(BaseModel):
    recovery_codes: list[str]


class AdminTokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    admin: AdminAccountOut


class AdminSubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    plan_tier: str
    status: str
    mrr: float
    renewed_at: datetime | None
    payment_provider: str | None


class AdminWorkspaceSubscriptionOut(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    workspace_name: str
    account_login: str
    plan_tier: str
    status: str
    mrr: float
    payment_provider: str | None
    renewed_at: datetime | None
    trial_ends_at: datetime | None
    has_active_access: bool
    created_at: datetime


class ImpersonationTokenOut(BaseModel):
    access_token: str
    expires_in: int
    target_user_id: uuid.UUID
    target_user_email: str | None
    target_user_role: str


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str | None
    github_login: str | None
    name: str | None
    role: str
    workspace_id: uuid.UUID | None
    workspace_name: str | None = None
    last_login_at: datetime | None
    created_at: datetime


class ErrorEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID | None
    source: str
    severity: str
    message: str
    stack_ref: str | None
    resolved_at: datetime | None
    created_at: datetime


class SystemMetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    metric_name: str
    value: float
    workspace_id: uuid.UUID | None
    recorded_at: datetime


class RevenueSummary(BaseModel):
    total_mrr: float
    workspace_count: int
    by_plan_tier: dict[str, int]
    by_status: dict[str, int]
    # Real configuration state, not a claim: both keys present means the
    # provider can create checkouts *and* verify its webhooks.
    stripe_configured: bool = False
    paystack_configured: bool = False
    # Observed, not claimed (R15): when each provider last reached our
    # webhook, and how many of its events failed in the past 24 hours.
    stripe_last_webhook_at: datetime | None = None
    paystack_last_webhook_at: datetime | None = None
    stripe_failed_webhooks_24h: int = 0
    paystack_failed_webhooks_24h: int = 0


class FeatureFlagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    description: str | None
    enabled_globally: bool
    enabled_workspace_ids: list[str]
    min_plan_tier: str | None
    created_at: datetime
    updated_at: datetime


class FeatureFlagCreate(BaseModel):
    key: str
    description: str | None = None
    enabled_globally: bool = False
    min_plan_tier: str | None = None


class FeatureFlagUpdate(BaseModel):
    description: str | None = None
    enabled_globally: bool | None = None
    enabled_workspace_ids: list[str] | None = None
    min_plan_tier: str | None = None


class AdminOverview(BaseModel):
    workspace_count: int
    active_workspace_count: int
    user_count: int
    total_mrr: float
    open_error_count: int
    unresolved_flag_count: int
    open_contact_message_count: int


# --- Billing (spec Section 7) -------------------------------------------------

class CheckoutRequest(BaseModel):
    plan_tier: str
    success_url: str
    cancel_url: str
    provider: Literal["stripe", "paystack"] = "stripe"


class CheckoutResponse(BaseModel):
    checkout_url: str


class BillingPortalRequest(BaseModel):
    return_url: str


class BillingPortalResponse(BaseModel):
    portal_url: str


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    plan_tier: str
    status: str
    mrr: float
    payment_provider: str
    renewed_at: datetime | None
    created_at: datetime
    # Denormalized from Workspace for the dashboard's trial banner — see
    # app/billing_access.py for the actual access-control logic these two
    # fields describe; this is just a read-friendly summary of it.
    trial_ends_at: datetime | None = None
    has_active_access: bool = True
    # Set while a failed renewal is in its grace period (Phase 6).
    billing_grace_ends_at: datetime | None = None


class PricingPlanOut(BaseModel):
    id: uuid.UUID
    tier: str
    name: str
    price_usd: float
    billing_interval: str
    is_active: bool
    has_stripe_price: bool
    has_paystack_plan: bool
    updated_at: datetime


class PricingPlanUpdate(BaseModel):
    name: str | None = None
    # Paid tiers only: a $0 price would silently make the product free.
    price_usd: float | None = Field(default=None, gt=0, le=1_000_000)
    billing_interval: Literal["month", "year"] | None = None
    is_active: bool | None = None


class ResolvedFeatureFlags(BaseModel):
    flags: dict[str, bool]


# --- Phase 2 competitor-parity features ---------------------------------------

class DORAMetrics(BaseModel):
    period_start: datetime
    period_end: datetime
    deployed_pr_count: int
    deployment_frequency_per_day: float
    lead_time_for_changes_hours: float | None
    # Real once this workspace's repos send GitHub `deployment_status` events
    # (see app/routers/github_app.py, app/metrics.py) — null until then,
    # never a guessed number derived from PR/commit activity alone.
    change_failure_rate: float | None = None
    mean_time_to_restore_hours: float | None = None
    unavailable_metrics_note: str | None = (
        "Change Failure Rate and Mean Time to Restore require this workspace's repos to use the "
        "GitHub Deployments API — no deployment_status events received yet, so these are null "
        "rather than guessed."
    )


class ChangelogDay(BaseModel):
    day: datetime
    merged_pr_count: int
    commit_count: int
    entries: list[str]


class CodeHealthSignals(BaseModel):
    period_start: datetime
    period_end: datetime
    total_evidence_items: int
    test_added_count: int
    test_missing_count: int
    dead_code_count: int
    todo_count: int
    risk_count: int
    health_score: float | None


class ContributorStat(BaseModel):
    author_github_login: str
    commit_count: int
    ai_assisted_commit_count: int
    ai_assisted_pct: float


class ContributionReport(BaseModel):
    period_start: datetime
    period_end: datetime
    contributors: list[ContributorStat]
    method_note: str = "Detected via self-disclosed AI attribution in commit messages (e.g. Co-Authored-By trailers) — not a behavioral guess."


class CommitProvenanceOut(BaseModel):
    commit_id: uuid.UUID
    sha: str
    author_github_login: str
    message_summary: str
    committed_at: datetime
    # Null means "not yet analyzed" (worker hasn't run for this commit yet) —
    # never conflated with a real 0.
    original_engineering_lines: int | None
    ai_disclosed_lines: int | None
    duplicate_or_boilerplate_lines: int | None
    total_lines: int | None


class CodeProvenanceReport(BaseModel):
    period_start: datetime
    period_end: datetime
    total_original_engineering_lines: int
    total_ai_disclosed_lines: int
    total_duplicate_or_boilerplate_lines: int
    original_engineering_pct: float | None
    ai_disclosed_pct: float | None
    duplicate_or_boilerplate_pct: float | None
    analyzed_commit_count: int
    pending_commit_count: int
    commits: list[CommitProvenanceOut]
    method_note: str = (
        "AI-disclosed = commit message explicitly names an AI tool (Co-Authored-By trailer or "
        "'Generated with' line) — real disclosure, not a content-based guess. Duplicate/boilerplate = "
        "a line byte-identical to one already added earlier in this same repo's tracked history, or a "
        "near-zero-signal line (blank, punctuation-only, or a lockfile/vendored/generated file). "
        "Original engineering = everything else — new to this repo's history and not AI-disclosed. "
        "That label means exactly that, not 'verified human-written': undisclosed AI use is invisible "
        "to this signal, and a repo's first-ever ingested commit has nothing yet to compare against."
    )


class AllocationEntry(BaseModel):
    label: str
    commit_count: int
    additions: int
    deletions: int
    pct_of_commits: float


class AllocationReport(BaseModel):
    period_start: datetime
    period_end: datetime
    by_repo: list[AllocationEntry]
    by_person: list[AllocationEntry]


class RiskRadar(BaseModel):
    repo_id: uuid.UUID
    open_flags_by_type: dict[str, int]
    low_confidence_ticket_count: int
    stale_in_progress_ticket_count: int
    risk_score: float


class TeamGoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    repo_id: uuid.UUID | None
    parent_goal_id: uuid.UUID | None
    name: str
    metric_key: str
    direction: Literal["higher_is_better", "lower_is_better", "target_seeking"]
    target_value: float
    period_start: datetime
    period_end: datetime
    current_value: float | None = None
    progress_pct: float | None = None
    is_breaching: bool = False
    last_alert_sent_at: datetime | None = None
    created_at: datetime


class TeamGoalCreate(BaseModel):
    name: str
    repo_id: uuid.UUID | None = None
    parent_goal_id: uuid.UUID | None = None
    metric_key: str
    target_value: float
    period_start: datetime
    period_end: datetime


class IntegrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    provider: str
    status: str
    connected_at: datetime | None
    created_at: datetime


class IntegrationConnectRequest(BaseModel):
    provider: str
    config: dict = {}


# --- Phase 3 competitor-parity features ---------------------------------------

class ValueStreamStage(BaseModel):
    status: str
    avg_hours: float
    sample_count: int


class ValueStreamReport(BaseModel):
    period_start: datetime
    period_end: datetime
    stages: list[ValueStreamStage]
    tracked_ticket_count: int


class PullRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repo_id: uuid.UUID
    number: int
    title: str
    author_github_login: str
    state: str
    opened_at: datetime
    merged_at: datetime | None
    linked_ticket_key: str | None
    # PR Workflow Automation bookkeeping (Phase 4) — what VeriSprint has
    # actually done to this PR on GitHub, not a prediction of what it will do.
    policy_labels_applied: list[str] = []
    policy_reviewers_requested: list[str] = []
    policy_auto_approved_sha: str | None = None


class ReviewerSuggestion(BaseModel):
    file_path: str
    suggested_reviewers: list[str]
    basis: str


class PRAutoRouteResult(BaseModel):
    pr_number: int
    suggestions: list[ReviewerSuggestion]
    top_suggested_reviewers: list[str]


class ForecastPoint(BaseModel):
    date: datetime
    projected_confidence_weighted_complete: float


class DeliveryForecast(BaseModel):
    sprint_id: uuid.UUID
    method: str = (
        "Linear projection of the sprint's own confidence-weighted burndown velocity so far — "
        "a real statistical trend line, not a trained ML model."
    )
    current_confidence_weighted_complete: float
    planned_tickets: int
    velocity_per_day: float | None
    projected_completion_date: datetime | None
    projection_note: str | None = None


class CapitalizationEntry(BaseModel):
    category: str  # "capitalizable_new_development" | "non_capitalizable_maintenance"
    ticket_count: int
    commit_count: int
    estimated_hours: float
    estimated_cost_usd: float | None


class CapitalizationReport(BaseModel):
    period_start: datetime
    period_end: datetime
    hourly_rate_usd: float | None
    entries: list[CapitalizationEntry]
    method_note: str = (
        "Tickets are classified by real title/description keywords (bug|fix|hotfix|chore vs. "
        "feature|add|implement); hours are estimated from real commit volume in the period. "
        "Dollar figures stay null until an hourly rate is configured in Settings."
    )


class PulseSurveyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    question: str
    closes_at: datetime | None
    response_count: int = 0
    average_score: float | None = None
    created_at: datetime


class PulseSurveyCreate(BaseModel):
    question: str
    closes_at: datetime | None = None


class PulseSurveyResponseCreate(BaseModel):
    score: int = Field(ge=1, le=5)
    comment: str | None = None


class WorkingAgreementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    repo_id: uuid.UUID | None
    title: str
    body_markdown: str
    created_at: datetime
    updated_at: datetime


class WorkingAgreementUpsert(BaseModel):
    repo_id: uuid.UUID | None = None
    body_markdown: str


class WorkspaceSSOConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    issuer: str
    client_id: str
    enabled: bool
    has_scim_token: bool
    created_at: datetime


class WorkspaceSSOConfigUpsert(BaseModel):
    issuer: str
    client_id: str
    client_secret: str
    enabled: bool = True


CONTACT_REASONS = {"demo_request", "enterprise", "security", "bug_report", "other"}


class ContactMessageCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    reason: str = "other"
    message: str = Field(min_length=1, max_length=5000)


class ContactMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    reason: str
    message: str
    resolved_at: datetime | None
    created_at: datetime


class MCPConfigOut(BaseModel):
    has_token: bool


class AIToolSubscriptionCreate(BaseModel):
    tool_name: str = Field(min_length=1, max_length=120)
    seat_count: int = Field(gt=0)
    cost_per_seat_usd: float = Field(ge=0)
    billing_period: Literal["monthly", "annual"]
    started_on: date
    ended_on: date | None = None
    notes: str | None = None


class AIToolSubscriptionUpdate(BaseModel):
    tool_name: str | None = Field(default=None, min_length=1, max_length=120)
    seat_count: int | None = Field(default=None, gt=0)
    cost_per_seat_usd: float | None = Field(default=None, ge=0)
    billing_period: Literal["monthly", "annual"] | None = None
    started_on: date | None = None
    ended_on: date | None = None
    notes: str | None = None


class AIToolSubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    tool_name: str
    seat_count: int
    cost_per_seat_usd: float
    billing_period: str
    started_on: date
    ended_on: date | None
    notes: str | None
    created_at: datetime
    # Derived, not stored — every subscription's cost normalized to a
    # monthly figure (annual / 12) so mixed billing periods can be summed.
    monthly_cost_usd: float
    is_active: bool


class AIToolCostReportEntry(BaseModel):
    tool_name: str
    seat_count: int
    monthly_cost_usd: float


class AIToolCostReport(BaseModel):
    total_monthly_cost_usd: float
    active_subscription_count: int
    entries: list[AIToolCostReportEntry]
    subscriptions: list[AIToolSubscriptionOut]
    # Present only when a repo_id is passed — cross-references spend against
    # the AI Contribution Tracker's real, self-disclosed adoption signal for
    # that repo (app/routers/contributions.py), never a comparative claim
    # about any vendor's tool.
    repo_ai_assisted_pct: float | None = None
    cost_per_adoption_point_usd: float | None = None
    method_note: str = (
        "Spend is exactly what you entered, normalized to a monthly figure for mixed billing periods. "
        "Adoption is the AI Contribution Tracker's self-disclosed percentage for the selected repo — "
        "not a productivity or quality claim, and not a comparison between tools."
    )


# --- Git Efficiency & Quality Metrics (Phase 3 competitor-parity) -------------

class BenchmarkedValue(BaseModel):
    value: float | None
    band: Literal["elite", "good", "fair", "needs_focus"] | None = None
    unit: str = ""


class EfficiencyTrendPoint(BaseModel):
    week_start: date
    merged_pr_count: int
    avg_cycle_time_hours: float | None = None
    avg_pr_size_lines: float | None = None


class EfficiencyReport(BaseModel):
    period_start: datetime
    period_end: datetime
    merged_pr_count: int
    coding_time_hours: BenchmarkedValue
    pr_pickup_time_hours: BenchmarkedValue
    pr_review_time_hours: BenchmarkedValue
    deploy_time_hours: BenchmarkedValue
    cycle_time_hours: BenchmarkedValue
    merge_frequency_per_dev_per_week: BenchmarkedValue
    pr_size_lines: BenchmarkedValue
    review_depth_per_pr: float | None
    prs_merged_without_review_pct: float | None
    rework_rate_pct: BenchmarkedValue
    refactor_rate_pct: BenchmarkedValue
    change_failure_rate_pct: BenchmarkedValue
    mttr_hours: BenchmarkedValue
    weekly_trend: list[EfficiencyTrendPoint] = Field(default_factory=list)
    method_note: str = (
        "Rework Rate and Refactor Rate are file-level/shape-based heuristics, not true git-blame "
        "analysis. Deploy Time, Change Failure Rate, and MTTR are null until "
        "this workspace's repos send GitHub deployment_status events. Benchmark bands (Elite/Good/"
        "Fair/Needs Focus) are a reasonable midpoint of publicly-published industry convention, not "
        "a claim about where your org actually ranks."
    )


# --- Investment Profile (Phase 3 competitor-parity) ---------------------------

class InvestmentCategoryEntry(BaseModel):
    category: Literal["new_value", "feature_enhancements", "developer_experience", "keeping_the_lights_on"]
    ticket_count: int
    code_change_lines: int
    pct_of_categorized_lines: float
    target_pct: float


class InvestmentProfileReport(BaseModel):
    period_start: datetime
    period_end: datetime
    categories: list[InvestmentCategoryEntry]
    uncategorized_code_change_lines: int
    uncategorized_pct_of_total: float
    # Reuses the Git Efficiency Metrics panel's Rework Rate (app/metrics.py) as
    # a cross-cutting "wasted effort" lens — null for the same reasons that
    # metric can be null (no push-ingested commits with touched_file_paths in
    # this period), not a separate 5th slice of the categories pie.
    inefficiency_pool_pct: float | None
    method_note: str = (
        "Categories are classified from each linked ticket's title/description against a fixed, "
        "ordered keyword list (first match wins, not configurable yet, not an LLM guess). "
        "Work with no linked ticket, or whose ticket matches no keyword, "
        "is reported separately as 'uncategorized' rather than guessed into a bucket. Percentages "
        "are of *categorized* code-change volume (additions+deletions) and sum to 100% across the "
        "4 categories; uncategorized volume is reported alongside, not folded in. Inefficiency Pool "
        "reuses the Git Efficiency Metrics panel's Rework Rate heuristic as a cross-cutting measure "
        "— it already lives inside one of the 4 categories above, not a separate slice. Target "
        "percentages are a reasonable midpoint of publicly-published industry convention, not a "
        "claim about where your org should be."
    )


# --- Planning & Capacity Accuracy (Phase 5 competitor-parity) -----------------

class DeliveryAccuracyReport(BaseModel):
    sprint_id: uuid.UUID
    planned_ticket_count: int
    planned_completed_count: int
    added_completed_count: int
    total_completed_count: int
    planning_accuracy: BenchmarkedValue
    capacity_accuracy: BenchmarkedValue
    risk_quadrant: Literal["on_track", "capacity_mismatch", "scope_creep", "overcommitted"] | None
    method_note: str = (
        "Planning Accuracy = planned tickets that reached done, within this sprint's window, over all "
        "planned tickets. Capacity Accuracy = ALL tickets (planned + added mid-sprint) that reached done "
        "in-window, over planned tickets — it can be high even when Planning Accuracy is low if unplanned "
        "work displaced planned work (a 'scope creep' pattern). Both are null when the sprint had "
        "no planned tickets. A ticket with no TicketStatusChange history (predates that table) still counts "
        "toward Planning Accuracy if it's currently done, but never toward Capacity Accuracy — there's no "
        "timestamp confirming it finished specifically within this window."
    )


# --- Team & Service segmentation (Phase 7 competitor-parity) ------------------

class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    created_at: datetime
    repo_ids: list[uuid.UUID] = []


class ServiceCreate(BaseModel):
    name: str


class TeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    member_github_logins: list[str]
    created_at: datetime


class TeamCreate(BaseModel):
    name: str
    member_github_logins: list[str] = []


class TeamUpdate(BaseModel):
    name: str | None = None
    member_github_logins: list[str] | None = None


class WebhookEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: str
    event_id: str
    event_type: str
    status: str
    attempts: int
    last_error: str | None
    received_at: datetime
    processed_at: datetime | None


class TicketSyncRequest(BaseModel):
    repo_id: uuid.UUID
    provider: Literal["jira", "linear"]
    project_key: str | None = None


class TicketSyncResult(BaseModel):
    provider: Literal["jira", "linear"]
    created: int
    updated: int
    total: int


# --- Phase 2 Software Delivery Assurance (Requirement-to-Implementation) ------

class AssuranceCoverageSummary(BaseModel):
    total: int
    verified: int
    partial: int
    missing: int
    unverifiable: int
    pending: int                     # not checked: never run, or the requirement changed in a newer baseline
    coverage_pct: float              # verified / total (contract 1.0.0: a partial requirement is not half verified)
    contradicted: int = 0  # ADR-0002: the claimed implementation is a stub/placeholder
    inconclusive: int = 0  # ADR-0002: claims only, or no history to establish absence
    contract_version: str = CONTRACT_VERSION


class RequirementVerificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    requirement_id: uuid.UUID
    # not_assessed: the requirement changed in a newer baseline, so earlier results no longer apply.
    status: Literal["verified", "partial", "contradicted", "missing", "inconclusive", "unverifiable", "pending",
                    "not_assessed"]
    confidence_band: Literal["high", "medium", "low"]
    score: int
    method: str
    rationale: str
    evidence_item_ids: list[str]
    matched_files: list[str]
    gaps: list[str]
    verified_at: datetime
    engine_version: str | None = None
    # Strongest kind of evidence the requirement attained, taken as its weakest mandatory criterion. These levels are
    # not interchangeable: `static` (relevant code found), `test` (a meaningful test exists but was not run),
    # `executed_test` (it ran and passed against the revision), `runtime` (an authorised check of the running
    # application passed). `unassessed`: engine v1/v2, which do not grade evidence; treat as advisory, unvalidated.
    evidence_level: Literal["runtime", "executed_test", "test", "static", "none", "unassessed"] = "unassessed"
    needs_human_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    criteria_evidence: list["CriterionEvidenceOut"] = Field(default_factory=list)
    # complete: the whole repository at the newest commit was analysed; partial: only selected files were, so a
    # missing caller or registration is unknown rather than absent. None: not recorded (v1/v2, older v3 rows).
    repository_view: Literal["complete", "partial"] | None = None
    # What a `verified` rests on (behaviour | tested | implementation | ungraded); None for other statuses.
    verified_basis: str | None = None
    contract_version: str = CONTRACT_VERSION
    enforcement: str = ENFORCEMENT

    @model_validator(mode="before")
    @classmethod
    def _from_verdict_details(cls, data: Any) -> Any:
        if isinstance(data, dict):
            return data
        details = getattr(data, "verdict_details_json", None) or {}
        engine = getattr(data, "engine_version", None)
        out = {k: getattr(data, k) for k in ("id", "requirement_id", "status", "confidence_band", "score", "method",
                                             "rationale", "evidence_item_ids", "matched_files", "gaps", "verified_at")}
        out["engine_version"] = engine
        shown = contract_view(data)          # one definition for API, queue, MCP, reports and alerts
        out["needs_human_review"] = shown.needs_human_review
        out["review_reasons"] = shown.review_reasons
        out["verified_basis"] = shown.verified_basis
        if engine and engine.startswith("3.") and isinstance(details, dict):
            out["evidence_level"] = details.get("evidence_level") or "none"
            crit: list[dict[str, Any]] = []
            for c in details.get("criteria") or []:
                ob = c.get("obligation") or {}
                if not ob.get("checkable", True):
                    continue
                crit.append({"index": ob.get("index", len(crit)), "text": str(ob.get("text", ""))[:300],
                             "status": c.get("status", "unproven"), "evidence_level": c.get("evidence_level", "none"),
                             "relevance": c.get("evidence_relevance", "unassessed"),
                             "mandatory": bool(ob.get("mandatory", True))})
            out["criteria_evidence"] = crit
            cov = details.get("coverage") or {}
            if "snapshot_complete" in cov:
                out["repository_view"] = "complete" if cov["snapshot_complete"] else "partial"
        return out


class CriterionEvidenceOut(BaseModel):
    index: int
    text: str
    status: str
    evidence_level: Literal["runtime", "executed_test", "test", "static", "none"] = "none"
    relevance: Literal["relevant", "weak", "irrelevant", "unassessed"] = "unassessed"
    mandatory: bool = True


RequirementVerificationOut.model_rebuild()


class RequirementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    key: str
    title: str
    description: str
    category: str
    priority: str
    source_ref: str | None
    acceptance_criteria: list[str] | None = None
    source_excerpt: str | None = None
    baseline_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime
    latest_verification: RequirementVerificationOut | None = None


class RequirementCreate(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    description: str = ""
    category: str = "general"
    priority: Literal["must", "should", "could"] = "must"
    source_ref: str | None = None


class RequirementUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = None
    category: str | None = None
    priority: Literal["must", "should", "could"] | None = None
    source_ref: str | None = None


class AssuranceProjectCreate(BaseModel):
    repo_id: uuid.UUID
    name: str = Field(min_length=2, max_length=255)
    description: str | None = None
    spec_markdown: str | None = None
    staging_url: str | None = None
    contractor_name: str | None = None
    milestone_name: str | None = None
    contract_value_usd: float | None = Field(default=None, ge=0)
    milestone_amount_usd: float | None = Field(default=None, ge=0)
    auto_extract: bool = True


class MilestoneDecisionRequest(BaseModel):
    decision: Literal["approved", "changes_requested", "disputed"]
    notes: str = Field(default="", max_length=2000)
    # A16: approving while readiness is "not ready" needs an explicit override
    # and a written reason; both are kept in the audit trail.
    override_blockers: bool = False


class AuditDimensionOut(BaseModel):
    key: str
    label: str
    status: Literal["pass", "warning", "fail", "not_checked"]
    findings_count: int
    method: str
    summary: str


class VerificationHistoryPointOut(BaseModel):
    id: uuid.UUID
    trigger: str
    readiness_status: str
    coverage_pct: float
    verified_count: int
    partial_count: int
    missing_count: int
    critical_findings: int
    high_findings: int
    medium_findings: int
    created_at: datetime


class ExtractSpecRequest(BaseModel):
    spec_markdown: str = Field(min_length=4)
    replace_existing: bool = False


class AssuranceFindingCounts(BaseModel):
    total: int = 0
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0


class AssuranceFindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    repo_id: uuid.UUID
    severity: Literal["critical", "high", "medium", "low"]
    category: str
    title: str
    description: str
    file_path: str | None
    evidence_ref: str | None
    method: str
    recommendation: str
    detected_at: datetime
    # Lifecycle across runs (A20): when first seen, and how often it came back after being resolved.
    first_seen_at: datetime | None = None
    reopened_count: int = 0


class RuntimeAuditRequest(BaseModel):
    staging_url: str | None = None
    probe_paths: list[str] = Field(default_factory=list, max_length=10)
    confirm_non_production: bool = False


class AssuranceProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    repo_id: uuid.UUID
    name: str
    description: str | None
    staging_url: str | None
    contractor_name: str | None = None
    milestone_name: str | None = None
    contract_value_usd: float | None = None
    milestone_amount_usd: float | None = None
    approval_status: Literal["pending_review", "approved", "changes_requested", "disputed"] = "pending_review"
    approval_notes: str | None = None
    approved_by_email: str | None = None
    approved_at: datetime | None = None
    last_audited_at: datetime | None = None
    last_runtime_audited_at: datetime | None = None
    readiness_status: Literal["not_ready", "needs_review", "ready_static_only", "ready_verified", "not_audited"] = "not_audited"
    finding_counts: AssuranceFindingCounts = Field(default_factory=AssuranceFindingCounts)
    created_at: datetime
    updated_at: datetime
    coverage: AssuranceCoverageSummary


class AssuranceCostSummary(BaseModel):
    total_runs: int = 0
    total_duration_ms: int = 0
    total_llm_tokens: int = 0
    total_estimated_cost_usd: float = 0.0
    last_run_cost_usd: float | None = None
    plan_tier: str = "free"
    monthly_runs_used: int = 0
    monthly_runs_limit: int = 30
    monthly_cost_cap_usd: float = 2.0


class RequirementDeltaOut(BaseModel):
    key: str
    previous_status: str
    current_status: str


class AssuranceRegressionDiffOut(BaseModel):
    has_previous_snapshot: bool
    has_regression: bool
    readiness_regressed: bool
    previous_readiness: str | None
    current_readiness: str
    coverage_delta_pct: float
    regressed_requirements: list[RequirementDeltaOut] = Field(default_factory=list)
    improved_requirements: list[RequirementDeltaOut] = Field(default_factory=list)
    new_findings: list[str] = Field(default_factory=list)
    resolved_findings: list[str] = Field(default_factory=list)
    summary: str


class AssuranceAuditRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    run_type: str
    duration_ms: int
    commits_scanned: int
    diffs_scanned: int
    bytes_scanned: int
    probes_executed: int
    llm_input_tokens: int
    llm_output_tokens: int
    estimated_cost_usd: float
    status: Literal["completed", "stopped_budget"] = "completed"
    stop_reason: str | None = None
    items_planned: int = 0
    items_completed: int = 0
    created_at: datetime


class AgentCheckRequest(BaseModel):
    repo_full_name: str = Field(min_length=3, max_length=255)
    claims: list[Annotated[str, Field(max_length=2000)]] = Field(default_factory=list, max_length=25)
    # Bounded: the diff is regex-scanned in-process (finding S2). 2 MB covers
    # large real PRs; bigger diffs should go through a full audit run.
    diff_text: str | None = Field(default=None, max_length=2_000_000)
    commit_sha: str = "HEAD000"
    # With a PR number, commit_sha must be the PR head SHA: the result is tied
    # to that SHA and goes stale when the PR changes (A10).
    pr_number: int | None = Field(default=None, ge=1)


class AgentClaimCheckResult(BaseModel):
    claim: str
    status: Literal["verified", "partial", "contradicted", "missing", "inconclusive", "unverifiable"]
    confidence_band: Literal["high", "medium", "low"]
    score: int
    method: str
    matched_files: list[str]
    gaps: list[str]


class AgentCheckOut(BaseModel):
    passed: bool
    requires_human_approval: bool
    summary: str
    claim_results: list[AgentClaimCheckResult] = Field(default_factory=list)
    diff_findings: list[dict[str, str | None]] = Field(default_factory=list)
    # Set for PR checks (pr_number given).
    check_id: uuid.UUID | None = None
    pr_number: int | None = None
    head_sha: str | None = None
    status: Literal["current", "stale"] | None = None
    reused: bool = False
    superseded_runs: int = 0
    publish_status: str | None = None
    publish_detail: str | None = None


class PrCheckRunOut(BaseModel):
    id: uuid.UUID
    repo_full_name: str
    pr_number: int | None
    head_sha: str
    passed: bool
    requires_human_approval: bool
    summary: str
    status: Literal["current", "stale"]
    superseded_by_sha: str | None
    stale_reason: str | None
    publish_status: str
    publish_detail: str | None
    created_at: datetime


class AssuranceReportRequest(BaseModel):
    expires_in_days: int | None = Field(default=30, ge=1, le=365)


class AssuranceReportOut(BaseModel):
    report_id: uuid.UUID
    share_token: str
    portal_path: str
    title: str
    summary_markdown: str
    readiness_status: str
    coverage_pct: float
    expires_at: datetime | None
    created_at: datetime


class ImportTicketsRequest(BaseModel):
    statuses: list[str] | None = None
    ticket_keys: list[str] | None = None
    skip_existing: bool = True


class BaselineRequirementOut(BaseModel):
    key: str
    title: str
    description: str
    category: str
    priority: str
    acceptance_criteria: list[str]
    source_excerpt: str | None
    source_ref: str | None
    ambiguities: list[str]
    accepted_ambiguity: bool
    accepted_by: str | None
    content_hash: str
    # True when an import draft carried a live requirement over unchanged.
    carried_over: bool = False


class RequirementBaselineSummaryOut(BaseModel):
    id: uuid.UUID
    version: int
    status: Literal["draft", "confirmed", "superseded"]
    source_kind: str
    source_name: str | None
    source_sha256: str
    requirement_count: int
    unresolved_count: int  # ambiguous and not yet accepted
    lock_version: int
    created_at: datetime
    confirmed_at: datetime | None

    @classmethod
    def from_row(cls, b: Any) -> "RequirementBaselineSummaryOut":
        reqs = b.requirements_json or []
        return cls(id=b.id, version=b.version, status=b.status, source_kind=b.source_kind, source_name=b.source_name,
                   source_sha256=b.source_sha256, requirement_count=len(reqs),
                   unresolved_count=sum(1 for r in reqs if r.get("ambiguities") and not r.get("accepted_ambiguity")),
                   lock_version=b.lock_version, created_at=b.created_at, confirmed_at=b.confirmed_at)


class RequirementBaselineOut(RequirementBaselineSummaryOut):
    source_text: str
    requirements: list[BaselineRequirementOut]

    @classmethod
    def from_baseline(cls, b: Any) -> "RequirementBaselineOut":
        return cls(**RequirementBaselineSummaryOut.from_row(b).model_dump(), source_text=b.source_text,
                   requirements=[BaselineRequirementOut(**r) for r in b.requirements_json or []])


class BaselineCreate(BaseModel):
    source_text: str = Field(min_length=1, max_length=200_000)
    source_name: str | None = Field(default=None, max_length=255)
    source_kind: Literal["markdown", "text"] = "markdown"


class BaselineCandidateUpdate(BaseModel):
    lock_version: int
    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = None
    category: str | None = Field(default=None, max_length=64)
    priority: Literal["must", "should", "could"] | None = None
    acceptance_criteria: list[Annotated[str, Field(max_length=1000)]] | None = Field(default=None, max_length=50)


class BaselineConfirm(BaseModel):
    lock_version: int
    accept_as_written: list[str] = Field(default_factory=list, max_length=300)


class BaselineConfirmOut(BaseModel):
    baseline: RequirementBaselineOut
    added: list[str]
    changed: list[str]
    unchanged: list[str]
    retired: list[str]


class AssuranceProjectDetailOut(AssuranceProjectOut):
    spec_markdown: str | None
    baselines: list[RequirementBaselineSummaryOut] = Field(default_factory=list)
    latest_run: "AssuranceAuditRunOut | None" = None
    requirements: list[RequirementOut] = Field(default_factory=list)
    findings: list[AssuranceFindingOut] = Field(default_factory=list)
    cost_summary: AssuranceCostSummary = Field(default_factory=AssuranceCostSummary)
    latest_regression: AssuranceRegressionDiffOut | None = None
    audit_dimensions: list[AuditDimensionOut] = Field(default_factory=list)
    verification_history: list[VerificationHistoryPointOut] = Field(default_factory=list)


class ImportTicketsResponse(BaseModel):
    imported_count: int
    skipped_count: int
    # The draft the tickets were added to; reviewers confirm it like any baseline.
    baseline_id: uuid.UUID | None = None
    project: AssuranceProjectDetailOut


# --- Delivery risk & verification overview (Phase 2) -------------------------

class OverviewRiskOut(BaseModel):
    kind: str  # claim | flag | audit | requirement | orphan
    severity: str  # critical | high | medium | low
    title: str
    detail: str
    href: str


class OverviewProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    readiness_status: str
    requirements: dict[str, int]
    coverage_pct: float | None
    critical_findings: int
    high_findings: int
    last_audited_at: datetime | None
    approval_status: str


class DeliveryOverviewOut(BaseModel):
    generated_at: datetime
    claims: dict[str, int]
    requirements: dict[str, int]
    projects: list[OverviewProjectOut]
    risks: list[OverviewRiskOut]
    risk_total: int
    orphan_commits_30d: int
    open_flags: int
    freshness: dict[str, datetime | None]


class OnboardingStepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    key: str
    label: str
    status: str  # done | todo | in_progress | failed | blocked
    detail: str
    href: str | None = None


class OnboardingRepoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    full_name: str
    selected: bool
    in_plan: bool
    import_status: str
    import_error: str | None = None
    import_finished_at: datetime | None = None
    commit_count: int
    import_done: int = 0
    import_total: int | None = None


class OnboardingBudgetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    plan_tier: str
    max_repos: int | None
    selected_count: int
    history_days: int
    max_commits_per_repo: int
    confirmed_at: datetime | None = None


class OnboardingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    use_case: str | None
    use_cases: dict[str, str]
    steps: list[OnboardingStepOut]
    repos: list[OnboardingRepoOut]
    budget: OnboardingBudgetOut
    completed: int
    total: int
    complete: bool


class ReportVersionOut(BaseModel):
    """One assurance report version, without its full snapshot."""
    id: uuid.UUID
    project_id: uuid.UUID | None
    version: int
    title: str
    input_hash: str
    readiness_status: str
    readiness_label: str
    coverage_pct: float
    findings: dict[str, int]
    created_at: datetime

    @classmethod
    def from_report(cls, r: Any) -> "ReportVersionOut":
        es = (r.snapshot_json or {}).get("executive_summary", {})
        return cls(
            id=r.id, project_id=r.project_id, version=r.version or 0, title=r.title, input_hash=r.input_hash or "",
            readiness_status=es.get("readiness_status", ""), readiness_label=es.get("readiness_label", ""),
            coverage_pct=es.get("coverage_pct", 0.0), findings=es.get("findings", {}), created_at=r.created_at,
        )


class ReportShareIn(BaseModel):
    scope: Literal["summary", "full"] = "summary"
    expires_in_days: int = Field(ge=1, le=90)


class ReportShareOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    scope: str
    portal_path: str
    expires_at: datetime | None
    revoked: bool
    revoked_at: datetime | None = None
    created_at: datetime


# --- Phase 4: milestones, submissions, decisions, disputes, client access (VS-07, A14, A15) ---

MilestoneStatus = Literal["open", "submitted", "changes_requested", "accepted", "rejected", "disputed"]


class MilestoneCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    due_date: date | None = None
    contract_ref: str | None = Field(default=None, max_length=255)


class MilestoneSubmissionCreate(BaseModel):
    delivery_ref: str = Field(min_length=7, max_length=64, description="Commit SHA (7+ hex characters) of the delivery")
    notes: str = Field(default="", max_length=4000)


class MilestoneDecisionCreate(BaseModel):
    decision: Literal["accepted", "rejected", "changes_requested"]
    reason: str = Field(min_length=10, max_length=4000)
    override_blockers: bool = False


class MilestoneCommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class MilestoneDisputeCreate(BaseModel):
    reason: str = Field(min_length=10, max_length=4000)
    request_recheck: bool = True


class MilestoneRecheckCreate(BaseModel):
    reason: str = Field(min_length=10, max_length=4000)


class MilestoneClientGrant(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    expires_in_days: int | None = Field(default=None, ge=1, le=365)


class MilestoneCheckOut(BaseModel):
    id: uuid.UUID
    attempt: int
    report_id: uuid.UUID
    report_version: int
    input_hash: str
    readiness: str
    coverage_percent: float | None = None
    reason: str | None
    created_at: datetime


class MilestoneSubmissionOut(BaseModel):
    id: uuid.UUID
    version: int
    delivery_ref: str
    notes: str | None
    submitted_by: str | None
    created_at: datetime
    checks: list[MilestoneCheckOut]


class MilestoneEventOut(BaseModel):
    id: uuid.UUID
    kind: str
    decision: str | None
    body: str | None
    actor_label: str
    actor_role: str
    submission_id: uuid.UUID | None
    check_id: uuid.UUID | None
    created_at: datetime


class MilestoneClientAccessOut(BaseModel):
    id: uuid.UUID
    email: str
    expires_at: datetime | None
    revoked_at: datetime | None
    active: bool
    created_at: datetime


class MilestoneOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    project_name: str
    name: str
    due_date: date | None
    contract_ref: str | None
    baseline_version: int | None
    status: MilestoneStatus
    created_at: datetime
    latest_readiness: str | None = None
    open_recheck_request: bool = False


class MilestoneDetailOut(MilestoneOut):
    submissions: list[MilestoneSubmissionOut]
    events: list[MilestoneEventOut]
    client_access: list[MilestoneClientAccessOut] = []
