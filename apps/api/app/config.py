"""
Centralized settings, loaded from environment variables / .env.

Mirrors the env vars called out in the build brief:
GITHUB_APP_ID, GITHUB_APP_PRIVATE_KEY, GITHUB_WEBHOOK_SECRET, ANTHROPIC_API_KEY,
DATABASE_URL, VECTOR_DB_URL, SLACK_BOT_TOKEN, SLACK_SIGNING_SECRET,
JIRA_API_TOKEN (optional), OBJECT_STORAGE_BUCKET.
"""
import ipaddress
from functools import lru_cache
from urllib.parse import urlparse
from uuid import UUID

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_NON_PRODUCTION_ENVS = frozenset({"development", "dev", "test", "testing", "local"})
_INSECURE_SECRET_DEFAULTS = frozenset({
    "",
    "dev-secret-change-me",
    "dev-jwt-secret-change-me",
    "change-me",
    "secret",
})
_MIN_HMAC_SECRET_BYTES = 32


def is_production_like(env: str) -> bool:
    return env.strip().lower() not in _NON_PRODUCTION_ENVS


def validate_production_settings(settings: "Settings") -> None:
    """Fail closed when running outside dev/test with default, short, or empty secrets."""
    if not is_production_like(settings.env):
        return

    errors: list[str] = []
    if (
        settings.jwt_secret.strip() in _INSECURE_SECRET_DEFAULTS
        or len(settings.jwt_secret.encode("utf-8")) < _MIN_HMAC_SECRET_BYTES
    ):
        errors.append("JWT_SECRET must be set to a strong non-default secret (>= 32 bytes)")

    if (
        settings.session_secret.strip() in _INSECURE_SECRET_DEFAULTS
        or len(settings.session_secret.encode("utf-8")) < _MIN_HMAC_SECRET_BYTES
    ):
        errors.append("SESSION_SECRET must be set to a strong non-default secret (>= 32 bytes)")

    if not settings.github_webhook_secret.strip():
        errors.append("GITHUB_WEBHOOK_SECRET must be set in non-development environments")

    if settings.jwt_secret.strip() and settings.jwt_secret == settings.session_secret:
        errors.append("JWT_SECRET and SESSION_SECRET must be different values")

    if "verisprint:verisprint@" in settings.database_url:
        errors.append("DATABASE_URL must not use the default local-development password")

    runner = settings.runtime_runner_driver
    if runner not in ("disabled", "remote"):
        errors.append("RUNTIME_RUNNER_DRIVER must be 'disabled' or 'remote' outside dev/test")
    elif runner == "remote":
        if len(settings.runtime_runner_hmac_key.encode("utf-8")) < _MIN_HMAC_SECRET_BYTES:
            errors.append("RUNTIME_RUNNER_HMAC_KEY must be at least 32 bytes")
        if not (settings.runtime_runner_client_cert and settings.runtime_runner_client_key
                and settings.runtime_runner_ca_bundle):
            errors.append("RUNTIME_RUNNER_CLIENT_CERT, _CLIENT_KEY and _CA_BUNDLE are required (mTLS)")

    if errors:
        raise ValueError("Invalid production configuration: " + "; ".join(errors))


def _local_or_unspecified(host: str | None) -> bool:
    """localhost, loopback (127.0.0.1, ::1) or an all-interfaces address (0.0.0.0, ::): never a public URL."""
    if not host or host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_unspecified


def validate_public_urls(settings: "Settings") -> None:
    """For processes that serve users or send links (API, worker), not for
    one-off tools like migrations: outside dev/test every public base URL must
    be https and not localhost, or OAuth redirects, emailed links and CORS
    would point at plaintext or local addresses."""
    if not is_production_like(settings.env):
        return
    errors = []
    for name in ("api_base_url", "web_base_url", "admin_base_url", "marketing_base_url"):
        parsed = urlparse(getattr(settings, name))
        if parsed.scheme != "https" or _local_or_unspecified(parsed.hostname):
            errors.append(f"{name.upper()} must be a public https:// URL")
    if errors:
        raise ValueError("Invalid production configuration: " + "; ".join(errors))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # App. Ports 58000/53000, not the usual 8000/3000 — this repo sits next to
    # other local projects on this machine that already hold those ports; see
    # docker-compose.yml for the same reasoning on the Postgres/Redis ports.
    env: str = Field(default="development", alias="ENV")
    api_base_url: str = Field(default="http://localhost:58000", alias="API_BASE_URL")
    web_base_url: str = Field(default="http://localhost:53000", alias="WEB_BASE_URL")
    # Separate frontend deploys (spec: admin console split from the product
    # app) — both need CORS + admin_base_url doubles as the SCIM/OIDC
    # audience-adjacent origin. marketing_base_url currently makes no
    # API-mutating calls but is allowed anyway so a future one doesn't
    # silently CORS-fail.
    admin_base_url: str = Field(default="http://localhost:53200", alias="ADMIN_BASE_URL")
    marketing_base_url: str = Field(default="http://localhost:53100", alias="MARKETING_BASE_URL")

    # Postgres (structured data). Port 55432, not 5432 — see docker-compose.yml.
    database_url: str = Field(
        default="postgresql+asyncpg://verisprint:verisprint@localhost:55432/verisprint",
        alias="DATABASE_URL",
    )

    # Vector DB (pgvector by default; can point at a managed vector DB instead)
    vector_db_url: str = Field(
        default="postgresql+asyncpg://verisprint:verisprint@localhost:55432/verisprint",
        alias="VECTOR_DB_URL",
    )

    # Queue (Redis-backed arq queue locally; swap for SQS in prod if preferred).
    # Port 56379, not 6379 — see docker-compose.yml.
    redis_url: str = Field(default="redis://localhost:56379/0", alias="REDIS_URL")

    # GitHub App
    github_app_id: str = Field(default="", alias="GITHUB_APP_ID")
    # The App's URL slug (e.g. "verisprint-app") — a different value from
    # GITHUB_APP_ID above (that's the numeric ID used to sign JWTs for the
    # GitHub API; the slug is what actually appears in the App's public
    # install URL, github.com/apps/<slug>/installations/new). GitHub shows
    # the slug on the App's settings page under "Public link".
    github_app_slug: str = Field(default="", alias="GITHUB_APP_SLUG")
    github_app_private_key: str = Field(default="", alias="GITHUB_APP_PRIVATE_KEY")
    github_webhook_secret: str = Field(default="", alias="GITHUB_WEBHOOK_SECRET")
    github_client_id: str = Field(default="", alias="GITHUB_CLIENT_ID")
    github_client_secret: str = Field(default="", alias="GITHUB_CLIENT_SECRET")

    # LLM — provider abstraction (Section 5.11: Private/On-Prem LLM Option).
    # "anthropic" (default) talks to the Claude API, optionally through a
    # private VPC endpoint / proxy via anthropic_base_url. "openai_compatible"
    # talks to a self-hosted server (vLLM, Ollama, LM Studio, text-generation-webui, ...)
    # that exposes an OpenAI-style /chat/completions endpoint, for customers who
    # can't send code to a third-party API. See app/integrations/llm_client.py.
    llm_provider: str = Field(default="anthropic", alias="LLM_PROVIDER")
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    anthropic_model: str = Field(default="claude-opus-5", alias="ANTHROPIC_MODEL")
    anthropic_base_url: str = Field(default="", alias="ANTHROPIC_BASE_URL")
    on_prem_llm_base_url: str = Field(default="", alias="ON_PREM_LLM_BASE_URL")
    on_prem_llm_model: str = Field(default="", alias="ON_PREM_LLM_MODEL")
    on_prem_llm_api_key: str = Field(default="", alias="ON_PREM_LLM_API_KEY")
    embedding_api_key: str = Field(default="", alias="EMBEDDING_API_KEY")
    embedding_base_url: str = Field(default="", alias="EMBEDDING_BASE_URL")
    embedding_model: str = Field(default="text-embedding-3-small", alias="EMBEDDING_MODEL")

    # Slack
    slack_bot_token: str = Field(default="", alias="SLACK_BOT_TOKEN")
    slack_signing_secret: str = Field(default="", alias="SLACK_SIGNING_SECRET")

    # Email digests
    resend_api_key: str = Field(default="", alias="RESEND_API_KEY")
    # From address for every outgoing email. Must be on a domain verified in
    # Resend; empty falls back to the built-in default (digests@verisprint.dev).
    email_from: str = Field(default="", alias="EMAIL_FROM")
    # Verification engine version: "v1" (default baseline), "v2" (hybrid engine, ADR-0007) or
    # "v3" (evidence-first engine, ADR-0008, experimental). Rollback is a flip of this value.
    verification_engine_version: str = Field(default="v1", alias="VERIFICATION_ENGINE_VERSION")
    verification_use_ai_judge: bool = Field(default=False, alias="VERIFICATION_USE_AI_JUDGE")
    # Pilot (ADR-0015): run engine v3 after the primary engine, in a background job, and record its result in
    # verification_shadow_results only (never shown, never affects coverage or checks, never calls an AI model).
    # Both settings are needed: the switch, and the ids of the workspaces that agreed to take part. Empty = nobody.
    verification_v3_shadow: bool = Field(default=False, alias="VERIFICATION_V3_SHADOW")
    verification_v3_pilot_workspaces: str = Field(default="", alias="VERIFICATION_V3_PILOT_WORKSPACES")
    # v3 AI entailment (can only withhold approval). Off by default; spend is capped per verification.
    verification_v3_use_ai: bool = Field(default=False, alias="VERIFICATION_V3_USE_AI")
    verification_v3_ai_budget_usd: float = Field(default=0.25, alias="VERIFICATION_V3_AI_BUDGET_USD")
    verification_ai_model: str = Field(default="claude-opus-5-5", alias="VERIFICATION_AI_MODEL")
    # Max repository files the v3 context loader fetches per verification (GitHub API calls).
    verification_v3_max_context_files: int = Field(default=150, alias="VERIFICATION_V3_MAX_CONTEXT_FILES")
    # Read the whole repository at the head commit from one GitHub tarball when it is at most this many MB and holds
    # at most this many source/test/config files (scripts/perf_v3.py); otherwise fall back to selected files.
    verification_v3_archive_max_mb: int = Field(default=50, alias="VERIFICATION_V3_ARCHIVE_MAX_MB")
    verification_v3_full_snapshot_max_files: int = Field(default=5000, alias="VERIFICATION_V3_FULL_SNAPSHOT_MAX_FILES")
    # Verification results are ADVISORY: no engine may block a merge or a milestone. The only
    # accepted value is "advisory" until the independent blind evaluation and the critical
    # false-approval gate pass (docs/transformation/adr/0008-evidence-first-verification-engine.md);
    # enabling enforcement is a reviewed code change, not a configuration flip.
    verification_enforcement: str = Field(default="advisory", alias="VERIFICATION_ENFORCEMENT")
    # HMAC key that seals every stored v3 verdict (app/verification/v3/integrity.py). Without it verdicts are
    # sealed with plain SHA-256, which detects edits but not a forger with database write access. Keep it outside
    # the database; rotating it makes older seals "unverifiable", never "valid".
    verification_seal_key: str = Field(default="", alias="VERIFICATION_SEAL_KEY")
    # Where the marketing site's Contact form notifies on a new submission —
    # the message itself is always saved regardless (see routers/contact.py),
    # this only controls the best-effort email on top of that.
    contact_notify_email: str = Field(default="hello@verisprint.dev", alias="CONTACT_NOTIFY_EMAIL")
    # Where a real production error (ErrorEvent severity error/critical)
    # emails the operator — see app/observability.py::record_error. Falls
    # back to contact_notify_email so this works out of the box without a
    # second address to configure, but can point somewhere different (e.g.
    # an on-call inbox) once one exists.
    operator_alert_email: str = Field(default="", alias="OPERATOR_ALERT_EMAIL")

    # How long a brand-new workspace can use core features before it needs a
    # paid plan — see app/billing_access.py. A config value rather than a
    # hardcoded constant so it can be tuned without a redeploy.
    trial_days: int = Field(default=30, alias="TRIAL_DAYS")
    # Days a workspace keeps paid access after a renewal payment fails, while
    # the provider retries the card. After that core features return 402.
    billing_grace_days: int = Field(default=7, alias="BILLING_GRACE_DAYS")
    # History imported when a repo is first connected, so a new workspace
    # isn't empty until the next push. Each commit costs one AI analysis,
    # so both are capped.
    backfill_days: int = Field(default=30, alias="BACKFILL_DAYS")
    backfill_max_commits: int = Field(default=100, alias="BACKFILL_MAX_COMMITS")
    # Repos analyzed during the free trial (the marketing site promises one).
    # Paid plans are unlimited. Caps AI cost when someone installs the app on
    # an org with hundreds of repos and never pays.
    trial_max_repos: int = Field(default=1, alias="TRIAL_MAX_REPOS")
    # Operator Console MFA (R07). Unset = required in every production-like
    # env (staging included), optional in dev/test.
    operator_mfa_required: bool | None = Field(default=None, alias="OPERATOR_MFA_REQUIRED")

    @property
    def operator_mfa_enforced(self) -> bool:
        if self.operator_mfa_required is not None:
            return self.operator_mfa_required
        return is_production_like(self.env)

    # Ticket sync (optional for MVP demo; manual entry works without it)
    jira_api_token: str = Field(default="", alias="JIRA_API_TOKEN")
    jira_base_url: str = Field(default="", alias="JIRA_BASE_URL")
    linear_api_key: str = Field(default="", alias="LINEAR_API_KEY")

    # Object storage (raw diffs)
    object_storage_bucket: str = Field(default="", alias="OBJECT_STORAGE_BUCKET")
    aws_region: str = Field(default="us-east-1", alias="AWS_REGION")
    aws_access_key_id: str = Field(default="", alias="AWS_ACCESS_KEY_ID")
    aws_secret_access_key: str = Field(default="", alias="AWS_SECRET_ACCESS_KEY")

    # Auth (spec Section 6: JWT access + refresh, workspace_id embedded, RBAC)
    session_secret: str = Field(default="dev-secret-change-me", alias="SESSION_SECRET")
    encryption_key: str = Field(default="", alias="ENCRYPTION_KEY")
    jwt_secret: str = Field(default="dev-jwt-secret-change-me", alias="JWT_SECRET")
    jwt_issuer: str = Field(default="verisprint", alias="JWT_ISSUER")
    jwt_access_ttl_minutes: int = Field(default=15, alias="JWT_ACCESS_TTL_MINUTES")
    jwt_refresh_ttl_days: int = Field(default=30, alias="JWT_REFRESH_TTL_DAYS")
    # Where OAuth/SSO callbacks hand tokens to the SPA (URL fragment, never a query
    # string — fragments aren't sent to the server or logged in access logs).
    frontend_auth_callback_path: str = Field(default="/auth/callback", alias="FRONTEND_AUTH_CALLBACK_PATH")

    # SSO (Enterprise tier) — generic OIDC. Unset by default; GitHub OAuth
    # remains the primary login path until a customer's IdP is configured.
    oidc_issuer: str = Field(default="", alias="OIDC_ISSUER")
    oidc_client_id: str = Field(default="", alias="OIDC_CLIENT_ID")
    oidc_client_secret: str = Field(default="", alias="OIDC_CLIENT_SECRET")
    oidc_redirect_url: str = Field(default="", alias="OIDC_REDIRECT_URL")

    # Observability (spec Section 7): Sentry is optional — unset SENTRY_DSN
    # disables it entirely, and app/observability.py's ErrorEvent/SystemMetric
    # pipeline (the Super-Admin Dashboard's actual data source) runs either way.
    sentry_dsn: str = Field(default="", alias="SENTRY_DSN")
    sentry_traces_sample_rate: float = Field(default=0.1, alias="SENTRY_TRACES_SAMPLE_RATE")

    # Billing (spec Section 7) — Stripe Checkout + Customer Portal + webhooks.
    # Self-serve tiers only (team/growth/agency); ENTERPRISE is sales-assisted,
    # provisioned manually via the Super-Admin Dashboard, never through checkout.
    stripe_secret_key: str = Field(default="", alias="STRIPE_SECRET_KEY")
    stripe_publishable_key: str = Field(default="", alias="STRIPE_PUBLISHABLE_KEY")
    stripe_webhook_secret: str = Field(default="", alias="STRIPE_WEBHOOK_SECRET")
    stripe_price_id_team: str = Field(default="", alias="STRIPE_PRICE_ID_TEAM")
    stripe_price_id_growth: str = Field(default="", alias="STRIPE_PRICE_ID_GROWTH")
    stripe_price_id_agency: str = Field(default="", alias="STRIPE_PRICE_ID_AGENCY")

    # Paystack — second billing processor (spec: multi-provider billing).
    # Stripe can't pay out to a business based in most African countries;
    # Paystack (itself a Stripe subsidiary) exists for exactly that gap.
    # Unlike the Stripe price IDs above, Paystack plan codes are never
    # hand-configured here — they live on PricingPlan.paystack_plan_code,
    # auto-created/rotated by app/routers/pricing.py.
    paystack_secret_key: str = Field(default="", alias="PAYSTACK_SECRET_KEY")
    paystack_public_key: str = Field(default="", alias="PAYSTACK_PUBLIC_KEY")

    # Isolated runtime runner (ADR-0009). Customer code runs only on the
    # separate runner fleet; with "disabled" (the default) runtime jobs are
    # refused. "fake" is for tests and is refused outside dev/test.
    runtime_runner_driver: str = Field(default="disabled", alias="RUNTIME_RUNNER_DRIVER")
    runtime_runner_url: str = Field(default="", alias="RUNTIME_RUNNER_URL")
    runtime_runner_hmac_key: str = Field(default="", alias="RUNTIME_RUNNER_HMAC_KEY")
    runtime_runner_client_cert: str = Field(default="", alias="RUNTIME_RUNNER_CLIENT_CERT")
    runtime_runner_client_key: str = Field(default="", alias="RUNTIME_RUNNER_CLIENT_KEY")
    runtime_runner_ca_bundle: str = Field(default="", alias="RUNTIME_RUNNER_CA_BUNDLE")

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        validate_production_settings(self)
        if self.verification_enforcement != "advisory":
            raise ValueError(
                "VERIFICATION_ENFORCEMENT must be 'advisory': no verification engine has passed the independent "
                "blind evaluation and critical false-approval release gates (ADR-0008)."
            )
        if self.verification_engine_version.lower() not in ("v1", "v2", "v3"):
            raise ValueError("VERIFICATION_ENGINE_VERSION must be one of v1, v2, v3")
        _ = self.pilot_workspace_ids     # a mistyped id stops startup instead of silently enrolling nobody
        return self

    @property
    def pilot_workspace_ids(self) -> frozenset[str]:
        """Enrolled workspace ids. There is no wildcard: each one has to be named."""
        ids = [x.strip() for x in self.verification_v3_pilot_workspaces.split(",") if x.strip()]
        try:
            return frozenset(str(UUID(x)) for x in ids)
        except ValueError as exc:
            raise ValueError("VERIFICATION_V3_PILOT_WORKSPACES must be a comma-separated list of workspace ids") from exc


@lru_cache
def get_settings() -> Settings:
    return Settings()
