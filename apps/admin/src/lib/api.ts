import { API_BASE_URL } from "./config";
import { clearTokens, getAccessToken, refreshAccessToken } from "./auth";

// --- Operator Console auth (app/routers/admin_auth.py) --------------------------
// Deliberately NOT the customer-facing /auth/* surface — this hits
// /admin/auth/*, backed by the separate AdminAccount table, not `users`.

export type CurrentAdmin = {
  id: string;
  email: string;
  name: string | null;
  last_login_at: string | null;
  mfa_enabled?: boolean;
};

export type MfaSetup = { secret: string; otpauth_uri: string };

/** `detail` values /admin/auth/login uses for the second factor (R07). */
export type LoginFailure = "mfa_required" | "mfa_invalid" | "mfa_enrollment_required" | "rate_limited" | "invalid" | "unreachable";

/** Classify an apiFetch error from /admin/auth/login without exposing the raw body. */
export function classifyLoginError(err: unknown): LoginFailure {
  const message = err instanceof Error ? err.message : "";
  if (message.includes("Server unreachable")) return "unreachable";
  if (message.includes("(429)")) return "rate_limited";
  for (const code of ["mfa_enrollment_required", "mfa_required", "mfa_invalid"] as const) {
    if (message.includes(`"${code}"`)) return code;
  }
  return "invalid";
}

export type TokenPair = {
  access_token: string;
  /** The API no longer returns the refresh token in the body (httpOnly
   * cookie only) — kept optional for older response shapes. */
  refresh_token?: string;
  token_type: string;
  expires_in: number;
  admin: CurrentAdmin;
};

// --- Super-Admin Dashboard (spec Section 7) -------------------------------------

export type AdminOverview = {
  workspace_count: number;
  active_workspace_count: number;
  user_count: number;
  total_mrr: number;
  open_error_count: number;
  unresolved_flag_count: number;
  open_contact_message_count: number;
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

export type PricingPlanUpdate = {
  name?: string;
  price_usd?: number;
  billing_interval?: "month" | "year";
  is_active?: boolean;
};

export type ContactMessage = {
  id: string;
  name: string;
  email: string;
  reason: string;
  message: string;
  resolved_at: string | null;
  created_at: string;
};

export type AdminWorkspace = {
  id: string;
  name: string;
  account_login: string;
  plan_tier: string;
  status: string;
  mrr: number;
  repo_count: number;
  user_count: number;
  created_at: string;
};

export type AdminUser = {
  id: string;
  email: string | null;
  github_login: string | null;
  name: string | null;
  role: string;
  workspace_id: string | null;
  workspace_name: string | null;
  last_login_at: string | null;
  created_at: string;
};

export type AdminErrorEvent = {
  id: string;
  workspace_id: string | null;
  source: string;
  severity: string;
  message: string;
  stack_ref: string | null;
  resolved_at: string | null;
  created_at: string;
};

export type AdminSystemMetric = {
  id: string;
  metric_name: string;
  value: number;
  workspace_id: string | null;
  recorded_at: string;
};

export type AdminRevenue = {
  total_mrr: number;
  workspace_count: number;
  by_plan_tier: Record<string, number>;
  by_status: Record<string, number>;
  stripe_configured: boolean;
  paystack_configured: boolean;
  stripe_last_webhook_at: string | null;
  paystack_last_webhook_at: string | null;
  stripe_failed_webhooks_24h: number;
  paystack_failed_webhooks_24h: number;
};

export type AdminFeatureFlag = {
  id: string;
  key: string;
  description: string | null;
  enabled_globally: boolean;
  enabled_workspace_ids: string[];
  min_plan_tier: string | null;
  created_at: string;
  updated_at: string;
};

export type AdminRepo = {
  id: string;
  full_name: string;
  default_branch: string;
  is_active: boolean;
  slack_channel_id: string | null;
  service_id: string | null;
};

export type AdminSubscription = {
  plan_tier: string;
  status: string;
  mrr: number;
  renewed_at: string | null;
  payment_provider: string | null;
};

export type AdminWorkspaceSubscription = AdminSubscription & {
  id: string;
  workspace_id: string;
  workspace_name: string;
  account_login: string;
  trial_ends_at: string | null;
  has_active_access: boolean;
  created_at: string;
};

export type ImpersonationToken = {
  access_token: string;
  expires_in: number;
  target_user_id: string;
  target_user_email: string | null;
  target_user_role: string;
};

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

export type AdminWebhookEvent = {
  id: string;
  provider: string;
  event_id: string;
  event_type: string;
  status: string;
  attempts: number;
  last_error: string | null;
  received_at: string;
  processed_at: string | null;
};

export type ServerHealth = {
  ok: boolean;
  status: string;
  url: string;
  database?: string;
  error?: string;
};

async function doFetch(path: string, init: RequestInit | undefined, accessToken: string | null): Promise<Response> {
  return fetch(`${API_BASE_URL}${path}`, {
    ...init,
    // The httpOnly `verisprint_admin_refresh` cookie is the session now —
    // every request (login, refresh, data) must be allowed to carry it.
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...init?.headers,
    },
    cache: "no-store",
  });
}

/** For endpoints reachable without a session (login, pricing-plans) */
async function apiFetchNoAuth<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await doFetch(path, init, null);
  } catch (err: unknown) {
    throw new Error(`Server unreachable at ${API_BASE_URL} (${(err as Error).message})`);
  }
  if (!res.ok) {
    const errorBody = await res.text().catch(() => "");
    throw new Error(`API ${path} failed (${res.status}): ${errorBody || res.statusText}`);
  }
  return res.json() as Promise<T>;
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await doFetch(path, init, getAccessToken());
  } catch (err: unknown) {
    throw new Error(`Server unreachable at ${API_BASE_URL} (${(err as Error).message})`);
  }
  if (res.status === 401) {
    try {
      const newToken = await refreshAccessToken();
      if (newToken) {
        res = await doFetch(path, init, newToken);
      } else if (typeof window !== "undefined") {
        clearTokens();
        window.location.replace("/login");
      }
    } catch {
      if (typeof window !== "undefined") {
        clearTokens();
        window.location.replace("/login");
      }
    }
  }
  if (!res.ok) {
    const errorBody = await res.text().catch(() => "");
    throw new Error(`API ${path} failed (${res.status}): ${errorBody || res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export type BillingReconciliation = {
  checked_at: string;
  workspaces_checked: number;
  provider_check: "done" | "partial" | "not_configured";
  items: { kind: string; detail: string; workspace_id: string | null; workspace_name: string | null }[];
};

export const api = {
  checkServerHealth: async (): Promise<ServerHealth> => {
    try {
      const res = await fetch(`${API_BASE_URL}/health`, { cache: "no-store", credentials: "include" });
      if (res.ok) {
        const data = await res.json().catch(() => ({ status: "ok" }));
        return { ok: true, status: data.status || "ok", url: API_BASE_URL, database: "ok" };
      }
      return { ok: false, status: `HTTP ${res.status}`, url: API_BASE_URL };
    } catch (err: unknown) {
      return { ok: false, status: "offline", url: API_BASE_URL, error: (err as Error).message };
    }
  },

  login: (email: string, password: string, otp?: string) =>
    apiFetchNoAuth<TokenPair>("/admin/auth/login", {
      method: "POST",
      body: JSON.stringify(otp ? { email, password, otp } : { email, password }),
    }),
  mfaSetup: () => apiFetch<MfaSetup>("/admin/auth/mfa/setup", { method: "POST" }),
  mfaConfirm: (code: string) =>
    apiFetch<{ recovery_codes: string[] }>("/admin/auth/mfa/confirm", { method: "POST", body: JSON.stringify({ code }) }),
  mfaDisable: (code: string) =>
    apiFetch<{ ok: boolean }>("/admin/auth/mfa/disable", { method: "POST", body: JSON.stringify({ code }) }),
  me: () => apiFetch<CurrentAdmin>("/admin/auth/me"),

  adminOverview: () => apiFetch<AdminOverview>("/admin/overview"),
  adminListWorkspaces: (search?: string) => apiFetch<AdminWorkspace[]>(`/admin/workspaces${search ? `?search=${encodeURIComponent(search)}` : ""}`),
  adminGetWorkspace: (workspaceId: string) => apiFetch<AdminWorkspace>(`/admin/workspaces/${workspaceId}`),
  adminUpdateWorkspace: (workspaceId: string, payload: { status?: string; plan_tier?: string }) =>
    apiFetch<AdminWorkspace>(`/admin/workspaces/${workspaceId}`, { method: "PATCH", body: JSON.stringify(payload) }),
  adminWorkspaceRepos: (workspaceId: string) => apiFetch<AdminRepo[]>(`/admin/workspaces/${workspaceId}/repos`),
  adminWorkspaceSubscription: (workspaceId: string) =>
    apiFetch<AdminSubscription | null>(`/admin/workspaces/${workspaceId}/subscription`),
  adminImpersonateWorkspace: (workspaceId: string) =>
    apiFetch<ImpersonationToken>(`/admin/workspaces/${workspaceId}/impersonate`, { method: "POST" }),
  adminListUsers: (search?: string, workspaceId?: string) =>
    apiFetch<AdminUser[]>(
      `/admin/users?${search ? `search=${encodeURIComponent(search)}&` : ""}${workspaceId ? `workspace_id=${workspaceId}` : ""}`
    ),
  adminListErrors: (includeResolved = false) => apiFetch<AdminErrorEvent[]>(`/admin/errors?include_resolved=${includeResolved}`),
  adminResolveError: (errorId: string) => apiFetch<AdminErrorEvent>(`/admin/errors/${errorId}/resolve`, { method: "POST" }),
  adminListContactMessages: (includeResolved = false) =>
    apiFetch<ContactMessage[]>(`/admin/contact-messages?include_resolved=${includeResolved}`),
  adminResolveContactMessage: (messageId: string) =>
    apiFetch<ContactMessage>(`/admin/contact-messages/${messageId}/resolve`, { method: "POST" }),
  adminListMetrics: (metricName?: string) => apiFetch<AdminSystemMetric[]>(`/admin/metrics${metricName ? `?metric_name=${metricName}` : ""}`),
  adminRevenue: () => apiFetch<AdminRevenue>("/admin/revenue"),
  adminListSubscriptions: (status?: string, search?: string) => {
    const params = new URLSearchParams();
    if (status) params.set("status", status);
    if (search) params.set("search", search);
    const qs = params.toString();
    return apiFetch<AdminWorkspaceSubscription[]>(`/admin/subscriptions${qs ? `?${qs}` : ""}`);
  },
  listPricingPlans: () => apiFetchNoAuth<PricingPlan[]>("/pricing-plans"),
  setPricingPlan: (tier: string, payload: PricingPlanUpdate) =>
    apiFetch<PricingPlan>(`/pricing-plans/${tier}`, { method: "PUT", body: JSON.stringify(payload) }),
  adminListFlags: () => apiFetch<AdminFeatureFlag[]>("/admin/flags"),
  adminCreateFlag: (payload: { key: string; description?: string; enabled_globally?: boolean; min_plan_tier?: string | null }) =>
    apiFetch<AdminFeatureFlag>("/admin/flags", { method: "POST", body: JSON.stringify(payload) }),
  adminUpdateFlag: (flagId: string, payload: Partial<{ description: string; enabled_globally: boolean; min_plan_tier: string | null }>) =>
    apiFetch<AdminFeatureFlag>(`/admin/flags/${flagId}`, { method: "PATCH", body: JSON.stringify(payload) }),
  adminAuditLog: (limit = 100, workspaceId?: string) =>
    apiFetch<AuditLogEntry[]>(`/admin/audit?limit=${limit}${workspaceId ? `&workspace_id=${workspaceId}` : ""}`),
  adminBillingReconciliation: () => apiFetch<BillingReconciliation>("/admin/billing/reconciliation"),
  adminListWebhooks: (status?: string) =>
    apiFetch<AdminWebhookEvent[]>(`/admin/webhooks${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  adminReplayWebhook: (webhookEventId: string) =>
    apiFetch<AdminWebhookEvent>(`/admin/webhooks/${webhookEventId}/replay`, { method: "POST" }),
  /** R10: typed account name plus re-authentication (password, and the
   * authenticator or recovery code when MFA is on). */
  adminEraseWorkspace: (workspaceId: string, confirmAccountLogin: string, password: string, mfaCode: string | null) =>
    apiFetch<{ erased: boolean; workspace_id: string }>(`/admin/workspaces/${workspaceId}/erase`, {
      method: "POST",
      body: JSON.stringify({ confirm_account_login: confirmAccountLogin, password, mfa_code: mfaCode || null }),
    }),
};

export { API_BASE_URL };
