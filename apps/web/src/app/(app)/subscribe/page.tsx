"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiErrorDetail, api, type PricingPlan, type Subscription } from "@/lib/api";
import { logout } from "@/lib/auth";
import { MARKETING_URL } from "@/lib/config";
import { PanelGridSkeleton } from "@/components/Skeletons";
import { FadeIn, StaggerGroup, StaggerItem } from "@/components/Reveal";
import { Badge, Card, EmptyState, ErrorState, PrimaryButton, SecondaryButton } from "@/components/ui";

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

/**
 * The hard stop a trial-expired (or never-subscribed) workspace lands on —
 * apps/lib/api.ts's apiFetch redirects here globally on any 402 from a
 * gated endpoint (see app/billing_access.py). Deliberately has no sidebar
 * (see AppShell.tsx's HIDDEN_PREFIXES) — this is meant to read as a real
 * wall, not a page you can navigate around.
 */
export default function SubscribePage() {
  const router = useRouter();
  const [sub, setSub] = useState<Subscription | null>(null);
  const [plans, setPlans] = useState<PricingPlan[]>([]);
  const [plansLoading, setPlansLoading] = useState(true);
  const [plansError, setPlansError] = useState<string | null>(null);
  const [provider, setProvider] = useState<"stripe" | "paystack">("stripe");
  const [busyTier, setBusyTier] = useState<string | null>(null);
  const [loggingOut, setLoggingOut] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPlans = useCallback(() => {
    setPlansLoading(true);
    setPlansError(null);
    api
      .listPricingPlans()
      .then(setPlans)
      .catch(() => setPlansError("Couldn't load subscription plans from the API."))
      .finally(() => setPlansLoading(false));
  }, []);

  useEffect(() => {
    api.getSubscription().then(setSub).catch(() => {});
    queueMicrotask(loadPlans);
  }, [loadPlans]);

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
    setError(null);
    setBusyTier(tier);
    try {
      const { checkout_url } = await api.createCheckout({
        plan_tier: tier,
        provider,
        success_url: `${window.location.origin}/dashboard`,
        cancel_url: `${window.location.origin}/subscribe`,
      });
      window.location.assign(checkout_url);
    } catch (e) {
      setError(apiErrorDetail(e, "Couldn't start checkout — try again in a moment."));
      setBusyTier(null);
    }
  }

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } finally {
      router.push("/login");
    }
  }

  const trialEnded = sub && !sub.has_active_access;

  return (
    <div className="min-h-screen bg-sky-gradient">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-5">
        <a href={MARKETING_URL} className="inline-flex items-center gap-2.5 text-lg font-bold tracking-tight text-[var(--foreground)]">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--line)] bg-white shadow-xs">
            <Image src="/verisprint-color-logo.svg" alt="VeriSprint logo" width={24} height={22} className="h-5 w-auto" />
          </span>
          <span>VeriSprint</span>
        </a>

        <div className="flex items-center gap-3">
          {sub?.has_active_access && (
            <Link
              href="/dashboard"
              className="rounded-full border border-[var(--line-strong)] bg-white/90 px-4 py-1.5 text-xs font-semibold text-[var(--foreground)] shadow-xs transition-colors hover:bg-white"
            >
              Back to dashboard
            </Link>
          )}
          <a
            href={MARKETING_URL}
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line-strong)] bg-white/90 px-4 py-1.5 text-xs font-semibold text-[var(--text-muted)] shadow-xs transition-colors hover:bg-white hover:text-[var(--foreground)]"
          >
            <span aria-hidden="true">←</span>
            <span>Back to home</span>
          </a>
        </div>
      </header>

      <div className="mx-auto flex max-w-5xl flex-col items-center px-6 py-10 sm:py-14">
        {sub?.has_active_access && (
          <div className="mb-8 flex w-full flex-col items-start justify-between gap-4 rounded-2xl border border-emerald-200 bg-emerald-50/90 px-5 py-4 text-left shadow-xs sm:flex-row sm:items-center">
            <div>
              <p className="text-sm font-semibold text-emerald-950">Your workspace access is active</p>
              <p className="mt-0.5 text-xs text-emerald-800">
                {sub.plan_tier === "free" && sub.trial_ends_at
                  ? `Your free trial is active until ${new Date(sub.trial_ends_at).toLocaleDateString()}. You can jump straight into your dashboard now or upgrade anytime below.`
                  : "Your subscription is active. You have full access to your VeriSprint dashboard."}
              </p>
            </div>
            <Link
              href="/dashboard"
              className="inline-flex shrink-0 items-center justify-center rounded-full bg-[#014251] px-5 py-2 text-sm font-semibold text-white shadow-xs transition-all hover:-translate-y-0.5 hover:bg-[#025b6f]"
            >
              Go to dashboard →
            </Link>
          </div>
        )}

        <FadeIn className="flex flex-col items-center text-center">
          <span className="inline-flex h-12 w-12 items-center justify-center rounded-xl border border-[var(--line)] bg-white shadow-xs">
            <Image src="/verisprint-color-logo.svg" alt="VeriSprint logo" width={30} height={28} className="h-7 w-auto" />
          </span>

          <h1 className="mt-5 text-3xl font-bold tracking-tight text-[var(--foreground)] sm:text-4xl">
            {trialEnded
              ? "Your free trial has ended"
              : sub?.has_active_access
                ? "Manage your VeriSprint plan"
                : "Choose a plan to continue"}
          </h1>
          <p className="mx-auto mt-3 max-w-lg text-sm leading-relaxed text-[var(--text-muted)] sm:text-base">
            {trialEnded
              ? "Every real feature you connected a repo for is still here — pick a plan below to pick up right where you left off."
              : sub?.has_active_access
                ? "Your workspace is active — upgrade below whenever you are ready, or head back to your dashboard."
                : "Subscribe any time from here or from Settings → Plan & Billing."}
          </p>

          <div className="mt-6 inline-flex rounded-full border border-[var(--line-strong)] bg-white p-1 shadow-xs">
            <button
              type="button"
              onClick={() => setProvider("stripe")}
              className={`rounded-full px-4 py-1.5 text-xs font-semibold transition-all cursor-pointer ${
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
              className={`rounded-full px-4 py-1.5 text-xs font-semibold transition-all cursor-pointer ${
                provider === "paystack"
                  ? "bg-[#014251] text-white shadow-xs"
                  : "text-[var(--text-muted)] hover:text-[var(--foreground)]"
              }`}
            >
              Paystack
            </button>
          </div>
        </FadeIn>

        {plansLoading ? (
          <div className="mt-8 w-full">
            <PanelGridSkeleton count={3} />
          </div>
        ) : plansError ? (
          <div className="mt-8 w-full max-w-2xl">
            <ErrorState title="Couldn't load plans" message={plansError} onRetry={loadPlans} />
          </div>
        ) : orderedPlans.length > 0 ? (
          <StaggerGroup
            className={`mt-8 grid w-full gap-5 ${
              orderedPlans.length >= 3 ? "sm:grid-cols-2 lg:grid-cols-3" : "max-w-3xl sm:grid-cols-2"
            }`}
          >
            {orderedPlans.map((p) => {
              const tierKey = p.tier.toLowerCase();
              const isPopular = tierKey === "growth";
              const highlights = TIER_HIGHLIGHTS[tierKey] ?? [];
              return (
                <StaggerItem key={p.tier}>
                  <Card
                    className={`flex h-full flex-col justify-between ${
                      isPopular ? "border-[#014251]/40 ring-1 ring-[#014251]/15" : ""
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <p className="font-semibold text-[var(--foreground)]">{p.name || TIER_LABEL[tierKey] || p.tier}</p>
                        {isPopular && <Badge tone="brand">Most popular</Badge>}
                      </div>
                      <p className="mt-3 text-3xl font-bold tracking-tight text-[var(--foreground)]">
                        ${p.price_usd}
                        <span className="ml-1 text-sm font-normal text-[var(--text-dim)]">/{p.billing_interval}</span>
                      </p>
                      {highlights.length > 0 && (
                        <ul className="mt-4 space-y-2 border-t border-[var(--line)] pt-4 text-xs text-[var(--text-muted)]">
                          {highlights.map((item) => (
                            <li key={item} className="flex items-start gap-2">
                              <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[#014251]" aria-hidden />
                              <span>{item}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                    <PrimaryButton
                      className="mt-6 w-full justify-center"
                      onClick={() => subscribe(p.tier)}
                      disabled={busyTier === p.tier}
                    >
                      {busyTier === p.tier ? "Redirecting…" : `Subscribe to ${p.name || TIER_LABEL[tierKey] || p.tier}`}
                    </PrimaryButton>
                  </Card>
                </StaggerItem>
              );
            })}
          </StaggerGroup>
        ) : (
          <div className="mt-8 w-full max-w-2xl">
            <EmptyState
              title="Online checkout isn't open yet"
              body="Email hello@verisprint.dev and we'll set up your plan directly."
            />
          </div>
        )}

        {error && (
          <div className="mt-5 w-full max-w-2xl">
            <ErrorState title="Checkout could not start" message={error} />
          </div>
        )}

        <div className="mt-10 flex flex-wrap items-center justify-center gap-3 text-sm">
          {sub && (
            <Badge tone={sub.has_active_access ? "success" : "warning"}>
              {sub.has_active_access ? "Access active" : "Access paused"}
            </Badge>
          )}
          <SecondaryButton onClick={handleLogout} disabled={loggingOut}>
            {loggingOut ? "Logging out…" : "Log out"}
          </SecondaryButton>
        </div>
      </div>
    </div>
  );
}
