"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Calendar, CheckCircle2, CreditCard, DollarSign, ExternalLink, Lock, RefreshCw, ShieldCheck, Sparkles } from "lucide-react";
import { api, type PricingPlan, type Subscription } from "@/lib/api";
import { useAccessTokenClaims, isWorkspaceAdminRole } from "@/lib/auth";
import { PanelGridSkeleton, StatGridSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  MetricBar,
  PageContainer,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  StatCard,
} from "@/components/ui";

const TIER_LABEL: Record<string, string> = {
  free: "Free",
  team: "Team",
  growth: "Growth",
  agency: "Agency",
  enterprise: "Enterprise",
};

const TIER_HIGHLIGHTS: Record<string, string[]> = {
  team: ["All your connected repos", "Evidence Ledger & Confidence Scores", "Auto-drafted standups & drift alerts"],
  growth: ["Unlimited repos & GitHub orgs", "Risk Radar, PR AutoRoute & Value Stream", "DORA benchmarks & cost capitalization"],
  agency: ["Client Proof-of-Work Portals", "White-label branding & custom reports", "Multi-tenant client delivery views"],
};

const STATUS_TONE: Record<string, "success" | "brand" | "warning" | "danger" | "default"> = {
  active: "success",
  trialing: "brand",
  past_due: "warning",
  canceled: "danger",
};

/**
 * Workspace Admin Billing Console — inspect current workspace subscription,
 * active access / trial window, payment provider, Stripe portal, and plan upgrades.
 */
export default function BillingPage() {
  const claims = useAccessTokenClaims();
  const isWorkspaceAdmin = isWorkspaceAdminRole(claims?.role);
  const [sub, setSub] = useState<Subscription | null>(null);
  const [plans, setPlans] = useState<PricingPlan[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [provider, setProvider] = useState<"stripe" | "paystack">("stripe");
  const [busyTier, setBusyTier] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadBilling = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([api.getSubscription(), api.listPricingPlans()])
      .then(([subscription, pricing]) => {
        setSub(subscription);
        setPlans(pricing);
        if (subscription.payment_provider === "paystack" || subscription.payment_provider === "stripe") {
          setProvider(subscription.payment_provider);
        }
      })
      .catch(() => setError("Couldn't load your workspace subscription and billing catalog."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    queueMicrotask(loadBilling);
  }, [loadBilling]);

  // Only offer plans that can actually be bought with the selected
  // provider — an active plan with no Stripe/Paystack product behind it
  // would just fail at checkout.
  const orderedPlans = useMemo(
    () =>
      [...plans]
        .filter((p) => p.is_active && p.price_usd > 0 && (provider === "stripe" ? p.has_stripe_price : p.has_paystack_plan))
        .sort((a, b) => a.price_usd - b.price_usd),
    [plans, provider],
  );

  async function subscribe(tier: string) {
    setActionError(null);
    setBusyTier(tier);
    try {
      const { checkout_url } = await api.createCheckout({
        plan_tier: tier,
        provider,
        success_url: `${window.location.origin}/billing`,
        cancel_url: `${window.location.origin}/billing`,
      });
      window.location.assign(checkout_url);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Couldn't start checkout — try again in a moment.");
      setBusyTier(null);
    }
  }

  async function openPortal() {
    setActionError(null);
    try {
      const { portal_url } = await api.createBillingPortal(`${window.location.origin}/billing`);
      window.location.assign(portal_url);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Couldn't open the billing portal.");
    }
  }

  if (claims && !isWorkspaceAdmin) {
    return (
      <PageContainer>
        <PageHeader
          eyebrow="Workspace Administration"
          icon={<CreditCard className="h-5 w-5" aria-hidden />}
          title="Billing & Subscription"
          subtitle="Manage your workspace plan, active trial window, payment provider, and invoices."
        />
        <div className="mt-8">
          <EmptyState
            icon={<Lock className="h-5 w-5" aria-hidden />}
            title="Workspace Admin role required"
            body="Only a Workspace Admin can inspect billing details or manage plans for this workspace."
          />
        </div>
      </PageContainer>
    );
  }

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Workspace Administration"
        icon={<CreditCard className="h-5 w-5" aria-hidden />}
        title="Billing & Subscription"
        subtitle="Inspect your active VeriSprint subscription, trial or renewal schedule, and upgrade plans anytime."
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <SecondaryButton onClick={loadBilling} disabled={loading} className="text-xs">
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden />
              Refresh
            </SecondaryButton>
            {sub && sub.plan_tier !== "free" && sub.payment_provider === "stripe" && (
              <PrimaryButton onClick={openPortal} className="text-xs">
                <span>Stripe Billing Portal</span>
                <ExternalLink className="h-3.5 w-3.5" aria-hidden />
              </PrimaryButton>
            )}
          </div>
        }
      />

      {error && (
        <div className="mt-8">
          <ErrorState title="Couldn't load billing details" message={error} onRetry={loadBilling} />
        </div>
      )}

      {loading && !sub && !error && (
        <div className="mt-8 space-y-6">
          <StatGridSkeleton count={4} />
          <PanelGridSkeleton count={3} />
        </div>
      )}

      {sub && (
        <div className="mt-8 space-y-8">
          {sub.billing_grace_ends_at && (
            <div role="alert" className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-950">
              {sub.has_active_access
                ? `Your last payment failed. Access continues until ${new Date(sub.billing_grace_ends_at).toLocaleString()} while the card is retried. Update your payment method to avoid interruption.`
                : "Your last payment failed and the grace period has ended. Update your payment method to restore access."}
            </div>
          )}
          <StaggerGroup className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StaggerItem>
              <StatCard
                label="Current plan"
                value={TIER_LABEL[sub.plan_tier] ?? sub.plan_tier}
                accent
                icon={<Sparkles className="h-4 w-4" aria-hidden />}
                badge={
                  <Badge tone={sub.has_active_access ? "success" : "danger"}>
                    {sub.has_active_access ? "Access active" : "Access paused"}
                  </Badge>
                }
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                label="Subscription status"
                value={sub.status.replace("_", " ")}
                icon={<ShieldCheck className="h-4 w-4" aria-hidden />}
                badge={<Badge tone={STATUS_TONE[sub.status] ?? "default"}>{sub.payment_provider ?? "stripe"}</Badge>}
                hint="As last reported by the payment provider"
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                label="Monthly recurring"
                value={`$${sub.mrr.toLocaleString()}`}
                icon={<DollarSign className="h-4 w-4" aria-hidden />}
                hint="Current workspace MRR"
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                label={sub.trial_ends_at && sub.plan_tier === "free" ? "Trial ends" : "Last renewed"}
                value={
                  sub.trial_ends_at && sub.plan_tier === "free"
                    ? new Date(sub.trial_ends_at).toLocaleDateString()
                    : sub.renewed_at
                      ? new Date(sub.renewed_at).toLocaleDateString()
                      : "—"
                }
                icon={<Calendar className="h-4 w-4" aria-hidden />}
                hint={`Created ${new Date(sub.created_at).toLocaleDateString()}`}
              />
            </StaggerItem>
          </StaggerGroup>

          <Card>
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--line)] pb-4">
              <div>
                <h2 className="font-semibold text-[var(--foreground)]">Subscription Record</h2>
                <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                  Canonical billing record bound to this workspace.
                </p>
              </div>
              <Badge tone={sub.has_active_access ? "success" : "warning"}>
                <CheckCircle2 className="h-3 w-3" aria-hidden />
                {sub.has_active_access ? "Active Entitlement" : "Requires Plan"}
              </Badge>
            </div>
            {sub.plan_tier === "free" && sub.trial_ends_at && (
              <div className="mt-4 rounded-xl border border-[#cde0e4] bg-[#eef5f6]/55 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-[#014251]">Free Trial Window</span>
                  <span className="font-mono font-semibold text-[#014251]">
                    Ends {new Date(sub.trial_ends_at).toLocaleString()}
                  </span>
                </div>
                <div className="mt-2">
                  <MetricBar value={sub.has_active_access ? 75 : 100} tone={sub.has_active_access ? "brand" : "danger"} />
                </div>
              </div>
            )}
            <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3.5">
                <dt className="font-mono text-[11px] uppercase tracking-wider text-[var(--text-dim)]">Subscription ID</dt>
                <dd className="mt-1 truncate font-mono text-xs font-semibold text-[var(--foreground)]">{sub.id}</dd>
              </div>
              <div className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3.5">
                <dt className="font-mono text-[11px] uppercase tracking-wider text-[var(--text-dim)]">Workspace ID</dt>
                <dd className="mt-1 truncate font-mono text-xs font-semibold text-[var(--foreground)]">{sub.workspace_id}</dd>
              </div>
              <div className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3.5">
                <dt className="font-mono text-[11px] uppercase tracking-wider text-[var(--text-dim)]">Payment Provider</dt>
                <dd className="mt-1 font-mono text-xs font-semibold uppercase text-[var(--foreground)]">
                  {sub.payment_provider ?? "stripe"}
                </dd>
              </div>
            </dl>
          </Card>

          <Card>
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--line)] pb-4">
              <div>
                <h2 className="font-semibold text-[var(--foreground)]">Available Plans</h2>
                <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                  Choose a billing gateway and upgrade or switch tiers directly.
                </p>
              </div>
              <div className="inline-flex rounded-xl border border-[var(--line-strong)] bg-[#fafbfd] p-1">
                <button
                  type="button"
                  onClick={() => setProvider("stripe")}
                  className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-all cursor-pointer ${
                    provider === "stripe"
                      ? "bg-[#014251] text-white shadow-xs"
                      : "text-[var(--text-muted)] hover:text-[var(--foreground)]"
                  }`}
                >
                  Card (Stripe)
                </button>
                <button
                  type="button"
                  onClick={() => setProvider("paystack")}
                  className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-all cursor-pointer ${
                    provider === "paystack"
                      ? "bg-[#014251] text-white shadow-xs"
                      : "text-[var(--text-muted)] hover:text-[var(--foreground)]"
                  }`}
                >
                  Paystack
                </button>
              </div>
            </div>

            {actionError && (
              <div className="mt-4">
                <ErrorState title="Checkout could not start" message={actionError} />
              </div>
            )}

            {orderedPlans.length === 0 ? (
              <div className="mt-5">
                <EmptyState
                  title="Online checkout isn't open yet"
                  body="Email hello@verisprint.dev and we'll set up your plan directly."
                />
              </div>
            ) : (
              <div className="mt-5 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
                {orderedPlans.map((p) => {
                  const tierKey = p.tier.toLowerCase();
                  const isCurrent = sub.plan_tier.toLowerCase() === tierKey;
                  const highlights = TIER_HIGHLIGHTS[tierKey] ?? [];
                  return (
                    <div
                      key={p.tier}
                      className={`flex flex-col justify-between rounded-2xl border p-5 transition-colors ${
                        isCurrent
                          ? "border-[#014251] bg-gradient-to-br from-white to-[#eef5f6]"
                          : "border-[var(--line)] bg-[#fafbfd]"
                      }`}
                    >
                      <div>
                        <div className="flex items-center justify-between gap-2">
                          <p className="font-semibold text-[var(--foreground)]">{p.name || TIER_LABEL[tierKey] || p.tier}</p>
                          {isCurrent && <Badge tone="brand">Current plan</Badge>}
                        </div>
                        <p className="mt-3 text-3xl font-bold tabular-nums tracking-tight text-[var(--foreground)]">
                          ${p.price_usd}
                          <span className="ml-1 text-sm font-normal text-[var(--text-dim)]">/{p.billing_interval}</span>
                        </p>
                        {highlights.length > 0 && (
                          <ul className="mt-4 space-y-2 border-t border-[var(--line)] pt-4 text-xs text-[var(--text-muted)]">
                            {highlights.map((item) => (
                              <li key={item} className="flex items-start gap-2">
                                <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#014251]" aria-hidden />
                                <span>{item}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                      <div className="mt-6">
                        {isCurrent ? (
                          <SecondaryButton disabled className="w-full">
                            Active plan
                          </SecondaryButton>
                        ) : (
                          <PrimaryButton
                            className="w-full"
                            onClick={() => subscribe(p.tier)}
                            disabled={busyTier === p.tier}
                          >
                            {busyTier === p.tier ? "Redirecting…" : `Upgrade to ${p.name || TIER_LABEL[tierKey] || p.tier}`}
                          </PrimaryButton>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>
      )}
    </PageContainer>
  );
}
