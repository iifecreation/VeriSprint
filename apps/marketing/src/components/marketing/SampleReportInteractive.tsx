"use client";

import { useState } from "react";
import { VerdictBadge, type VerdictStatus } from "./VerdictBadge";

interface SpecimenItem {
  id: string;
  requirement: string;
  claim: string;
  status: VerdictStatus;
  file: string;
  observation: string;
  gap: string;
}

const SPECIMEN_ITEMS: SpecimenItem[] = [
  {
    id: "REQ-01",
    requirement: "Expired coupon codes are rejected at checkout with an error",
    claim: "Contractor marked milestone ticket SHOP-14 as Done",
    status: "contradicted",
    file: "shop/checkout/coupons.py:12",
    observation: "Logic exists, but `if not config.COUPONS_ENABLED: return` defaults to false in every environment.",
    gap: "Feature is unreachable in production config; tests forced flag on locally.",
  },
  {
    id: "REQ-02",
    requirement: "Driver PIN login hashes PINs with bcrypt and locks after 5 failures",
    claim: "PR #88 adds PIN authentication and 15-minute lockout",
    status: "verified",
    file: "app/auth/pin.py:18-39",
    observation: "bcrypt hash comparison, 5-attempt lockout timestamp, and non-tautological unit tests found in diff.",
    gap: "Static diff verified only — runtime staging test not executed; flagged for human review (security-critical).",
  },
  {
    id: "REQ-03",
    requirement: "Editors receive 403 when attempting to delete a page",
    claim: "Role policy tests added in PagePolicyTest.php",
    status: "partial",
    file: "tests/Feature/PagePolicyTest.php:4-9",
    observation: "Policy predicate exists, but test mocks `delete` and asserts the mocked return value.",
    gap: "Replace mocked-subject test with a real HTTP authorization test.",
  },
  {
    id: "REQ-04",
    requirement: "Stripe webhook signature verification on billing events",
    claim: "Billing webhook handler deployed",
    status: "blocked",
    file: "staging://billing/webhooks",
    observation: "Runtime sandbox verification blocked — no Stripe test webhook secret configured.",
    gap: "Provide sandbox credentials in isolated staging before release sign-off.",
  },
];

const FILTERS: Array<{ id: "all" | VerdictStatus; label: string }> = [
  { id: "all", label: "All (4)" },
  { id: "verified", label: "Verified (1)" },
  { id: "partial", label: "Partial (1)" },
  { id: "contradicted", label: "Contradicted (1)" },
  { id: "blocked", label: "Blocked (1)" },
];

export function SampleReportInteractive() {
  const [filter, setFilter] = useState<"all" | VerdictStatus>("all");
  const visible = filter === "all" ? SPECIMEN_ITEMS : SPECIMEN_ITEMS.filter((i) => i.status === filter);

  return (
    <div className="space-y-6">
      <div className="rounded-[var(--vs-radius-panel)] bg-[var(--vs-dark)] p-6 text-[var(--vs-dark-ink)] sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--dark-line)] pb-5">
          <div>
            <span className="inline-block rounded-full bg-[var(--vs-accent)] px-3 py-1 text-xs font-bold text-[var(--vs-ink)]">
              Illustrative example — not a live customer report
            </span>
            <h2 className="mt-3 font-heading text-2xl font-bold text-white">
              Fictional Project: Northwind Commerce Milestone 2
            </h2>
            <p className="mt-1 text-xs text-[var(--vs-dark-muted)]">
              Scope: 4 agreed requirements · Static diff inspection · Runtime staging: blocked (no credentials)
            </p>
          </div>
          <div className="rounded-xl border border-[var(--dark-line)] bg-[var(--vs-dark-surface)] px-4 py-3 text-right">
            <p className="text-xs text-[var(--vs-dark-muted)]">Human sign-off</p>
            <p className="mt-0.5 text-sm font-bold text-[var(--vs-accent)]">Pending reviewer decision</p>
          </div>
        </div>

        {/* Scope coverage denominator */}
        <dl className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-6">
          {[
            { label: "Discovered", value: "4" },
            { label: "Attempted", value: "4" },
            { label: "Verified", value: "1" },
            { label: "Partial", value: "1" },
            { label: "Contradicted", value: "1" },
            { label: "Blocked", value: "1" },
          ].map((m) => (
            <div key={m.label} className="rounded-xl border border-[var(--dark-line)] bg-[var(--vs-dark-surface)] p-3">
              <dt className="text-xs text-[var(--vs-dark-muted)]">{m.label}</dt>
              <dd className="mt-1 font-heading text-xl font-bold text-white font-tabular">{m.value}</dd>
            </div>
          ))}
        </dl>
      </div>

      {/* Filter buttons */}
      <div className="flex flex-wrap gap-2" role="group" aria-label="Filter example findings by verdict">
        {FILTERS.map((f) => (
          <button
            key={f.id}
            type="button"
            aria-pressed={filter === f.id}
            onClick={() => setFilter(f.id)}
            className={`min-h-[40px] rounded-full border px-4 py-1.5 text-xs font-semibold transition-colors ${
              filter === f.id
                ? "border-[var(--vs-primary)] bg-[var(--vs-primary)] text-white"
                : "border-[var(--vs-border)] bg-[var(--vs-surface)] text-[var(--vs-ink)] hover:bg-[var(--background-alt)]"
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      {/* Evidence items */}
      <div className="space-y-4">
        {visible.map((item) => (
          <article
            key={item.id}
            className="rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)] p-6"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-mono text-xs font-semibold text-[var(--vs-primary)]">{item.id}</p>
                <h3 className="mt-1 font-heading text-lg font-bold text-[var(--vs-ink)]">{item.requirement}</h3>
                <p className="mt-1 text-xs text-[var(--vs-text-secondary)]">Claim: {item.claim}</p>
              </div>
              <VerdictBadge status={item.status} />
            </div>
            <div className="mt-4 grid gap-3 border-t border-[var(--vs-border)] pt-4 sm:grid-cols-2">
              <div className="min-w-0">
                <p className="text-xs font-semibold uppercase tracking-wider text-[var(--vs-text-secondary)]">
                  Observed evidence (<code className="break-all font-mono">{item.file}</code>)
                </p>
                <p className="mt-1 break-words text-sm leading-relaxed text-[var(--vs-ink)]">{item.observation}</p>
              </div>
              <div className="min-w-0">
                <p className="text-xs font-semibold uppercase tracking-wider text-[var(--vs-text-secondary)]">
                  Gap / Limitation
                </p>
                <p className="mt-1 break-words text-sm leading-relaxed text-[var(--vs-text-secondary)]">{item.gap}</p>
              </div>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
