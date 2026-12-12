"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Check, CreditCard, GitBranch, KeyRound, Palette, Plug, Settings, ShieldAlert, Users } from "lucide-react";
import {
  api,
  type CurrentUser,
  type Integration,
  type MCPConfig,
  type PricingPlan,
  type Repo,
  type Service,
  type Subscription,
  type Team,
  type TicketSyncResult,
  type WorkspaceSSOConfig,
  type WorkspaceSettings,
} from "@/lib/api";
import { clearTokens, useAccessTokenClaims, isWorkspaceAdminRole } from "@/lib/auth";
import { API_BASE_URL } from "@/lib/config";
import { PanelGridSkeleton, SkeletonBox } from "@/components/Skeletons";
import {
  Badge,
  Card,
  ErrorState,
  Input,
  PageContainer,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  Select,
} from "@/components/ui";

const KNOWN_PROVIDERS = ["linear", "jira", "pagerduty", "datadog", "opsgenie"] as const;
const INVITABLE_ROLES = ["client", "viewer", "developer", "reviewer", "manager", "workspace_admin"] as const;
const ROLE_LABEL: Record<string, string> = {
  super_admin: "Super Admin",
  owner: "Owner",
  workspace_admin: "Workspace Admin",
  reviewer: "Reviewer",
  viewer: "Viewer",
  manager: "Manager",
  developer: "Developer",
  client: "Client",
};

/** Workspace settings: white-label branding + ROI calculator inputs. */
export default function SettingsPage() {
  const [settings, setSettings] = useState<WorkspaceSettings | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const workspaceId = useAccessTokenClaims()?.workspace_id ?? null;

  const loadSettings = useCallback(() => {
    if (!workspaceId) return;
    setLoadError(null);
    api
      .getSettings(workspaceId)
      .then(setSettings)
      .catch(() => setLoadError("Couldn't load workspace settings from the API."));
  }, [workspaceId]);

  useEffect(() => {
    if (!workspaceId) return;
    queueMicrotask(loadSettings);
  }, [workspaceId, loadSettings]);

  async function handleSave() {
    if (!settings || !workspaceId) return;
    const updated = await api.updateSettings(workspaceId, {
      name: settings.name,
      logo_url: settings.logo_url,
      primary_color_hex: settings.primary_color_hex,
      avg_standup_minutes: settings.avg_standup_minutes,
      hourly_rate_usd: settings.hourly_rate_usd,
    });
    setSettings(updated);
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  }

  const role = useAccessTokenClaims()?.role;
  const isWorkspaceAdmin = isWorkspaceAdminRole(role);

  if (!workspaceId) {
    return (
      <PageContainer>
        <p className="py-8 text-sm text-[var(--text-dim)]">Sign in to a workspace to manage settings.</p>
      </PageContainer>
    );
  }
  if (loadError) {
    return (
      <PageContainer>
        <ErrorState title="Couldn't load settings" message={loadError} onRetry={loadSettings} />
      </PageContainer>
    );
  }
  if (!settings) {
    return (
      <PageContainer className="space-y-6">
        <div className="space-y-2">
          <SkeletonBox className="h-8 w-40" />
          <SkeletonBox className="h-4 w-72" />
        </div>
        <PanelGridSkeleton count={2} />
      </PageContainer>
    );
  }

  const navPills = [
    { href: "#branding-roi", label: "Branding & ROI", icon: Palette },
    { href: "#billing", label: "Billing", icon: CreditCard },
    { href: "#segmentation", label: "Teams & Services", icon: GitBranch },
    { href: "#integrations", label: "Integrations", icon: Plug },
    ...(isWorkspaceAdmin
      ? [
          { href: "#members", label: "Members", icon: Users },
          { href: "#sso", label: "SSO / SCIM", icon: KeyRound },
          { href: "#mcp", label: "MCP", icon: Settings },
          { href: "#danger-zone", label: "Danger Zone", icon: ShieldAlert },
        ]
      : []),
  ];

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Workspace Administration"
        icon={<Settings className="h-5 w-5" aria-hidden />}
        title="Settings"
        subtitle="White-label branding for the Client Portal, ROI inputs, billing, segmentation, integrations, and access controls."
      />

      <nav aria-label="Settings sections" className="mt-6 flex flex-wrap gap-2">
        {navPills.map((item) => {
          const Icon = item.icon;
          return (
            <a
              key={item.href}
              href={item.href}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-white px-3.5 py-1.5 text-xs font-semibold text-[var(--text-muted)] shadow-2xs transition-colors hover:border-[#cde0e4] hover:bg-[#eef5f6]/60 hover:text-[#014251]"
            >
              <Icon className="h-3.5 w-3.5" aria-hidden />
              <span>{item.label}</span>
            </a>
          );
        })}
      </nav>

      <div id="branding-roi" className="mt-8 scroll-mt-20">
        <Card className="space-y-5">
          <div className="flex items-center gap-2 border-b border-[var(--line)] pb-3">
            <Palette className="h-4 w-4 text-[#014251]" aria-hidden />
            <h2 className="font-semibold text-[var(--foreground)]">Branding &amp; ROI Calibration</h2>
          </div>
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label="Workspace / agency name (Client Portal branding)">
              <Input className="w-full" value={settings.name} onChange={(e) => setSettings({ ...settings, name: e.target.value })} />
            </Field>
            <Field label="Logo URL">
              <Input className="w-full" value={settings.logo_url ?? ""} onChange={(e) => setSettings({ ...settings, logo_url: e.target.value || null })} />
            </Field>
            <Field label="Primary color">
              <div className="flex items-center gap-3">
                <input
                  type="color"
                  className="h-10 w-16 rounded-xl border border-[var(--line-strong)] cursor-pointer"
                  value={settings.primary_color_hex}
                  onChange={(e) => setSettings({ ...settings, primary_color_hex: e.target.value })}
                />
                <span className="font-mono text-xs text-[var(--text-dim)]">{settings.primary_color_hex}</span>
              </div>
            </Field>
            <Field label="Average standup length (minutes) — ROI calculator">
              <Input type="number" className="w-32" value={settings.avg_standup_minutes} onChange={(e) => setSettings({ ...settings, avg_standup_minutes: Number(e.target.value) })} />
            </Field>
            <Field label="Hourly rate (USD) — leave blank to keep dollar figures hidden">
              <Input
                type="number"
                className="w-40"
                value={settings.hourly_rate_usd ?? ""}
                onChange={(e) => setSettings({ ...settings, hourly_rate_usd: e.target.value ? Number(e.target.value) : null })}
              />
            </Field>
          </div>

          <div className="flex items-center gap-3 border-t border-[var(--line)] pt-4">
            <PrimaryButton onClick={handleSave}>Save branding &amp; ROI</PrimaryButton>
            {saved && (
              <span className="inline-flex items-center gap-1 text-sm font-medium text-emerald-600">
                <Check className="h-4 w-4" aria-hidden />
                Saved.
              </span>
            )}
          </div>
        </Card>
      </div>

      <div id="billing" className="scroll-mt-20">
        <BillingSection isWorkspaceAdmin={isWorkspaceAdmin} />
      </div>
      <div id="segmentation" className="scroll-mt-20">
        <SegmentationSection />
      </div>
      <div id="integrations" className="scroll-mt-20">
        <IntegrationsSection workspaceId={workspaceId} isWorkspaceAdmin={isWorkspaceAdmin} />
      </div>
      {/* Team management, SSO/SCIM, and MCP tokens are Workspace-Admin-only
          on the backend (require_role(WORKSPACE_ADMIN) in auth.py,
          sso_config.py, mcp_config.py) — gated here too so a Manager or
          Developer never fires a request that's guaranteed to 403. */}
      {isWorkspaceAdmin && (
        <div id="members" className="scroll-mt-20">
          <TeamSection />
        </div>
      )}
      {isWorkspaceAdmin && (
        <div id="sso" className="scroll-mt-20">
          <SSOConfigSection />
        </div>
      )}
      {isWorkspaceAdmin && (
        <div id="mcp" className="scroll-mt-20">
          <MCPConfigSection />
        </div>
      )}
      {role === "owner" && settings && (
        <div id="danger-zone" className="scroll-mt-20">
          <DangerZoneSection workspaceName={settings.name} />
        </div>
      )}
    </PageContainer>
  );
}

const TIER_LABEL: Record<string, string> = { free: "Free", team: "Team", growth: "Growth", agency: "Agency", enterprise: "Enterprise" };

function BillingSection({ isWorkspaceAdmin }: { isWorkspaceAdmin: boolean }) {
  const [sub, setSub] = useState<Subscription | null>(null);
  const [plans, setPlans] = useState<PricingPlan[]>([]);
  const [provider, setProvider] = useState<"stripe" | "paystack">("stripe");
  const [busyTier, setBusyTier] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function load() {
    api.getSubscription().then(setSub);
    api.listPricingPlans().then(setPlans);
  }
  useEffect(load, []);

  async function subscribe(tier: string) {
    setError(null);
    setBusyTier(tier);
    try {
      const { checkout_url } = await api.createCheckout({
        plan_tier: tier,
        provider,
        success_url: `${window.location.origin}/settings`,
        cancel_url: `${window.location.origin}/settings`,
      });
      window.location.assign(checkout_url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't start checkout — try again in a moment.");
    } finally {
      setBusyTier(null);
    }
  }

  async function openPortal() {
    setError(null);
    try {
      const { portal_url } = await api.createBillingPortal(`${window.location.origin}/settings`);
      window.location.assign(portal_url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't open the billing portal.");
    }
  }

  if (!sub) return null;
  // Only plans backed by a real Stripe/Paystack product can be checked out.
  const purchasablePlans = plans.filter(
    (p) => p.is_active && p.price_usd > 0 && (provider === "stripe" ? p.has_stripe_price : p.has_paystack_plan),
  );

  return (
    <Card className="mt-8 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--line)] pb-3">
        <div className="flex items-center gap-2">
          <CreditCard className="h-4 w-4 text-[#014251]" aria-hidden />
          <div>
            <h2 className="font-semibold text-[var(--foreground)]">Plan &amp; Billing</h2>
            <p className="mt-0.5 text-xs text-[var(--text-dim)]">
              Current plan: <strong className="text-[var(--foreground)]">{TIER_LABEL[sub.plan_tier] ?? sub.plan_tier}</strong>
              {sub.status !== "trialing" && <> · {sub.status}</>}
              {sub.mrr > 0 && <> · ${sub.mrr.toLocaleString()}/mo</>}
            </p>
          </div>
        </div>
        {isWorkspaceAdmin && sub.plan_tier !== "free" && sub.payment_provider === "stripe" && (
          <SecondaryButton onClick={openPortal} className="px-4 py-2 text-xs">Manage billing</SecondaryButton>
        )}
      </div>

      {isWorkspaceAdmin && (
        <>
          <div>
            <p className="text-xs font-semibold text-[var(--text-dim)]">Payment method</p>
            <div className="mt-1.5 inline-flex rounded-full border border-[var(--line-strong)] bg-[#fafbfd] p-1">
              <button
                type="button"
                onClick={() => setProvider("stripe")}
                className={`rounded-full px-3.5 py-1 text-xs font-semibold transition-all cursor-pointer ${
                  provider === "stripe" ? "bg-[#014251] text-white shadow-xs" : "text-[var(--text-muted)] hover:text-[var(--foreground)]"
                }`}
              >
                Card (Stripe)
              </button>
              <button
                type="button"
                onClick={() => setProvider("paystack")}
                className={`rounded-full px-3.5 py-1 text-xs font-semibold transition-all cursor-pointer ${
                  provider === "paystack" ? "bg-[#014251] text-white shadow-xs" : "text-[var(--text-muted)] hover:text-[var(--foreground)]"
                }`}
              >
                Paystack
              </button>
            </div>
            <p className="mt-1.5 text-xs text-[var(--text-dim)]">Paystack is available for workspaces billed in regions Stripe doesn&apos;t support.</p>
          </div>

          {purchasablePlans.length > 0 && (
            <div className="grid gap-4 sm:grid-cols-3">
              {purchasablePlans.map((p) => (
                <div
                  key={p.tier}
                  className={`flex flex-col justify-between rounded-2xl border p-4 transition-colors ${
                    sub.plan_tier === p.tier
                      ? "border-[#014251] bg-gradient-to-br from-white to-[#eef5f6]"
                      : "border-[var(--line)] bg-[#fafbfd]"
                  }`}
                >
                  <div>
                    <p className="font-semibold text-[var(--foreground)]">{p.name}</p>
                    <p className="mt-1.5 text-2xl font-bold tabular-nums text-[var(--foreground)]">
                      ${p.price_usd}
                      <span className="ml-0.5 text-xs font-normal text-[var(--text-dim)]">/{p.billing_interval}</span>
                    </p>
                  </div>
                  <div className="mt-4">
                    {sub.plan_tier === p.tier ? (
                      <Badge tone="brand">Current plan</Badge>
                    ) : (
                      <SecondaryButton className="w-full py-2 text-xs" onClick={() => subscribe(p.tier)} disabled={busyTier === p.tier}>
                        {busyTier === p.tier ? "Redirecting…" : "Subscribe"}
                      </SecondaryButton>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
          {purchasablePlans.length === 0 && (
            <p className="text-xs text-[var(--text-dim)]">
              Online checkout isn&apos;t open yet — email <a href="mailto:hello@verisprint.dev" className="underline">hello@verisprint.dev</a> to upgrade.
            </p>
          )}
          {error && <p className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">{error}</p>}
        </>
      )}
    </Card>
  );
}

/** The API's `detail` text (written for users) from an apiFetch error, never the raw body. */
function apiErrorDetail(err: unknown, fallback: string): string {
  const message = err instanceof Error ? err.message : "";
  const match = message.match(/\{[\s\S]*\}$/);
  if (match) {
    try {
      const detail = (JSON.parse(match[0]) as { detail?: unknown }).detail;
      if (typeof detail === "string" && detail.length > 0) return detail;
    } catch {
      // not JSON — fall through to the generic message
    }
  }
  return fallback;
}

function TeamSection() {
  const claims = useAccessTokenClaims();
  const currentUserId = claims?.sub ?? null;
  // Only owners may grant the owner role or act on owners (enforced by the API).
  const amOwner = claims?.role === "owner";
  const assignableRoles: readonly string[] = amOwner ? [...INVITABLE_ROLES, "owner"] : INVITABLE_ROLES;
  const [members, setMembers] = useState<CurrentUser[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState<string>("developer");
  const [status, setStatus] = useState<"idle" | "inviting" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const [invited, setInvited] = useState<string | null>(null);

  async function refresh() {
    setMembers(await api.listWorkspaceUsers());
    setLoaded(true);
  }

  useEffect(() => {
    // Deferred to a microtask — see dashboard/page.tsx for why.
    queueMicrotask(() => {
      refresh();
    });
  }, []);

  async function handleInvite() {
    if (!email.trim()) return;
    setStatus("inviting");
    setError(null);
    try {
      await api.inviteUser(email.trim(), role, name.trim() || undefined);
      setInvited(email.trim());
      setEmail("");
      setName("");
      await refresh();
      setStatus("idle");
    } catch (err) {
      setError(apiErrorDetail(err, "Couldn't send that invite — check the email address and try again, or contact us if it keeps failing."));
      setStatus("error");
    }
  }

  async function handleRoleChange(userId: string, newRole: string) {
    setError(null);
    try {
      await api.changeUserRole(userId, newRole);
    } catch (err) {
      setError(apiErrorDetail(err, "Couldn't change that role. Try again, or contact us if it keeps failing."));
    }
    await refresh();
  }

  async function handleRemove(userId: string) {
    setError(null);
    try {
      await api.removeUser(userId);
    } catch (err) {
      setError(apiErrorDetail(err, "Couldn't remove that teammate. Try again, or contact us if it keeps failing."));
    }
    await refresh();
  }

  return (
    <Card className="mt-8 space-y-5">
      <div className="border-b border-[var(--line)] pb-3">
        <div className="flex items-center gap-2">
          <Users className="h-4 w-4 text-[#014251]" aria-hidden />
          <h2 className="font-semibold text-[var(--foreground)]">Team Members</h2>
        </div>
        <p className="mt-1 text-xs text-[var(--text-dim)]">
          Invite teammates by email — they get a one-time link to set a password and join this workspace. GitHub OAuth stays active for org members.
        </p>
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-[180px] flex-1">
          <label className="block text-xs font-semibold text-[var(--text-dim)]">Email</label>
          <Input aria-label="Email" className="mt-1.5 w-full" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="teammate@company.com" />
        </div>
        <div className="min-w-[140px]">
          <label className="block text-xs font-semibold text-[var(--text-dim)]">Name (optional)</label>
          <Input aria-label="Name (optional)" className="mt-1.5 w-full" value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div>
          <label className="block text-xs font-semibold text-[var(--text-dim)]">Role</label>
          <div className="mt-1.5">
            <Select
              aria-label="Invite role"
              value={role}
              onChange={(e) => setRole(e.target.value)}
            >
              {assignableRoles.map((r) => (
                <option key={r} value={r}>{ROLE_LABEL[r]}</option>
              ))}
            </Select>
          </div>
        </div>
        <PrimaryButton onClick={handleInvite} disabled={!email.trim() || status === "inviting"}>
          {status === "inviting" ? "Sending…" : "Send invite"}
        </PrimaryButton>
      </div>

      {invited && <p className="text-sm font-medium text-emerald-600">Invite sent to {invited}.</p>}
      {error && <p className="text-sm text-rose-600">{error}</p>}

      <div className="space-y-2 border-t border-[var(--line)] pt-4">
        {!loaded && (
          <div className="space-y-2" aria-busy="true">
            <SkeletonBox className="h-11 w-full rounded-xl" />
            <SkeletonBox className="h-11 w-full rounded-xl" />
          </div>
        )}
        {loaded && members.length === 0 && <p className="text-sm text-[var(--text-dim)]">No teammates yet — invite one above.</p>}
        {members.map((m) => {
          const isSelf = m.id === currentUserId;
          return (
            <div key={m.id} className="flex items-center justify-between gap-3 rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3.5 py-2.5 text-sm">
              <div className="min-w-0">
                <p className="truncate font-medium text-[var(--foreground)]">{m.name || m.email || m.github_login || "Unnamed"}</p>
                <p className="truncate text-xs text-[var(--text-dim)]">{m.email ?? m.github_login}</p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                {isSelf ? (
                  <Badge tone="brand">{ROLE_LABEL[m.role] ?? m.role} (you)</Badge>
                ) : assignableRoles.includes(m.role) ? (
                  <>
                    <Select
                      aria-label={`Role for ${m.name || m.email || m.github_login}`}
                      className="rounded-full py-1 text-xs"
                      value={m.role}
                      onChange={(e) => handleRoleChange(m.id, e.target.value)}
                    >
                      {assignableRoles.map((r) => (
                        <option key={r} value={r}>{ROLE_LABEL[r]}</option>
                      ))}
                    </Select>
                    <SecondaryButton className="px-3 py-1 text-xs" onClick={() => handleRemove(m.id)}>Remove</SecondaryButton>
                  </>
                ) : (
                  // m.role is outside INVITABLE_ROLES (e.g. "client") — not
                  // a role this dropdown can set, so render it as a
                  // read-only badge instead of a <select> whose value
                  // wouldn't match any <option> (browsers silently fall
                  // back to displaying the first option, which previously
                  // showed every Client teammate mislabeled as "Manager"
                  // and risked silently promoting them on next interaction).
                  <>
                    <Badge tone="default">{ROLE_LABEL[m.role] ?? m.role}</Badge>
                    {/* Only an owner may remove an owner; the API enforces it too. */}
                    {(m.role !== "owner" || amOwner) && (
                      <SecondaryButton className="px-3 py-1 text-xs" onClick={() => handleRemove(m.id)}>Remove</SecondaryButton>
                    )}
                  </>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
}

function SegmentationSection() {
  const [teams, setTeams] = useState<Team[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [repos, setRepos] = useState<Repo[]>([]);
  const [teamName, setTeamName] = useState("");
  const [teamLogins, setTeamLogins] = useState("");
  const [serviceName, setServiceName] = useState("");

  async function refresh() {
    const [t, s, r] = await Promise.all([api.listTeams(), api.listServices(), api.listRepos()]);
    setTeams(t);
    setServices(s);
    setRepos(r);
  }

  useEffect(() => {
    // Deferred to a microtask — see dashboard/page.tsx for why.
    queueMicrotask(() => {
      refresh();
    });
  }, []);

  async function handleCreateTeam() {
    if (!teamName.trim()) return;
    const logins = teamLogins.split(",").map((l) => l.trim()).filter(Boolean);
    await api.createTeam(teamName.trim(), logins);
    setTeamName("");
    setTeamLogins("");
    await refresh();
  }

  async function handleCreateService() {
    if (!serviceName.trim()) return;
    await api.createService(serviceName.trim());
    setServiceName("");
    await refresh();
  }

  async function handleAssignService(repoId: string, serviceId: string) {
    await api.updateRepo(repoId, { service_id: serviceId || null });
    await refresh();
  }

  return (
    <Card className="mt-8 space-y-6">
      <div className="border-b border-[var(--line)] pb-3">
        <div className="flex items-center gap-2">
          <GitBranch className="h-4 w-4 text-[#014251]" aria-hidden />
          <h2 className="font-semibold text-[var(--foreground)]">Segmentation (Teams &amp; Services)</h2>
        </div>
        <p className="mt-1 text-xs text-[var(--text-dim)]">
          Teams group GitHub logins for efficiency metrics; Services group repositories into logical multi-repo products.
        </p>
      </div>

      <div>
        <h3 className="text-sm font-semibold text-[var(--text-muted)]">Teams</h3>
        <div className="mt-2 space-y-2">
          {teams.length === 0 && <p className="text-sm text-[var(--text-dim)]">No teams yet.</p>}
          {teams.map((t) => (
            <div key={t.id} className="flex items-center justify-between rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3.5 py-2.5 text-sm">
              <div>
                <span className="font-medium text-[var(--text-muted)]">{t.name}</span>
                <span className="ml-2 text-xs text-[var(--text-dim)]">{t.member_github_logins.join(", ") || "no members"}</span>
              </div>
              <SecondaryButton className="px-3 py-1 text-xs" onClick={() => api.deleteTeam(t.id).then(refresh)}>
                Delete
              </SecondaryButton>
            </div>
          ))}
        </div>
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <div>
            <label className="block text-xs font-semibold text-[var(--text-dim)]">Team name</label>
            <Input aria-label="Team name" className="mt-1.5" value={teamName} onChange={(e) => setTeamName(e.target.value)} placeholder="Platform Team" />
          </div>
          <div className="min-w-[220px] flex-1">
            <label className="block text-xs font-semibold text-[var(--text-dim)]">GitHub logins (comma-separated)</label>
            <Input aria-label="GitHub logins (comma-separated)" className="mt-1.5 w-full" value={teamLogins} onChange={(e) => setTeamLogins(e.target.value)} placeholder="alice, bob" />
          </div>
          <PrimaryButton onClick={handleCreateTeam}>Create team</PrimaryButton>
        </div>
      </div>

      <div>
        <h3 className="text-sm font-semibold text-[var(--text-muted)]">Services</h3>
        <div className="mt-2 space-y-2">
          {services.length === 0 && <p className="text-sm text-[var(--text-dim)]">No services yet.</p>}
          {services.map((s) => (
            <div key={s.id} className="flex items-center justify-between rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3.5 py-2.5 text-sm">
              <div>
                <span className="font-medium text-[var(--text-muted)]">{s.name}</span>
                <span className="ml-2 text-xs text-[var(--text-dim)]">{s.repo_ids.length} repo(s)</span>
              </div>
              <SecondaryButton className="px-3 py-1 text-xs" onClick={() => api.deleteService(s.id).then(refresh)}>
                Delete
              </SecondaryButton>
            </div>
          ))}
        </div>
        <div className="mt-3 flex items-end gap-3">
          <div>
            <label className="block text-xs font-semibold text-[var(--text-dim)]">Service name</label>
            <Input aria-label="Service name" className="mt-1.5" value={serviceName} onChange={(e) => setServiceName(e.target.value)} placeholder="Checkout Service" />
          </div>
          <PrimaryButton onClick={handleCreateService}>Create service</PrimaryButton>
        </div>

        {services.length > 0 && repos.length > 0 && (
          <div className="mt-4">
            <p className="text-xs font-semibold text-[var(--text-dim)]">Assign repos to a service</p>
            <div className="mt-2 space-y-1.5">
              {repos.map((r) => (
                <div key={r.id} className="flex items-center justify-between gap-3 rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3 py-2 text-sm">
                  <span className="truncate font-mono text-xs text-[var(--foreground)]">{r.full_name}</span>
                  <Select
                    aria-label={`Service for ${r.full_name}`}
                    className="py-1 text-xs"
                    value={r.service_id ?? ""}
                    onChange={(e) => handleAssignService(r.id, e.target.value)}
                  >
                    <option value="">Ungrouped</option>
                    {services.map((s) => (
                      <option key={s.id} value={s.id}>{s.name}</option>
                    ))}
                  </Select>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}

function IntegrationsSection({ workspaceId, isWorkspaceAdmin }: { workspaceId: string; isWorkspaceAdmin: boolean }) {
  const [integrations, setIntegrations] = useState<Integration[]>([]);
  const [repos, setRepos] = useState<Repo[]>([]);
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [provider, setProvider] = useState<(typeof KNOWN_PROVIDERS)[number]>("linear");
  const [apiKey, setApiKey] = useState("");
  const [jiraBaseUrl, setJiraBaseUrl] = useState("");
  const [jiraEmail, setJiraEmail] = useState("");
  const [syncRepoId, setSyncRepoId] = useState("");
  const [syncProjectKey, setSyncProjectKey] = useState("");
  const [syncing, setSyncing] = useState(false);
  const [syncResult, setSyncResult] = useState<TicketSyncResult | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);

  useEffect(() => {
    api.resolvedFeatureFlags(["open_integration_framework"]).then((r) => setEnabled(r.flags.open_integration_framework ?? false));
  }, []);

  async function refresh() {
    const [list, repoList] = await Promise.all([api.listIntegrations(workspaceId), api.listRepos()]);
    setIntegrations(list);
    setRepos(repoList);
    if (repoList.length > 0 && !syncRepoId) {
      setSyncRepoId(repoList[0].id);
    }
  }

  useEffect(() => {
    // Deferred to a microtask — see dashboard/page.tsx for why.
    queueMicrotask(() => {
      if (enabled) refresh();
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled]);

  async function handleConnect() {
    const config: Record<string, string> = {};
    if (apiKey.trim()) config.api_key = apiKey.trim();
    if (provider === "jira") {
      if (jiraBaseUrl.trim()) config.base_url = jiraBaseUrl.trim();
      if (jiraEmail.trim()) config.email = jiraEmail.trim();
    }
    await api.connectIntegration(provider, config);
    setApiKey("");
    setJiraBaseUrl("");
    setJiraEmail("");
    await refresh();
  }

  async function handleDisconnect(id: string) {
    await api.disconnectIntegration(id);
    await refresh();
  }

  async function handleSyncTickets(syncProvider: "jira" | "linear") {
    if (!syncRepoId) return;
    setSyncing(true);
    setSyncError(null);
    setSyncResult(null);
    try {
      const res = await api.syncTickets({
        repo_id: syncRepoId,
        provider: syncProvider,
        project_key: syncProjectKey.trim() || undefined,
      });
      setSyncResult(res);
    } catch (e) {
      setSyncError(e instanceof Error ? e.message : "Ticket sync failed");
    } finally {
      setSyncing(false);
    }
  }

  const connectedTicketProviders = integrations.filter(
    (i) => i.status === "connected" && (i.provider === "jira" || i.provider === "linear")
  );

  if (enabled === false) return null;

  return (
    <Card className="mt-8 space-y-5">
      <div className="border-b border-[var(--line)] pb-3">
        <div className="flex items-center gap-2">
          <Plug className="h-4 w-4 text-[#014251]" aria-hidden />
          <h2 className="font-semibold text-[var(--foreground)]">Integrations</h2>
        </div>
        <p className="mt-1 text-xs text-[var(--text-dim)]">
          Live ticket sync for Linear and Jira into reconciliation, plus configuration storage for PagerDuty, Datadog, and Opsgenie.
        </p>
      </div>

      {enabled === null ? (
        <div className="space-y-2.5" aria-busy="true">
          <SkeletonBox className="h-10 w-full rounded-xl" />
          <SkeletonBox className="h-10 w-2/3 rounded-xl" />
        </div>
      ) : (
        <>
          {/* Connect/disconnect are require_role(WORKSPACE_ADMIN) on the
              backend (integrations.py) — the list itself isn't, so every
              role can see what's connected, but only a Workspace Admin gets
              the controls that would otherwise 403. */}
          {isWorkspaceAdmin && (
            <div className="flex flex-wrap items-end gap-3">
              <div>
                <label className="block text-xs font-semibold text-[var(--text-dim)]">Provider</label>
                <div className="mt-1.5">
                  <Select
                    aria-label="Integration provider"
                    value={provider}
                    onChange={(e) => setProvider(e.target.value as (typeof KNOWN_PROVIDERS)[number])}
                  >
                    {KNOWN_PROVIDERS.map((p) => (
                      <option key={p} value={p}>{p}</option>
                    ))}
                  </Select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-[var(--text-dim)]">API key / token (optional)</label>
                <Input aria-label="API key / token (optional)" className="mt-1.5" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder="••••••" />
              </div>
              {provider === "jira" && (
                <>
                  <div>
                    <label className="block text-xs font-semibold text-[var(--text-dim)]">Jira Base URL</label>
                    <Input aria-label="Jira Base URL"
                      className="mt-1.5"
                      value={jiraBaseUrl}
                      onChange={(e) => setJiraBaseUrl(e.target.value)}
                      placeholder="https://org.atlassian.net"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[var(--text-dim)]">Atlassian Email (optional)</label>
                    <Input aria-label="Atlassian Email (optional)"
                      className="mt-1.5"
                      value={jiraEmail}
                      onChange={(e) => setJiraEmail(e.target.value)}
                      placeholder="eng@company.com"
                    />
                  </div>
                </>
              )}
              <PrimaryButton onClick={handleConnect}>Connect</PrimaryButton>
            </div>
          )}

          <div className="space-y-2">
            {integrations.length === 0 && <p className="text-sm text-[var(--text-dim)]">No integrations connected yet.</p>}
            {integrations.map((i) => (
              <div key={i.id} className="flex items-center justify-between rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3.5 py-2.5 text-sm">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-[var(--text-muted)]">{i.provider}</span>
                  <Badge tone={i.status === "connected" ? "success" : "default"}>{i.status}</Badge>
                </div>
                {isWorkspaceAdmin && i.status === "connected" && (
                  <SecondaryButton className="px-3 py-1 text-xs" onClick={() => handleDisconnect(i.id)}>Disconnect</SecondaryButton>
                )}
              </div>
            ))}
          </div>

          {isWorkspaceAdmin && connectedTicketProviders.length > 0 && repos.length > 0 && (
            <div className="border-t border-[var(--line)] pt-4 space-y-3">
              <p className="text-xs font-semibold text-[var(--text-dim)]">Sync Tickets into Repository</p>
              <div className="flex flex-wrap items-end gap-3">
                <div>
                  <label className="block text-xs text-[var(--text-dim)]">Repository</label>
                  <div className="mt-1">
                    <Select
                      aria-label="Repository for ticket sync"
                      className="py-1.5 text-sm"
                      value={syncRepoId}
                      onChange={(e) => setSyncRepoId(e.target.value)}
                    >
                      {repos.map((r) => (
                        <option key={r.id} value={r.id}>{r.full_name}</option>
                      ))}
                    </Select>
                  </div>
                </div>
                <div>
                  <label className="block text-xs text-[var(--text-dim)]">Project / Team key (optional)</label>
                  <Input aria-label="Project / Team key (optional)"
                    className="mt-1"
                    value={syncProjectKey}
                    onChange={(e) => setSyncProjectKey(e.target.value)}
                    placeholder="ENG"
                  />
                </div>
                {connectedTicketProviders.map((cp) => (
                  <SecondaryButton
                    key={cp.id}
                    disabled={syncing || !syncRepoId}
                    onClick={() => handleSyncTickets(cp.provider as "jira" | "linear")}
                  >
                    {syncing ? "Syncing…" : `Sync ${cp.provider}`}
                  </SecondaryButton>
                ))}
              </div>
              {syncResult && (
                <p className="text-xs text-emerald-500">
                  Synced {syncResult.provider}: {syncResult.created} created, {syncResult.updated} updated ({syncResult.total} fetched).
                </p>
              )}
              {syncError && <p className="text-xs text-rose-700">{syncError}</p>}
            </div>
          )}
        </>
      )}
    </Card>
  );
}

function SSOConfigSection() {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [config, setConfig] = useState<WorkspaceSSOConfig | null>(null);
  const [issuer, setIssuer] = useState("");
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [scimToken, setScimToken] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api.resolvedFeatureFlags(["workspace_sso"]).then((r) => setEnabled(r.flags.workspace_sso ?? false));
  }, []);

  useEffect(() => {
    if (!enabled) return;
    api.getSSOConfig().then((c) => {
      setConfig(c);
      if (c) {
        setIssuer(c.issuer);
        setClientId(c.client_id);
      }
    });
  }, [enabled]);

  async function handleSave() {
    const updated = await api.upsertSSOConfig({ issuer, client_id: clientId, client_secret: clientSecret, enabled: config?.enabled ?? true });
    setConfig(updated);
    setClientSecret("");
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  }

  async function handleRotateToken() {
    const { scim_token } = await api.rotateSCIMToken();
    setScimToken(scim_token);
    const refreshed = await api.getSSOConfig();
    setConfig(refreshed);
  }

  if (enabled === false) return null;

  return (
    <Card className="mt-8 space-y-5">
      <div className="border-b border-[var(--line)] pb-3">
        <div className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-[#014251]" aria-hidden />
          <h2 className="font-semibold text-[var(--foreground)]">SSO &amp; SCIM</h2>
        </div>
        <p className="mt-1 text-xs text-[var(--text-dim)]">Per-workspace OIDC configuration. Secrets are never returned once stored — only rotatable.</p>
      </div>

      {enabled === null ? (
        <div className="space-y-3" aria-busy="true">
          <SkeletonBox className="h-10 w-full rounded-xl" />
          <SkeletonBox className="h-10 w-full rounded-xl" />
          <SkeletonBox className="h-9 w-24 rounded-full" />
        </div>
      ) : (
        <>
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-[var(--text-dim)]">Issuer URL</label>
              <Input aria-label="Issuer URL" className="mt-1.5 w-full" value={issuer} onChange={(e) => setIssuer(e.target.value)} placeholder="https://your-idp.example.com" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[var(--text-dim)]">Client ID</label>
              <Input aria-label="Client ID" className="mt-1.5 w-full" value={clientId} onChange={(e) => setClientId(e.target.value)} />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[var(--text-dim)]">Client secret {config && "(leave blank to keep current)"}</label>
              <Input type="password" className="mt-1.5 w-full" value={clientSecret} onChange={(e) => setClientSecret(e.target.value)} />
            </div>
            <div className="flex items-center gap-3">
              <PrimaryButton onClick={handleSave} disabled={!issuer.trim() || !clientId.trim() || (!config && !clientSecret.trim())}>Save</PrimaryButton>
              {saved && <span className="text-sm font-medium text-emerald-600">Saved.</span>}
            </div>
          </div>

          {config && (
            <div className="border-t border-[var(--line)] pt-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-[var(--text-muted)]">SCIM provisioning token</p>
                  <p className="text-xs text-[var(--text-dim)]">{config.has_scim_token ? "A token has been generated." : "No token generated yet."}</p>
                </div>
                <SecondaryButton onClick={handleRotateToken}>{config.has_scim_token ? "Rotate token" : "Generate token"}</SecondaryButton>
              </div>
              {scimToken && (
                <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50 p-3 font-mono text-xs text-amber-900">
                  {scimToken} — shown once, copy it now.
                </p>
              )}
            </div>
          )}
        </>
      )}
    </Card>
  );
}

function MCPConfigSection() {
  const [config, setConfig] = useState<MCPConfig | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [rotating, setRotating] = useState(false);

  useEffect(() => {
    api.getMCPConfig().then(setConfig);
  }, []);

  async function handleRotateToken() {
    setRotating(true);
    try {
      const { mcp_token } = await api.rotateMCPToken();
      setToken(mcp_token);
      setConfig(await api.getMCPConfig());
    } finally {
      setRotating(false);
    }
  }

  return (
    <Card className="mt-8 space-y-5">
      <div className="border-b border-[var(--line)] pb-3">
        <div className="flex items-center gap-2">
          <Settings className="h-4 w-4 text-[#014251]" aria-hidden />
          <h2 className="font-semibold text-[var(--foreground)]">MCP Server</h2>
        </div>
        <p className="mt-1 text-xs text-[var(--text-dim)]">
          Connect Claude Desktop, Cursor, or any MCP-compatible client to your Evidence Ledger — query tickets, Confidence Scores, and Repo Chat directly from your AI tool.
        </p>
      </div>

      {config === null ? (
        <div className="space-y-3" aria-busy="true">
          <SkeletonBox className="h-10 w-full rounded-xl" />
          <SkeletonBox className="h-10 w-1/2 rounded-xl" />
        </div>
      ) : (
        <>
          <div>
            <label className="block text-xs font-semibold text-[var(--text-dim)]">Server URL</label>
            <Input aria-label="Server URL" readOnly className="mt-1.5 w-full font-mono text-xs" value={`${API_BASE_URL}/mcp/mcp`} />
          </div>

          <div className="border-t border-[var(--line)] pt-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-[var(--text-muted)]">Workspace token</p>
                <p className="text-xs text-[var(--text-dim)]">{config.has_token ? "A token has been generated." : "No token generated yet."}</p>
              </div>
              <SecondaryButton onClick={handleRotateToken} disabled={rotating}>
                {rotating ? "Rotating…" : config.has_token ? "Rotate token" : "Generate token"}
              </SecondaryButton>
            </div>
            {token && (
              <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50 p-3 font-mono text-xs text-amber-900 break-all">
                {token} — shown once, copy it now. Pass it as the <code>workspace_token</code> argument on every tool
                call.
              </p>
            )}
          </div>
        </>
      )}
    </Card>
  );
}

function DangerZoneSection({ workspaceName }: { workspaceName: string }) {
  const router = useRouter();
  const [confirmText, setConfirmText] = useState("");
  const [password, setPassword] = useState("");
  const [erasing, setErasing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const nameMatches = confirmText.trim() !== "" && confirmText.trim() === workspaceName.trim();

  async function handleErase() {
    if (!nameMatches) return;
    setErasing(true);
    setError(null);
    try {
      await api.eraseWorkspace(confirmText.trim(), password || null);
      clearTokens();
      router.push("/login");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Workspace erasure failed");
      setErasing(false);
    }
  }

  return (
    <Card className="mt-8 space-y-4 border-rose-200 bg-rose-50/70">
      <div className="border-b border-rose-200/80 pb-3">
        <div className="flex items-center gap-2 text-rose-800">
          <ShieldAlert className="h-4 w-4" aria-hidden />
          <h2 className="font-semibold">Danger Zone — Erase Workspace Data</h2>
        </div>
        <p className="mt-1 text-xs text-rose-800/80">
          Permanently deletes repositories, raw diff blobs, commits, evidence items, tickets, reports, SSO/integration secrets,
          and workspace user accounts. This can&apos;t be undone. Only the workspace owner can do this.
        </p>
      </div>
      <div className="grid max-w-md gap-3">
        <Field label={`Type the workspace name (${workspaceName}) to confirm`}>
          <Input value={confirmText} onChange={(e) => setConfirmText(e.target.value)} autoComplete="off" />
        </Field>
        <Field label="Your password">
          <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
        </Field>
        <p className="text-[11px] text-rose-800/80">
          Signed in with GitHub or SSO? Leave the password empty; you need to have signed in within the last 10 minutes.
        </p>
        <SecondaryButton
          disabled={!nameMatches || erasing}
          onClick={handleErase}
          className="w-fit border-rose-300 text-rose-800 hover:bg-rose-100"
        >
          {erasing ? "Erasing Workspace…" : "Permanently Erase Workspace"}
        </SecondaryButton>
      </div>
      {error && <p role="alert" className="text-xs text-rose-700">{error}</p>}
    </Card>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    // Wrapping the control in the label ties them together for screen readers
    // (it was a sibling before, so fields had no accessible name; A22).
    <label className="block">
      <span className="block text-xs font-semibold text-[var(--text-dim)]">{label}</span>
      <div className="mt-1.5">{children}</div>
    </label>
  );
}
