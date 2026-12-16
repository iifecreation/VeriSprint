"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { API_BASE_URL, CONTACT_EMAIL, LOGIN_URL } from "@/lib/config";

interface PublicPlan {
  id: string;
  tier: string;
  name: string;
  price_usd: number;
  billing_interval: string;
  is_active: boolean;
  has_stripe_price: boolean;
  has_paystack_plan: boolean;
}

export function LivePricingSection() {
  const [plans, setPlans] = useState<PublicPlan[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "unavailable">("loading");

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE_URL}/pricing-plans`)
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error("unavailable"))))
      .then((data: PublicPlan[]) => {
        if (!active) return;
        const purchasable = (Array.isArray(data) ? data : []).filter(
          (p) => p.is_active && p.price_usd > 0 && (p.has_stripe_price || p.has_paystack_plan),
        );
        setPlans(purchasable);
        setState("ready");
      })
      .catch(() => {
        if (active) setState("unavailable");
      });
    return () => {
      active = false;
    };
  }, []);

  if (state === "loading") {
    return (
      <div className="rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)] p-8">
        <p className="text-sm text-[var(--vs-text-secondary)]">Checking published billing catalog…</p>
      </div>
    );
  }

  if (state === "unavailable" || plans.length === 0) {
    return (
      <div className="rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)] p-8 sm:p-10">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--vs-warning)]">
          Self-serve checkout paused — quote-only pilot
        </p>
        <h2 className="mt-2 font-heading text-2xl font-bold text-[var(--vs-ink)]">
          Online checkout isn&apos;t open yet.
        </h2>
        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-[var(--vs-text-secondary)]">
          Self-serve payment processing is intentionally on hold while VeriSprint completes pilot validation. We do not
          publish placeholder prices or unverified checkout links. Request a scoped audit quote to confirm timeline,
          repository scope, and deliverables directly.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            href="/demo"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--vs-radius-control)] bg-[var(--vs-primary)] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[var(--vs-primary-hover)]"
          >
            <span>Request a scoped quote</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
          <a
            href={`mailto:${CONTACT_EMAIL}`}
            className="inline-flex min-h-[44px] items-center rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-canvas)] px-5 py-2.5 text-sm font-semibold text-[var(--vs-ink)]"
          >
            Email {CONTACT_EMAIL}
          </a>
        </div>
      </div>
    );
  }

  return (
    <div className="grid gap-6 md:grid-cols-3">
      {plans.map((plan) => (
        <div
          key={plan.id}
          className="flex flex-col justify-between rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)] p-7"
        >
          <div>
            <p className="text-sm font-semibold uppercase tracking-wider text-[var(--vs-primary)]">{plan.name}</p>
            <p className="mt-3 font-heading text-4xl font-bold text-[var(--vs-ink)] font-tabular">
              ${plan.price_usd}
              <span className="ml-1 text-sm font-normal text-[var(--vs-text-secondary)]">/{plan.billing_interval}</span>
            </p>
            <p className="mt-3 text-xs text-[var(--vs-text-secondary)]">
              Live catalog price from billing API. Checkout completes inside your authenticated workspace.
            </p>
          </div>
          <a
            href={LOGIN_URL}
            className="mt-6 inline-flex min-h-[44px] items-center justify-center rounded-[var(--vs-radius-control)] bg-[var(--vs-primary)] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[var(--vs-primary-hover)]"
          >
            Sign in to subscribe
          </a>
        </div>
      ))}
    </div>
  );
}
