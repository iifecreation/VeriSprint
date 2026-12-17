import { API_BASE_URL } from "./config";
import { clearTokens, getAccessToken, refreshAccessToken } from "./auth";

export type Repo = {
  id: string;
  full_name: string;
  default_branch: string;
  is_active: boolean;
  slack_channel_id: string | null;
  service_id: string | null;
};

export type Team = {
  id: string;
  workspace_id: string;
  name: string;
  member_github_logins: string[];
  created_at: string;
};

export type Service = {
  id: string;
  workspace_id: string;
  name: string;
  created_at: string;
  repo_ids: string[];
};

export type ConfidenceScore = {
  id: string;
  ticket_id: string;
  score: number;
  rationale: string;
  evidence_item_ids: string[];
  computed_at: string;
};

export type FlagType =
  | "claimed_not_shipped"
  | "shipped_not_claimed"
  | "low_confidence"
  | "ticket_drift"
  | "orphan_commit"
  | "anomaly_activity_drop"
  | "possible_blocker";

export type ReconciliationFlag = {
  id: string;
  ticket_id: string | null;
  repo_id: string | null;
  person_github_login: string | null;
  commit_id: string | null;
  flag_type: FlagType;
  question: string;
  detail_json: Record<string, unknown>;
  is_resolved: boolean;
  created_at: string;
};

export type Ticket = {
  id: string;
  key: string;
  title: string;
  status: string;
  assignee_github_login: string | null;
  acceptance_criteria: string | null;
  confidence: ConfidenceScore | null;
  flags: ReconciliationFlag[];
};

export type TicketSyncResult = {
  provider: "jira" | "linear";
  created: number;
  updated: number;
  total: number;
};

export type StandupUpdate = {
  id: string;
  repo_id: string;
  author_github_login: string;
  date: string;
  draft_text: string;
  posted_to_slack: boolean;
};

export type DailyActivityPoint = {
  date: string;
  commits: number;
  merged_prs: number;
};

export type DashboardSummary = {
  ticket_count: number;
  avg_confidence: number | null;
  open_flags: number;
  commits_30d: number;
  orphan_commits: number;
  open_prs: number;
  merged_prs_30d: number;
  active_contributors_30d: number;
  avg_cycle_time_hours: number | null;
  last_commit_at: string | null;
  daily_activity: DailyActivityPoint[];
};

export type OverviewRisk = {
  kind: "claim" | "flag" | "audit" | "requirement" | "orphan";
  severity: "critical" | "high" | "medium" | "low";
  title: string;
  detail: string;
  href: string;
};

export type OverviewProject = {
  id: string;
  name: string;
  readiness_status: "not_ready" | "needs_review" | "ready_static_only" | "ready_verified" | "not_audited";
  requirements: Record<"total" | "verified" | "partial" | "missing" | "unverifiable" | "pending", number> &
    Partial<Record<"contradicted" | "inconclusive", number>>;
  coverage_pct: number | null;
  critical_findings: number;
  high_findings: number;
  last_audited_at: string | null;
  approval_status: string;
};

export type DeliveryOverview = {
  generated_at: string;
  claims: Record<"claimed" | "supported" | "partial" | "not_supported" | "not_scored", number>;
  requirements: Record<"total" | "verified" | "partial" | "missing" | "unverifiable" | "pending", number> &
    Partial<Record<"contradicted" | "inconclusive", number>>;
  projects: OverviewProject[];
  risks: OverviewRisk[];
  risk_total: number;
  orphan_commits_30d: number;
  open_flags: number;
  freshness: Record<"last_commit_at" | "last_claim_check_at" | "last_requirement_check_at" | "last_audit_at", string | null>;
};

export type EvidenceItem = {
  id: string;
  commit_id: string;
  ticket_key: string | null;
  kind: string;
  description: string;
  file_path: string | null;
  line_range: string | null;
  created_at: string;
};

export type ChatCitation = {
  n: number;
  evidence_id: string;
  kind: string;
  description: string;
  ticket_key: string | null;
  file_path: string | null;
  line_range: string | null;
  ref: string | null;
  created_at: string;
};

export type RepoChatAnswer = {
  answer: string;
  abstained: boolean;
  abstain_reason: "no_relevant_evidence" | "not_supported" | null;
  citations: ChatCitation[];
};

export type ChatQueryRecord = {
  id: string;
  repo_id: string;
  asked_by: string | null;
  question: string;
  answer: string;
  cited_evidence_ids: string[];
  created_at: string;
};

export type Sprint = {
  id: string;
  repo_id: string;
  name: string;
  start_date: string;
  end_date: string;
  planned_ticket_keys: string[];
  created_at: string;
};

export type BurndownPoint = {
  day: string;
  planned_tickets: number;
  confidence_weighted_complete: number;
  fully_shipped: number;
};

export type Burndown = { sprint: Sprint; points: BurndownPoint[] };

export type ReportType = "client_portal" | "investor_update" | "sprint_rollup" | "onboarding_doc" | "custom" | "assurance";

export type ReportDocument = {
  id: string;
  repo_id: string;
  report_type: ReportType;
  period_start: string | null;
  period_end: string | null;
  title: string;
  summary_text: string;
  status: "generating" | "ready" | "failed";
  share_token: string | null;
  custom_sections: string[] | null;
  created_at: string;
  project_id?: string | null;
  version?: number | null;
  input_hash?: string | null;
  snapshot_json?: AssuranceReportSnapshot | null;
};

export type ReportSeverity = "critical" | "high" | "medium" | "low";
export type SnapshotRequirement = {
  key: string;
  title: string;
  priority: string;
  category: string;
  status: "verified" | "partial" | "contradicted" | "missing" | "inconclusive" | "unverifiable" | "not_checked";
  status_label: string;
  confidence: string | null;
  score: number | null;
  rationale: string;
  gaps: string[];
  matched_files: string[];
  checked_at: string | null;
};
export type SnapshotFinding = {
  title: string;
  category: string;
  description: string;
  file_path: string | null;
  evidence_ref: string | null;
  method: string;
  recommendation: string;
};
/** A frozen assurance report version (VS-08). The UI and every export render this. */
export type AssuranceReportSnapshot = {
  schema_version: number;
  executive_summary: {
    readiness_status: string;
    readiness_label: string;
    coverage_pct: number;
    requirements: {
      total: number; verified: number; partial: number; missing: number; unverifiable: number; not_checked: number;
      contradicted?: number; inconclusive?: number;
    };
    findings: Record<ReportSeverity, number>;
    text: string;
  };
  scope: {
    project: string;
    milestone: string | null;
    contractor: string | null;
    contract_value_usd: number | null;
    milestone_amount_usd: number | null;
    repository: string | null;
    staging_url: string | null;
    static_audit_at: string | null;
    runtime_audit_at: string | null;
  };
  requirements: SnapshotRequirement[];
  audit_dimensions: { label: string; status: string; findings: number; method: string; summary: string }[];
  findings: Record<ReportSeverity, SnapshotFinding[]>;
  unverified_areas: string[];
  remediation: { priority: string; item: string; action: string }[];
  sign_off: {
    status: string;
    notes: string | null;
    approved_by: string | null;
    approved_at: string | null;
    history: { decision: string; by: string; at: string; notes: string | null }[];
  };
};
export type ReportVersion = {
  id: string;
  project_id: string | null;
  version: number;
  title: string;
  input_hash: string;
  readiness_status: string;
  readiness_label: string;
  coverage_pct: number;
  findings: Record<string, number>;
  created_at: string;
};
export type ReportShare = {
  id: string;
  scope: "summary" | "full";
  portal_path: string;
  expires_at: string | null;
  revoked: boolean;
  revoked_at: string | null;
  created_at: string;
};
export type ReportExportFormat = "json" | "csv" | "md" | "pdf";

export type ReportSectionOption = {
  key: string;
  label: string;
  description: string;
};

export type ReportTemplateOption = {
  key: string;
  label: string;
  description: string;
  sections: string[];
};

export type PublicPortalReport = {
  title: string;
  status: string;
  summary_text: string | null;
  version?: number | null;
  input_hash?: string | null;
  pdf_available?: boolean;
  period_start: string | null;
  period_end: string | null;
  branding: { name: string; logo_url: string | null; primary_color_hex: string };
};

/** Pull the API's `detail` out of an apiFetch error message, if there is one. */
export function apiErrorDetail(e: unknown, fallback: string): string {
  const msg = e instanceof Error ? e.message : "";
  const start = msg.indexOf("{");
  if (start < 0) return fallback;
  try {
    const detail = (JSON.parse(msg.slice(start)) as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
  } catch {
    /* not JSON */
  }
  return fallback;
}

export type OnboardingStepStatus = "done" | "todo" | "in_progress" | "failed" | "blocked";
export type OnboardingStep = { key: string; label: string; status: OnboardingStepStatus; detail: string; href: string | null };
export type OnboardingRepo = {
  id: string;
  full_name: string;
  selected: boolean;
  in_plan: boolean;
  import_status: "not_started" | "queued" | "running" | "done" | "failed" | "not_in_plan";
  import_error: string | null;
  import_finished_at: string | null;
  commit_count: number;
  /** Commits stored so far in the current import, and how many it covers. */
  import_done: number;
  import_total: number | null;
};
/** Onboarding checklist (VS-01), computed on the server from stored state. */
export type Onboarding = {
  use_case: string | null;
  use_cases: Record<string, string>;
  steps: OnboardingStep[];
  repos: OnboardingRepo[];
  budget: {
    plan_tier: string;
    max_repos: number | null;
    selected_count: number;
    history_days: number;
    max_commits_per_repo: number;
    confirmed_at: string | null;
  };
  completed: number;
  total: number;
  complete: boolean;
};

/** One month of claim calibration for a whole repository; never per person. */
export type CalibrationMonth = {
  month: string;
  tickets_checked: number;
  tickets_supported: number;
  tickets_with_open_flags: number;
  avg_confidence_score: number;
  supported_pct: number;
};

export type ROISummary = {
  period_start: string;
  period_end: string;
  team_report_days: number;
  people_covered: number;
  avg_standup_minutes: number;
  hours_saved: number;
  hourly_rate_usd: number | null;
  dollars_saved: number | null;
};

export type OrphanCommit = {
  id: string;
  sha: string;
  author_github_login: string;
  message: string;
  committed_at: string;
  files_changed: number;
};

export type LogicalWorkUnit = {
  ticket_key: string;
  repo_full_names: string[];
  commit_count: number;
  commit_ids: string[];
  first_committed_at: string;
  last_committed_at: string;
};

export type ImpactMapEntry = { file_path: string; evidence_count: number; kinds: string[] };

export type AuditLogEntry = {
  id: string;
  repo_id: string | null;
  actor: string;
  action: string;
  entity_type: string;
  entity_id: string;
  before_json: Record<string, unknown> | null;
  after_json: Record<string, unknown> | null;
  created_at: string;
};

export type WorkspaceSettings = {
  id: string;
  name: string;
  logo_url: string | null;
  primary_color_hex: string;
  avg_standup_minutes: number;
  hourly_rate_usd: number | null;
  updated_at: string;
};

// --- Auth + Super-Admin Dashboard (spec Sections 6, 7) -----------------------

export type CurrentUser = {
  id: string;
  email: string | null;
  github_login: string | null;
  name: string | null;
  avatar_url: string | null;
  role: string;
  workspace_id: string | null;
  last_login_at: string | null;
};

export type TokenPair = {
  access_token: string;
  /** The API no longer returns the refresh token in the body (httpOnly
   * cookie only) — kept optional for older/impersonation responses. */
  refresh_token?: string;
  token_type: string;
  expires_in: number;
  user: CurrentUser;
};

export type Subscription = {
  id: string;
  workspace_id: string;
  plan_tier: string;
  status: string;
  mrr: number;
  payment_provider: "stripe" | "paystack";
  renewed_at: string | null;
  created_at: string;
  trial_ends_at: string | null;
  has_active_access: boolean;
  billing_grace_ends_at?: string | null;
};

export type PricingPlan = {
  id: string;
  tier: string;
  name: string;
  price_usd: number;
  billing_interval: "month" | "year";
  is_active: boolean;
  has_stripe_price: boolean;
  has_paystack_plan: boolean;
  updated_at: string;
};

// --- Phase 2/3 competitor-parity features -------------------------------------

export type DORAMetrics = {
  period_start: string;
  period_end: string;
  deployed_pr_count: number;
  deployment_frequency_per_day: number;
  lead_time_for_changes_hours: number | null;
  change_failure_rate: number | null;
  mean_time_to_restore_hours: number | null;
  unavailable_metrics_note: string | null;
};

export type BenchmarkBand = "elite" | "good" | "fair" | "needs_focus";

export type BenchmarkedValue = {
  value: number | null;
  band: BenchmarkBand | null;
  unit: string;
};

/** Git Efficiency Metrics and Investment Profile (only — not DORA/Code
 * Health/Risk, which the API only ever scopes by a single repo) can be
 * scoped by a single Repo or by a whole Service's member repos — mirrors
 * app/auth/dependencies.py's get_repo_ids_for_scope on the backend. */
export type MetricsScope = { repoId: string } | { serviceId: string };

function metricsScopeQuery(scope: MetricsScope): string {
  return "repoId" in scope ? `repo_id=${scope.repoId}` : `service_id=${scope.serviceId}`;
}

export type EfficiencyTrendPoint = {
  week_start: string;
  merged_pr_count: number;
  avg_cycle_time_hours: number | null;
  avg_pr_size_lines: number | null;
};

export type EfficiencyReport = {
  period_start: string;
  period_end: string;
  merged_pr_count: number;
  coding_time_hours: BenchmarkedValue;
  pr_pickup_time_hours: BenchmarkedValue;
  pr_review_time_hours: BenchmarkedValue;
  deploy_time_hours: BenchmarkedValue;
  cycle_time_hours: BenchmarkedValue;
  merge_frequency_per_dev_per_week: BenchmarkedValue;
  pr_size_lines: BenchmarkedValue;
  review_depth_per_pr: number | null;
  prs_merged_without_review_pct: number | null;
  rework_rate_pct: BenchmarkedValue;
  refactor_rate_pct: BenchmarkedValue;
  change_failure_rate_pct: BenchmarkedValue;
  mttr_hours: BenchmarkedValue;
  weekly_trend?: EfficiencyTrendPoint[];
  method_note: string;
};

export type InvestmentCategory = "new_value" | "feature_enhancements" | "developer_experience" | "keeping_the_lights_on";

export type InvestmentCategoryEntry = {
  category: InvestmentCategory;
  ticket_count: number;
  code_change_lines: number;
  pct_of_categorized_lines: number;
  target_pct: number;
};

export type InvestmentProfileReport = {
  period_start: string;
  period_end: string;
  categories: InvestmentCategoryEntry[];
  uncategorized_code_change_lines: number;
  uncategorized_pct_of_total: number;
  inefficiency_pool_pct: number | null;
  method_note: string;
};

export type CodeHealthSignals = {
  period_start: string;
  period_end: string;
  total_evidence_items: number;
  test_added_count: number;
  test_missing_count: number;
  dead_code_count: number;
  todo_count: number;
  risk_count: number;
  health_score: number | null;
};

export type RiskRadar = {
  repo_id: string;
  open_flags_by_type: Record<string, number>;
  low_confidence_ticket_count: number;
  stale_in_progress_ticket_count: number;
  risk_score: number;
};

export type GoalDirection = "higher_is_better" | "lower_is_better" | "target_seeking";

export type TeamGoal = {
  id: string;
  workspace_id: string;
  repo_id: string | null;
  parent_goal_id: string | null;
  name: string;
  metric_key: string;
  direction: GoalDirection;
  target_value: number;
  period_start: string;
  period_end: string;
  current_value: number | null;
  progress_pct: number | null;
  is_breaching: boolean;
  last_alert_sent_at: string | null;
  created_at: string;
};

// --- Phase 3 competitor-parity features (part 2) ------------------------------

export type PullRequest = {
  id: string;
  repo_id: string;
  number: number;
  title: string;
  author_github_login: string;
  state: string;
  opened_at: string;
  merged_at: string | null;
  linked_ticket_key: string | null;
  policy_labels_applied: string[];
  policy_reviewers_requested: string[];
  policy_auto_approved_sha: string | null;
};

export type ReviewerSuggestion = { file_path: string; suggested_reviewers: string[]; basis: string };

export type PRAutoRouteResult = {
  pr_number: number;
  suggestions: ReviewerSuggestion[];
  top_suggested_reviewers: string[];
};

export type ValueStreamStage = { status: string; avg_hours: number; sample_count: number };

export type ValueStreamReport = {
  period_start: string;
  period_end: string;
  stages: ValueStreamStage[];
  tracked_ticket_count: number;
};

export type CapitalizationEntry = {
  category: "capitalizable_new_development" | "non_capitalizable_maintenance";
  ticket_count: number;
  commit_count: number;
  estimated_hours: number;
  estimated_cost_usd: number | null;
};

export type CapitalizationReport = {
  period_start: string;
  period_end: string;
  hourly_rate_usd: number | null;
  entries: CapitalizationEntry[];
  method_note: string;
};

export type DeliveryForecast = {
  sprint_id: string;
  method: string;
  current_confidence_weighted_complete: number;
  planned_tickets: number;
  velocity_per_day: number | null;
  projected_completion_date: string | null;
  projection_note: string | null;
};

export type DeliveryRiskQuadrant = "on_track" | "capacity_mismatch" | "scope_creep" | "overcommitted";

export type DeliveryAccuracyReport = {
  sprint_id: string;
  planned_ticket_count: number;
  planned_completed_count: number;
  added_completed_count: number;
  total_completed_count: number;
  planning_accuracy: BenchmarkedValue;
  capacity_accuracy: BenchmarkedValue;
  risk_quadrant: DeliveryRiskQuadrant | null;
  method_note: string;
};

export type ContributorStat = {
  author_github_login: string;
  commit_count: number;
  ai_assisted_commit_count: number;
  ai_assisted_pct: number;
};

export type ContributionReport = {
  period_start: string;
  period_end: string;
  contributors: ContributorStat[];
  method_note: string;
};

export type CommitProvenance = {
  commit_id: string;
  sha: string;
  author_github_login: string;
  message_summary: string;
  committed_at: string;
  original_engineering_lines: number | null;
  ai_disclosed_lines: number | null;
  duplicate_or_boilerplate_lines: number | null;
  total_lines: number | null;
};

export type CodeProvenanceReport = {
  period_start: string;
  period_end: string;
  total_original_engineering_lines: number;
  total_ai_disclosed_lines: number;
  total_duplicate_or_boilerplate_lines: number;
  original_engineering_pct: number | null;
  ai_disclosed_pct: number | null;
  duplicate_or_boilerplate_pct: number | null;
  analyzed_commit_count: number;
  pending_commit_count: number;
  commits: CommitProvenance[];
  method_note: string;
};

export type AllocationEntry = { label: string; commit_count: number; additions: number; deletions: number; pct_of_commits: number };

export type AllocationReport = {
  period_start: string;
  period_end: string;
  by_repo: AllocationEntry[];
  by_person: AllocationEntry[];
};

export type ChangelogDay = { day: string; merged_pr_count: number; commit_count: number; entries: string[] };

export type PulseSurvey = {
  id: string;
  workspace_id: string;
  question: string;
  closes_at: string | null;
  response_count: number;
  average_score: number | null;
  created_at: string;
};

export type WorkingAgreement = {
  id: string;
  workspace_id: string;
  repo_id: string | null;
  title: string;
  body_markdown: string;
  created_at: string;
  updated_at: string;
};

export type IntegrationStatusValue = "connected" | "disconnected" | "error";

export type Integration = {
  id: string;
  workspace_id: string;
  provider: string;
  status: string;
  connected_at: string | null;
  created_at: string;
};

export type WorkspaceSSOConfig = {
  id: string;
  workspace_id: string;
  issuer: string;
  client_id: string;
  enabled: boolean;
  has_scim_token: boolean;
  created_at: string;
};

export type MCPConfig = {
  has_token: boolean;
};

export type AIToolSubscription = {
  id: string;
  workspace_id: string;
  tool_name: string;
  seat_count: number;
  cost_per_seat_usd: number;
  billing_period: "monthly" | "annual";
  started_on: string;
  ended_on: string | null;
  notes: string | null;
  created_at: string;
  monthly_cost_usd: number;
  is_active: boolean;
};

export type AIToolSubscriptionInput = {
  tool_name: string;
  seat_count: number;
  cost_per_seat_usd: number;
  billing_period: "monthly" | "annual";
  started_on: string;
  ended_on?: string | null;
  notes?: string | null;
};

export type AIToolCostReportEntry = {
  tool_name: string;
  seat_count: number;
  monthly_cost_usd: number;
};

export type AIToolCostReport = {
  total_monthly_cost_usd: number;
  active_subscription_count: number;
  entries: AIToolCostReportEntry[];
  subscriptions: AIToolSubscription[];
  repo_ai_assisted_pct: number | null;
  cost_per_adoption_point_usd: number | null;
  method_note: string;
};

async function doFetch(path: string, init: RequestInit | undefined, accessToken: string | null): Promise<Response> {
  return fetch(`${API_BASE_URL}${path}`, {
    ...init,
    // The httpOnly `verisprint_refresh` cookie is the session now — every
    // request (login, refresh, data) must be allowed to send/receive it.
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...init?.headers,
    },
    cache: "no-store",
  });
}

/** For endpoints reachable without a session (login, password reset) — never
 * attaches a stale token or tries to refresh on 401 (a wrong password is not
 * "your session expired"). */
async function apiFetchNoAuth<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await doFetch(path, init, null);
  if (!res.ok) {
    throw new Error(`API ${path} failed: ${res.status} ${await res.text()}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

/** An authenticated file download (same refresh-on-401 as apiFetch). */
async function apiDownload(path: string): Promise<{ blob: Blob; filename: string }> {
  let res = await doFetch(path, undefined, getAccessToken());
  if (res.status === 401) {
    const newToken = await refreshAccessToken();
    if (newToken) res = await doFetch(path, undefined, newToken);
  }
  if (!res.ok) throw new Error(`API ${path} failed: ${res.status} ${await res.text()}`);
  const match = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "");
  return { blob: await res.blob(), filename: match?.[1] ?? "report" };
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  let res = await doFetch(path, init, getAccessToken());
  if (res.status === 401) {
    // Impersonation sessions (admin "view as workspace") get an access
    // token only, never a refresh cookie — for those this refresh 401s
    // too and the session simply ends at token expiry. A normal session
    // rotates the cookie and gets a fresh token to retry with.
    const newToken = await refreshAccessToken();
    if (newToken) {
      res = await doFetch(path, init, newToken);
    } else if (typeof window !== "undefined") {
      clearTokens();
      window.location.replace("/login");
    }
  }
  // 402 = the workspace's trial ended and it isn't on a paid plan (see
  // app/billing_access.py) — handled globally here, not per-page, so no
  // individual page needs its own special-case for it. /subscribe itself
  // calls billing/pricing endpoints, which are never gated, so this never
  // becomes a redirect loop.
  if (res.status === 402 && typeof window !== "undefined" && window.location.pathname !== "/subscribe") {
    window.location.replace("/subscribe");
  }
  if (!res.ok) {
    throw new Error(`API ${path} failed: ${res.status} ${await res.text()}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  listRepos: () => apiFetch<Repo[]>("/repos"),
  updateRepo: (repoId: string, payload: { slack_channel_id?: string | null; service_id?: string | null }) =>
    apiFetch<Repo>(`/repos/${repoId}`, { method: "PATCH", body: JSON.stringify(payload) }),

  // --- Team & Service segmentation (Phase 7) ---
  listTeams: () => apiFetch<Team[]>("/teams"),
  createTeam: (name: string, memberGithubLogins: string[]) =>
    apiFetch<Team>("/teams", { method: "POST", body: JSON.stringify({ name, member_github_logins: memberGithubLogins }) }),
  updateTeam: (teamId: string, payload: { name?: string; member_github_logins?: string[] }) =>
    apiFetch<Team>(`/teams/${teamId}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteTeam: (teamId: string) => apiFetch<{ ok: boolean }>(`/teams/${teamId}`, { method: "DELETE" }),
  listServices: () => apiFetch<Service[]>("/services"),
  createService: (name: string) => apiFetch<Service>("/services", { method: "POST", body: JSON.stringify({ name }) }),
  deleteService: (serviceId: string) => apiFetch<{ ok: boolean }>(`/services/${serviceId}`, { method: "DELETE" }),

  listTickets: (repoId: string) => apiFetch<Ticket[]>(`/tickets?repo_id=${repoId}`),
  getTicket: (ticketId: string) => apiFetch<Ticket>(`/tickets/${ticketId}`),
  createTicket: (payload: { repo_id: string; key: string; title: string; status: string; description?: string; assignee_github_login?: string }) =>
    apiFetch<Ticket>("/tickets", { method: "POST", body: JSON.stringify(payload) }),
  updateTicket: (ticketId: string, payload: Record<string, unknown>) =>
    apiFetch<Ticket>(`/tickets/${ticketId}`, { method: "PATCH", body: JSON.stringify(payload) }),
  getImpactMap: (ticketId: string) => apiFetch<ImpactMapEntry[]>(`/tickets/${ticketId}/impact-map`),
  detectDrift: (ticketId: string) => apiFetch<{ queued: boolean }>(`/tickets/${ticketId}/detect-drift`, { method: "POST" }),

  dashboardSummary: (repoId: string) => apiFetch<DashboardSummary>(`/dashboard/summary?repo_id=${repoId}`),
  deliveryOverview: (repoId: string) => apiFetch<DeliveryOverview>(`/dashboard/overview?repo_id=${repoId}`),
  getOnboarding: () => apiFetch<Onboarding>("/onboarding"),
  setOnboardingUseCase: (useCase: string) =>
    apiFetch<Onboarding>("/onboarding/use-case", { method: "PUT", body: JSON.stringify({ use_case: useCase }) }),
  selectOnboardingRepos: (repoIds: string[]) =>
    apiFetch<Onboarding>("/onboarding/repos", { method: "PUT", body: JSON.stringify({ repo_ids: repoIds }) }),
  confirmOnboardingImport: () => apiFetch<Onboarding>("/onboarding/import", { method: "POST" }),
  retryOnboardingImport: (repoId: string) => apiFetch<Onboarding>(`/onboarding/repos/${repoId}/import`, { method: "POST" }),

  listStandups: (repoId: string, day: string) =>
    apiFetch<StandupUpdate[]>(`/standup?repo_id=${repoId}&day=${day}`),
  generateStandup: (repoId: string, authorGithubLogin: string, day: string) =>
    apiFetch<{ queued: boolean }>(
      `/standup/generate?repo_id=${repoId}&author_github_login=${encodeURIComponent(authorGithubLogin)}&day=${day}`,
      { method: "POST" },
    ),

  repoChat: (repoId: string, question: string) =>
    apiFetch<RepoChatAnswer>("/chat", { method: "POST", body: JSON.stringify({ repo_id: repoId, question }) }),
  chatHistory: (repoId: string) => apiFetch<ChatQueryRecord[]>(`/chat/history?repo_id=${repoId}`),

  listFlags: (repoId: string) => apiFetch<ReconciliationFlag[]>(`/flags?repo_id=${repoId}`),
  resolveFlag: (flagId: string) => apiFetch<ReconciliationFlag>(`/flags/${flagId}/resolve`, { method: "POST" }),

  listOrphanCommits: (repoId: string) => apiFetch<OrphanCommit[]>(`/repos/${repoId}/orphan-commits`),
  detectOrphans: (repoId: string) => apiFetch<{ queued: boolean }>(`/repos/${repoId}/detect-orphans`, { method: "POST" }),
  linkOrphanCommit: (commitId: string, ticketKey: string) =>
    apiFetch<{ linked: boolean }>(`/orphan-commits/${commitId}/link`, {
      method: "POST",
      body: JSON.stringify({ ticket_key: ticketKey }),
    }),

  listSprints: (repoId: string) => apiFetch<Sprint[]>(`/sprints?repo_id=${repoId}`),
  createSprint: (payload: { repo_id: string; name: string; start_date: string; end_date: string; planned_ticket_keys: string[] }) =>
    apiFetch<Sprint>("/sprints", { method: "POST", body: JSON.stringify(payload) }),
  getBurndown: (sprintId: string) => apiFetch<Burndown>(`/sprints/${sprintId}/burndown`),

  listReports: (repoId: string, reportType?: ReportType) =>
    apiFetch<ReportDocument[]>(`/reports?repo_id=${repoId}${reportType ? `&report_type=${reportType}` : ""}`),
  getReport: (reportId: string) => apiFetch<ReportDocument>(`/reports/${reportId}`),
  listReportVersions: (projectId: string) => apiFetch<ReportVersion[]>(`/assurance/projects/${projectId}/reports`),
  createReportVersion: (projectId: string) =>
    apiFetch<ReportVersion>(`/assurance/projects/${projectId}/reports`, { method: "POST" }),
  exportReport: (reportId: string, format: ReportExportFormat) => apiDownload(`/reports/${reportId}/export?format=${format}`),
  listReportShares: (reportId: string) => apiFetch<ReportShare[]>(`/reports/${reportId}/shares`),
  createReportShare: (reportId: string, scope: ReportShare["scope"], expiresInDays: number) =>
    apiFetch<ReportShare>(`/reports/${reportId}/shares`, {
      method: "POST",
      body: JSON.stringify({ scope, expires_in_days: expiresInDays }),
    }),
  revokeReportShare: (reportId: string, shareId: string) =>
    apiFetch<ReportShare>(`/reports/${reportId}/shares/${shareId}`, { method: "DELETE" }),
  generateSprintRollup: (repoId: string, sprintId: string) =>
    apiFetch<ReportDocument>("/reports/sprint-rollup", { method: "POST", body: JSON.stringify({ repo_id: repoId, sprint_id: sprintId }) }),
  generateInvestorUpdate: (repoId: string, periodStart: string, periodEnd: string) =>
    apiFetch<ReportDocument>("/reports/investor-update", {
      method: "POST",
      body: JSON.stringify({ repo_id: repoId, period_start: periodStart, period_end: periodEnd }),
    }),
  generateClientPortalReport: (repoId: string, periodStart: string, periodEnd: string) =>
    apiFetch<ReportDocument>("/reports/client-portal", {
      method: "POST",
      body: JSON.stringify({ repo_id: repoId, period_start: periodStart, period_end: periodEnd }),
    }),
  generateOnboardingDoc: (repoId: string) =>
    apiFetch<ReportDocument>("/reports/onboarding-doc", { method: "POST", body: JSON.stringify({ repo_id: repoId }) }),
  listCustomReportSections: () => apiFetch<ReportSectionOption[]>("/reports/custom/sections"),
  listReportTemplates: () => apiFetch<ReportTemplateOption[]>("/reports/custom/templates"),
  generateCustomReport: (repoId: string, periodStart: string, periodEnd: string, sections: string[]) =>
    apiFetch<ReportDocument>("/reports/custom", {
      method: "POST",
      body: JSON.stringify({ repo_id: repoId, period_start: periodStart, period_end: periodEnd, sections }),
    }),
  getPublicPortalReport: (shareToken: string) => apiFetch<PublicPortalReport>(`/portal/${shareToken}`),
  publicPortalPdfUrl: (shareToken: string) => `${API_BASE_URL}/portal/${encodeURIComponent(shareToken)}/pdf`,

  getCalibration: (repoId: string) => apiFetch<CalibrationMonth[]>(`/accuracy?repo_id=${repoId}`),
  getRoi: (repoId: string, periodStart: string, periodEnd: string) =>
    apiFetch<ROISummary>(`/roi?repo_id=${repoId}&period_start=${periodStart}&period_end=${periodEnd}`),

  listWorkUnits: (workspaceId: string) => apiFetch<LogicalWorkUnit[]>(`/work-units?workspace_id=${workspaceId}`),

  listAuditLog: (repoId: string) => apiFetch<AuditLogEntry[]>(`/audit?repo_id=${repoId}`),
  auditExportUrl: (repoId: string) => `${API_BASE_URL}/audit/export?repo_id=${repoId}`,

  getSettings: (workspaceId: string) => apiFetch<WorkspaceSettings>(`/settings?workspace_id=${workspaceId}`),
  updateSettings: (
    workspaceId: string,
    payload: Partial<Pick<WorkspaceSettings, "name" | "logo_url" | "primary_color_hex" | "avg_standup_minutes" | "hourly_rate_usd">>,
  ) => apiFetch<WorkspaceSettings>(`/settings?workspace_id=${workspaceId}`, { method: "PUT", body: JSON.stringify(payload) }),

  // --- Auth (spec Section 6) ---
  login: (email: string, password: string) =>
    apiFetchNoAuth<TokenPair>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  me: () => apiFetch<CurrentUser>("/auth/me"),
  requestPasswordReset: (email: string) =>
    apiFetchNoAuth<{ ok: boolean; message: string }>("/auth/request-password-reset", { method: "POST", body: JSON.stringify({ email }) }),
  resetPassword: (token: string, password: string) =>
    apiFetchNoAuth<TokenPair>("/auth/reset-password", { method: "POST", body: JSON.stringify({ token, password }) }),
  acceptInvite: (token: string, password: string) =>
    apiFetchNoAuth<TokenPair>("/auth/accept-invite", { method: "POST", body: JSON.stringify({ token, password }) }),

  // --- Team management (Settings → Team) ---
  listWorkspaceUsers: () => apiFetch<CurrentUser[]>("/auth/users"),
  inviteUser: (email: string, role: string, name?: string) =>
    apiFetch<{ ok: boolean; email: string }>("/auth/invite", { method: "POST", body: JSON.stringify({ email, role, name }) }),
  changeUserRole: (userId: string, role: string) =>
    apiFetch<CurrentUser>(`/auth/users/${userId}/role`, { method: "PATCH", body: JSON.stringify({ role }) }),
  removeUser: (userId: string) => apiFetch<{ ok: boolean }>(`/auth/users/${userId}`, { method: "DELETE" }),

  // --- Phase 2/3 competitor-parity features ---
  resolvedFeatureFlags: (keys: string[]) => apiFetch<{ flags: Record<string, boolean> }>(`/billing/feature-flags?keys=${keys.join(",")}`),
  getSubscription: () => apiFetch<Subscription>("/billing/subscription"),
  listPricingPlans: () => apiFetchNoAuth<PricingPlan[]>("/pricing-plans"),
  createCheckout: (payload: { plan_tier: string; success_url: string; cancel_url: string; provider: "stripe" | "paystack" }) =>
    apiFetch<{ checkout_url: string }>("/billing/checkout", { method: "POST", body: JSON.stringify(payload) }),
  createBillingPortal: (return_url: string) =>
    apiFetch<{ portal_url: string }>("/billing/portal", { method: "POST", body: JSON.stringify({ return_url }) }),
  getDora: (repoId: string, periodStart: string, periodEnd: string) =>
    apiFetch<DORAMetrics>(`/dora?repo_id=${repoId}&period_start=${periodStart}&period_end=${periodEnd}`),
  getEfficiency: (scope: MetricsScope, periodStart: string, periodEnd: string, person?: string | null, teamId?: string | null) =>
    apiFetch<EfficiencyReport>(
      `/efficiency?${metricsScopeQuery(scope)}&period_start=${periodStart}&period_end=${periodEnd}` +
        (person ? `&person=${encodeURIComponent(person)}` : "") +
        (teamId ? `&team_id=${encodeURIComponent(teamId)}` : "")
    ),
  getInvestmentProfile: (scope: MetricsScope, periodStart: string, periodEnd: string) =>
    apiFetch<InvestmentProfileReport>(`/allocation/profile?${metricsScopeQuery(scope)}&period_start=${periodStart}&period_end=${periodEnd}`),
  getCodeHealth: (repoId: string, periodStart: string, periodEnd: string) =>
    apiFetch<CodeHealthSignals>(`/code-health?repo_id=${repoId}&period_start=${periodStart}&period_end=${periodEnd}`),
  getRiskRadar: (repoId: string) => apiFetch<RiskRadar>(`/risk?repo_id=${repoId}`),
  listTeamGoals: (workspaceId: string) => apiFetch<TeamGoal[]>(`/goals?workspace_id=${workspaceId}`),
  createTeamGoal: (payload: {
    name: string;
    metric_key: string;
    target_value: number;
    period_start: string;
    period_end: string;
    repo_id?: string | null;
    parent_goal_id?: string | null;
  }) => apiFetch<TeamGoal>("/goals", { method: "POST", body: JSON.stringify(payload) }),
  deleteTeamGoal: (goalId: string) => apiFetch<{ ok: boolean }>(`/goals/${goalId}`, { method: "DELETE" }),

  // --- PR AutoRoute ---
  listPullRequests: (repoId: string) => apiFetch<PullRequest[]>(`/pr-autoroute/pull-requests?repo_id=${repoId}`),
  suggestReviewers: (pullRequestId: string) => apiFetch<PRAutoRouteResult>(`/pr-autoroute/${pullRequestId}/suggest`),

  // --- Value Stream View ---
  getValueStream: (repoId: string, periodStart: string, periodEnd: string) =>
    apiFetch<ValueStreamReport>(`/value-stream?repo_id=${repoId}&period_start=${periodStart}&period_end=${periodEnd}`),

  // --- Cost Capitalization ---
  getCapitalization: (repoId: string, periodStart: string, periodEnd: string) =>
    apiFetch<CapitalizationReport>(`/capitalization?repo_id=${repoId}&period_start=${periodStart}&period_end=${periodEnd}`),

  // --- Delivery Forecast ---
  getDeliveryForecast: (sprintId: string) => apiFetch<DeliveryForecast>(`/forecast/${sprintId}`),
  getDeliveryAccuracy: (sprintId: string) => apiFetch<DeliveryAccuracyReport>(`/sprints/${sprintId}/accuracy`),

  // --- AI Contribution Tracker ---
  getContributions: (repoId: string, periodStart: string, periodEnd: string) =>
    apiFetch<ContributionReport>(`/contributions?repo_id=${repoId}&period_start=${periodStart}&period_end=${periodEnd}`),

  // --- Code Provenance ---
  getCodeProvenance: (repoId: string, periodStart: string, periodEnd: string) =>
    apiFetch<CodeProvenanceReport>(`/code-provenance?repo_id=${repoId}&period_start=${periodStart}&period_end=${periodEnd}`),

  // --- Investment Allocation Dashboard ---
  getAllocation: (workspaceId: string, periodStart: string, periodEnd: string) =>
    apiFetch<AllocationReport>(`/allocation?workspace_id=${workspaceId}&period_start=${periodStart}&period_end=${periodEnd}`),

  // --- Visual Changelog ---
  getChangelog: (repoId: string, periodStart: string, periodEnd: string) =>
    apiFetch<ChangelogDay[]>(`/changelog?repo_id=${repoId}&period_start=${periodStart}&period_end=${periodEnd}`),

  // --- Pulse Surveys ---
  listPulseSurveys: (workspaceId: string) => apiFetch<PulseSurvey[]>(`/pulse-surveys?workspace_id=${workspaceId}`),
  createPulseSurvey: (payload: { question: string; closes_at?: string | null }) =>
    apiFetch<PulseSurvey>("/pulse-surveys", { method: "POST", body: JSON.stringify(payload) }),
  respondToPulseSurvey: (surveyId: string, score: number, comment?: string) =>
    apiFetch<{ ok: boolean }>(`/pulse-surveys/${surveyId}/respond`, { method: "POST", body: JSON.stringify({ score, comment }) }),

  // --- Working Agreements ---
  listWorkingAgreements: (workspaceId: string) => apiFetch<WorkingAgreement[]>(`/working-agreements?workspace_id=${workspaceId}`),
  upsertWorkingAgreement: (title: string, payload: { body_markdown: string; repo_id?: string | null }) =>
    apiFetch<WorkingAgreement>(`/working-agreements/${encodeURIComponent(title)}`, { method: "PUT", body: JSON.stringify(payload) }),

  // --- Open Integration Framework ---
  listIntegrations: (workspaceId: string) => apiFetch<Integration[]>(`/integrations?workspace_id=${workspaceId}`),
  connectIntegration: (provider: string, config: Record<string, string>) =>
    apiFetch<Integration>("/integrations/connect", { method: "POST", body: JSON.stringify({ provider, config }) }),
  disconnectIntegration: (integrationId: string) =>
    apiFetch<Integration>(`/integrations/${integrationId}/disconnect`, { method: "POST" }),
  syncTickets: (payload: { repo_id: string; provider: "jira" | "linear"; project_key?: string | null }) =>
    apiFetch<TicketSyncResult>("/tickets/sync", { method: "POST", body: JSON.stringify(payload) }),
  /** Owner only. The server checks the typed name and re-authenticates:
   * the password, or for GitHub/SSO accounts a sign-in within 10 minutes. */
  eraseWorkspace: (confirmWorkspaceName: string, password: string | null) =>
    apiFetch<{ erased: boolean; workspace_id: string }>("/settings/workspace/erase", {
      method: "POST",
      body: JSON.stringify({ confirm_workspace_name: confirmWorkspaceName, password: password || null }),
    }),

  // --- Workspace SSO / SCIM config ---
  getSSOConfig: () => apiFetch<WorkspaceSSOConfig | null>("/sso-config"),
  upsertSSOConfig: (payload: { issuer: string; client_id: string; client_secret: string; enabled: boolean }) =>
    apiFetch<WorkspaceSSOConfig>("/sso-config", { method: "PUT", body: JSON.stringify(payload) }),
  rotateSCIMToken: () => apiFetch<{ scim_token: string }>("/sso-config/rotate-scim-token", { method: "POST" }),
  getMCPConfig: () => apiFetch<MCPConfig>("/mcp-config"),
  rotateMCPToken: () => apiFetch<{ mcp_token: string }>("/mcp-config/rotate-token", { method: "POST" }),
  listAIToolSubscriptions: () => apiFetch<AIToolSubscription[]>("/ai-tool-costs"),
  createAIToolSubscription: (payload: AIToolSubscriptionInput) =>
    apiFetch<AIToolSubscription>("/ai-tool-costs", { method: "POST", body: JSON.stringify(payload) }),
  updateAIToolSubscription: (id: string, payload: Partial<AIToolSubscriptionInput>) =>
    apiFetch<AIToolSubscription>(`/ai-tool-costs/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteAIToolSubscription: (id: string) => apiFetch<{ deleted: boolean }>(`/ai-tool-costs/${id}`, { method: "DELETE" }),
  getAIToolCostReport: (repoId?: string | null) =>
    apiFetch<AIToolCostReport>(`/ai-tool-costs/report${repoId ? `?repo_id=${repoId}` : ""}`),

  // --- Phase 2 Software Delivery Assurance (Requirement-to-Implementation) ---
  listAssuranceProjects: (repoId: string) =>
    apiFetch<AssuranceProject[]>(`/assurance/projects?repo_id=${repoId}`),
  createAssuranceProject: (payload: {
    repo_id: string;
    name: string;
    description?: string | null;
    spec_markdown?: string | null;
    staging_url?: string | null;
    contractor_name?: string | null;
    milestone_name?: string | null;
    contract_value_usd?: number | null;
    milestone_amount_usd?: number | null;
    auto_extract?: boolean;
  }) => apiFetch<AssuranceProjectDetail>("/assurance/projects", { method: "POST", body: JSON.stringify(payload) }),
  getAssuranceProject: (projectId: string) =>
    apiFetch<AssuranceProjectDetail>(`/assurance/projects/${projectId}`),
  createBaseline: (projectId: string, sourceText: string, sourceName?: string | null) =>
    apiFetch<RequirementBaseline>(`/assurance/projects/${projectId}/baselines`, {
      method: "POST",
      body: JSON.stringify({ source_text: sourceText, source_name: sourceName ?? null }),
    }),
  getBaseline: (baselineId: string) => apiFetch<RequirementBaseline>(`/assurance/baselines/${baselineId}`),
  updateBaselineRequirement: (baselineId: string, key: string, lockVersion: number, patch: BaselineCandidatePatch) =>
    apiFetch<RequirementBaseline>(`/assurance/baselines/${baselineId}/requirements/${encodeURIComponent(key)}`, {
      method: "PATCH",
      body: JSON.stringify({ lock_version: lockVersion, ...patch }),
    }),
  removeBaselineRequirement: (baselineId: string, key: string, lockVersion: number) =>
    apiFetch<RequirementBaseline>(
      `/assurance/baselines/${baselineId}/requirements/${encodeURIComponent(key)}?lock_version=${lockVersion}`,
      { method: "DELETE" },
    ),
  confirmBaseline: (baselineId: string, lockVersion: number, acceptAsWritten: string[]) =>
    apiFetch<BaselineConfirmResult>(`/assurance/baselines/${baselineId}/confirm`, {
      method: "POST",
      body: JSON.stringify({ lock_version: lockVersion, accept_as_written: acceptAsWritten }),
    }),
  extractProjectRequirements: (projectId: string, specMarkdown: string, replaceExisting = false) =>
    apiFetch<AssuranceProjectDetail>(`/assurance/projects/${projectId}/extract`, {
      method: "POST",
      body: JSON.stringify({ spec_markdown: specMarkdown, replace_existing: replaceExisting }),
    }),
  addProjectRequirement: (
    projectId: string,
    payload: { title: string; description?: string; category?: string; priority?: "must" | "should" | "could"; source_ref?: string | null },
  ) => apiFetch<ProjectRequirement>(`/assurance/projects/${projectId}/requirements`, { method: "POST", body: JSON.stringify(payload) }),
  updateProjectRequirement: (
    requirementId: string,
    payload: { title?: string; description?: string; category?: string; priority?: "must" | "should" | "could" },
  ) => apiFetch<ProjectRequirement>(`/assurance/requirements/${requirementId}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteProjectRequirement: (requirementId: string) =>
    apiFetch<void>(`/assurance/requirements/${requirementId}`, { method: "DELETE" }),
  verifyAssuranceProject: (projectId: string) =>
    apiFetch<AssuranceProjectDetail>(`/assurance/projects/${projectId}/verify`, { method: "POST" }),
  auditAssuranceProject: (projectId: string) =>
    apiFetch<AssuranceProjectDetail>(`/assurance/projects/${projectId}/audit`, { method: "POST" }),
  runRuntimeAudit: (
    projectId: string,
    payload: { staging_url?: string | null; probe_paths?: string[]; confirm_non_production: boolean },
  ) =>
    apiFetch<AssuranceProjectDetail>(`/assurance/projects/${projectId}/runtime-audit`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  publishAssuranceReport: (projectId: string, expiresInDays = 30) =>
    apiFetch<AssuranceReport>(`/assurance/projects/${projectId}/report`, {
      method: "POST",
      body: JSON.stringify({ expires_in_days: expiresInDays }),
    }),
  importProjectTickets: (
    projectId: string,
    payload: { statuses?: string[]; ticket_keys?: string[]; skip_existing?: boolean } = {},
  ) =>
    apiFetch<ImportTicketsResponse>(`/assurance/projects/${projectId}/import-tickets`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  recordMilestoneDecision: (
    projectId: string,
    payload: { decision: "approved" | "changes_requested" | "disputed"; notes?: string; override_blockers?: boolean },
  ) =>
    apiFetch<AssuranceProjectDetail>(`/assurance/projects/${projectId}/milestone-decision`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listRepoPrChecks: (repoId: string) => apiFetch<PrCheckRun[]>(`/assurance/repos/${repoId}/pr-checks`),

  // Phase 4 milestones (VS-07). Internal members.
  listMilestones: (projectId: string) => apiFetch<MilestoneSummary[]>(`/assurance/projects/${projectId}/milestones`),
  createMilestone: (projectId: string, payload: { name: string; due_date?: string | null; contract_ref?: string | null }) =>
    apiFetch<MilestoneDetail>(`/assurance/projects/${projectId}/milestones`, { method: "POST", body: JSON.stringify(payload) }),
  getMilestone: (id: string) => apiFetch<MilestoneDetail>(`/milestones/${id}`),
  submitMilestoneDelivery: (id: string, payload: { delivery_ref: string; notes?: string }) =>
    apiFetch<MilestoneDetail>(`/milestones/${id}/submissions`, { method: "POST", body: JSON.stringify(payload) }),
  decideMilestone: (
    id: string,
    payload: { decision: "accepted" | "rejected" | "changes_requested"; reason: string; override_blockers?: boolean },
  ) => apiFetch<MilestoneDetail>(`/milestones/${id}/decisions`, { method: "POST", body: JSON.stringify(payload) }),
  commentOnMilestone: (id: string, payload: { body: string }) =>
    apiFetch<MilestoneDetail>(`/milestones/${id}/comments`, { method: "POST", body: JSON.stringify(payload) }),
  disputeMilestone: (id: string, payload: { reason: string; request_recheck: boolean }) =>
    apiFetch<MilestoneDetail>(`/milestones/${id}/disputes`, { method: "POST", body: JSON.stringify(payload) }),
  recheckMilestone: (id: string, payload: { reason: string }) =>
    apiFetch<MilestoneDetail>(`/milestones/${id}/recheck`, { method: "POST", body: JSON.stringify(payload) }),
  grantMilestoneClient: (id: string, payload: { email: string; expires_in_days?: number | null }) =>
    apiFetch<MilestoneDetail>(`/milestones/${id}/clients`, { method: "POST", body: JSON.stringify(payload) }),
  revokeMilestoneClient: (id: string, accessId: string) =>
    apiFetch<MilestoneDetail>(`/milestones/${id}/clients/${accessId}`, { method: "DELETE" }),

  // Client accounts: only milestones shared with them, code locations removed.
  clientListMilestones: () => apiFetch<MilestoneSummary[]>("/client/milestones"),
  clientGetMilestone: (id: string) => apiFetch<MilestoneDetail>(`/client/milestones/${id}`),
  clientDownloadCheckPdf: (id: string, checkId: string) => apiDownload(`/client/milestones/${id}/checks/${checkId}/pdf`),
  clientCommentOnMilestone: (id: string, payload: { body: string }) =>
    apiFetch<MilestoneDetail>(`/client/milestones/${id}/comments`, { method: "POST", body: JSON.stringify(payload) }),
  clientDisputeMilestone: (id: string, payload: { reason: string; request_recheck: boolean }) =>
    apiFetch<MilestoneDetail>(`/client/milestones/${id}/disputes`, { method: "POST", body: JSON.stringify(payload) }),
};

export type PrCheckRun = {
  id: string;
  repo_full_name: string;
  pr_number: number | null;
  head_sha: string;
  passed: boolean;
  requires_human_approval: boolean;
  summary: string;
  status: "current" | "stale";
  superseded_by_sha: string | null;
  stale_reason: string | null;
  publish_status: string;
  publish_detail: string | null;
  created_at: string;
};

export type MilestoneStatus = "open" | "submitted" | "changes_requested" | "accepted" | "rejected" | "disputed";

export type MilestoneSummary = {
  id: string;
  project_id: string;
  project_name: string;
  name: string;
  due_date: string | null;
  contract_ref: string | null;
  baseline_version: number | null;
  status: MilestoneStatus;
  created_at: string;
  latest_readiness: string | null;
  open_recheck_request: boolean;
};

export type MilestoneCheck = {
  id: string;
  attempt: number;
  report_id: string;
  report_version: number;
  input_hash: string;
  readiness: string;
  coverage_percent: number | null;
  reason: string | null;
  created_at: string;
};

export type MilestoneSubmission = {
  id: string;
  version: number;
  delivery_ref: string;
  notes: string | null;
  submitted_by: string | null;
  created_at: string;
  checks: MilestoneCheck[];
};

export type MilestoneEvent = {
  id: string;
  kind: string;
  decision: string | null;
  body: string | null;
  actor_label: string;
  actor_role: string;
  submission_id: string | null;
  check_id: string | null;
  created_at: string;
};

export type MilestoneClientAccess = {
  id: string;
  email: string;
  expires_at: string | null;
  revoked_at: string | null;
  active: boolean;
  created_at: string;
};

export type MilestoneDetail = MilestoneSummary & {
  submissions: MilestoneSubmission[];
  events: MilestoneEvent[];
  client_access: MilestoneClientAccess[];
};

export type AssuranceCoverageSummary = {
  total: number;
  verified: number;
  partial: number;
  missing: number;
  unverifiable: number;
  pending: number;
  coverage_pct: number;
  contradicted?: number;
  inconclusive?: number;
};

export type RequirementVerification = {
  id: string;
  requirement_id: string;
  // not_assessed: the requirement changed in a newer baseline; earlier results no longer apply.
  status: "verified" | "partial" | "contradicted" | "missing" | "inconclusive" | "unverifiable" | "pending" | "not_assessed";
  confidence_band: "high" | "medium" | "low";
  score: number;
  method: string;
  rationale: string;
  evidence_item_ids: string[];
  matched_files: string[];
  gaps: string[];
  verified_at: string;
  engine_version?: string | null;
  // Strongest evidence attained (weakest mandatory criterion). Levels are not interchangeable.
  // "unassessed": produced by an engine that does not grade evidence (v1/v2).
  evidence_level?: EvidenceLevel | "unassessed";
  needs_human_review?: boolean;
  review_reasons?: string[];
  criteria_evidence?: CriterionEvidence[];
  // "partial": only selected files were analysed, so wiring outside them is unknown.
  repository_view?: "complete" | "partial" | null;
};

export type EvidenceLevel = "runtime" | "executed_test" | "test" | "static" | "none";

export type CriterionEvidence = {
  index: number;
  text: string;
  status: string;
  evidence_level: EvidenceLevel;
  relevance: "relevant" | "weak" | "irrelevant" | "unassessed";
  mandatory: boolean;
};

export type ProjectRequirement = {
  id: string;
  project_id: string;
  key: string;
  title: string;
  description: string;
  category: string;
  priority: string;
  source_ref: string | null;
  acceptance_criteria?: string[] | null;
  source_excerpt?: string | null;
  baseline_id?: string | null;
  created_at: string;
  updated_at: string;
  latest_verification: RequirementVerification | null;
};

export type AssuranceAuditRun = {
  id: string;
  project_id: string;
  run_type: string;
  duration_ms: number;
  probes_executed: number;
  estimated_cost_usd: number;
  status: "completed" | "stopped_budget";
  stop_reason: string | null;
  items_planned: number;
  items_completed: number;
  created_at: string;
};

export type BaselineRequirement = {
  key: string;
  title: string;
  description: string;
  category: string;
  priority: string;
  acceptance_criteria: string[];
  source_excerpt: string | null;
  source_ref: string | null;
  ambiguities: string[];
  accepted_ambiguity: boolean;
  accepted_by: string | null;
  content_hash: string;
  carried_over?: boolean;
};

export type RequirementBaselineSummary = {
  id: string;
  version: number;
  status: "draft" | "confirmed" | "superseded";
  source_kind: string;
  source_name: string | null;
  source_sha256: string;
  requirement_count: number;
  unresolved_count: number;
  lock_version: number;
  created_at: string;
  confirmed_at: string | null;
};

export type RequirementBaseline = RequirementBaselineSummary & {
  source_text: string;
  requirements: BaselineRequirement[];
};

export type BaselineConfirmResult = {
  baseline: RequirementBaseline;
  added: string[];
  changed: string[];
  unchanged: string[];
  retired: string[];
};

export type BaselineCandidatePatch = {
  title?: string;
  description?: string;
  acceptance_criteria?: string[];
  priority?: "must" | "should" | "could";
};

export type AssuranceReadinessStatus =
  | "not_ready"
  | "needs_review"
  | "ready_static_only"
  | "ready_verified"
  | "not_audited";

export type AssuranceFindingCounts = {
  total: number;
  critical: number;
  high: number;
  medium: number;
  low: number;
};

export type AssuranceFinding = {
  id: string;
  project_id: string;
  repo_id: string;
  severity: "critical" | "high" | "medium" | "low";
  category: string;
  title: string;
  description: string;
  file_path: string | null;
  evidence_ref: string | null;
  method: string;
  recommendation: string;
  detected_at: string;
  first_seen_at?: string | null;
  reopened_count?: number;
};

export type AuditDimension = {
  key: string;
  label: string;
  status: "pass" | "warning" | "fail" | "not_checked";
  findings_count: number;
  method: string;
  summary: string;
};

export type VerificationHistoryPoint = {
  id: string;
  trigger: string;
  readiness_status: string;
  coverage_pct: number;
  verified_count: number;
  partial_count: number;
  missing_count: number;
  critical_findings: number;
  high_findings: number;
  medium_findings: number;
  created_at: string;
};

export type AssuranceProject = {
  id: string;
  workspace_id: string;
  repo_id: string;
  name: string;
  description: string | null;
  staging_url: string | null;
  contractor_name?: string | null;
  milestone_name?: string | null;
  contract_value_usd?: number | null;
  milestone_amount_usd?: number | null;
  approval_status?: "pending_review" | "approved" | "changes_requested" | "disputed";
  approval_notes?: string | null;
  approved_by_email?: string | null;
  approved_at?: string | null;
  last_audited_at: string | null;
  last_runtime_audited_at: string | null;
  readiness_status: AssuranceReadinessStatus;
  finding_counts: AssuranceFindingCounts;
  created_at: string;
  updated_at: string;
  coverage: AssuranceCoverageSummary;
};

export type AssuranceCostSummary = {
  total_runs: number;
  total_duration_ms: number;
  total_llm_tokens: number;
  total_estimated_cost_usd: number;
  last_run_cost_usd: number | null;
  plan_tier?: string;
  monthly_runs_used?: number;
  monthly_runs_limit?: number;
  monthly_cost_cap_usd?: number;
};

export type AssuranceRegressionDiff = {
  has_previous_snapshot: boolean;
  has_regression: boolean;
  readiness_regressed: boolean;
  previous_readiness: string | null;
  current_readiness: string;
  coverage_delta_pct: number;
  regressed_requirements: { key: string; previous_status: string; current_status: string }[];
  improved_requirements: { key: string; previous_status: string; current_status: string }[];
  new_findings: string[];
  resolved_findings: string[];
  summary: string;
};

export type AssuranceReport = {
  report_id: string;
  share_token: string;
  portal_path: string;
  title: string;
  summary_markdown: string;
  readiness_status: string;
  coverage_pct: number;
  expires_at: string | null;
  created_at: string;
};

export type ImportTicketsResponse = {
  imported_count: number;
  baseline_id?: string | null;
  skipped_count: number;
  project: AssuranceProjectDetail;
};

export type AssuranceProjectDetail = AssuranceProject & {
  spec_markdown: string | null;
  baselines?: RequirementBaselineSummary[];
  latest_run?: AssuranceAuditRun | null;
  requirements: ProjectRequirement[];
  findings: AssuranceFinding[];
  cost_summary?: AssuranceCostSummary;
  latest_regression?: AssuranceRegressionDiff | null;
  audit_dimensions?: AuditDimension[];
  verification_history?: VerificationHistoryPoint[];
};

export { API_BASE_URL };
