"use client";

import Link from "next/link";
import { AlertTriangle, ArrowUpRight, CheckCircle2, Clock, FileCheck2, ShieldAlert } from "lucide-react";
import type { DeliveryOverview as Overview, OverviewProject, OverviewRisk } from "@/lib/api";
import { Badge, Card } from "@/components/ui";

/**
 * Delivery risk and verification overview (VeriSprint 2.0). Every number is a
 * stored verdict from the API; missing data is shown as missing. Verdict
 * labels are neutral on purpose: a static-only pass is not "production ready".
 */

const SEVERITY_TONE: Record<OverviewRisk["severity"], "danger" | "warning" | "default"> = {
  critical: "danger",
  high: "danger",
  medium: "warning",
  low: "default",
};

export const READINESS_LABEL: Record<OverviewProject["readiness_status"], { label: string; tone: "danger" | "warning" | "default" | "brand" }> = {
  not_ready: { label: "Not ready", tone: "danger" },
  needs_review: { label: "Needs review", tone: "warning" },
  not_audited: { label: "Not audited", tone: "default" },
  ready_static_only: { label: "No blocking findings (static checks only)", tone: "brand" },
  ready_verified: { label: "No blocking findings (static + runtime)", tone: "brand" },
};

const CLAIM_SEGMENTS: Array<{ key: "supported" | "partial" | "not_supported" | "not_scored"; label: string; bar: string }> = [
  { key: "supported", label: "Evidence supports", bar: "bg-[#014251]" },
  { key: "partial", label: "Partly supported", bar: "bg-amber-500" },
  { key: "not_supported", label: "Not supported", bar: "bg-rose-500" },
  { key: "not_scored", label: "Not checked yet", bar: "bg-slate-300" },
];

function when(iso: string | null): string {
  if (!iso) return "Never";
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/**
 * `onSamePageLink` receives risk links that point at this page's own claim
 * list (/dashboard?ticket=… or ?filter=…): a client navigation to the same
 * route doesn't remount the page, so the page applies the filter itself.
 */
export function DeliveryOverviewPanel({
  overview,
  onSamePageLink,
}: {
  overview: Overview;
  onSamePageLink?: (params: URLSearchParams) => void;
}) {
  const { claims, requirements, projects, risks, risk_total, freshness } = overview;
  return (
    <div className="space-y-5">
      <div className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
        <Card className="p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--foreground)]">
              <ShieldAlert className="h-4 w-4 text-[#014251]" aria-hidden />
              Delivery risk
            </h2>
            <Badge tone={risk_total > 0 ? "warning" : "default"}>
              {risk_total} open {risk_total === 1 ? "item" : "items"}
            </Badge>
          </div>
          {risks.length === 0 ? (
            <p className="mt-4 text-sm text-[var(--text-muted)]">
              Nothing in the stored evidence needs attention. This only covers what has been checked; see when each check last ran.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-[var(--line)]" aria-label="Delivery risks">
              {risks.map((r, i) => (
                <li key={`${r.kind}-${r.title}-${i}`}>
                  <Link
                    href={r.href}
                    className="group flex items-start gap-3 py-2.5"
                    onClick={(e) => {
                      if (onSamePageLink && r.href.startsWith("/dashboard?")) {
                        e.preventDefault();
                        window.history.replaceState(null, "", r.href);
                        onSamePageLink(new URLSearchParams(r.href.split("?")[1]));
                      }
                    }}
                  >
                    <Badge tone={SEVERITY_TONE[r.severity]}>{r.severity}</Badge>
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm font-medium text-[var(--foreground)]">{r.title}</span>
                      <span className="block text-xs text-[var(--text-muted)]">{r.detail}</span>
                    </span>
                    <ArrowUpRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--text-dim)] group-hover:text-[var(--foreground)]" aria-hidden />
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {risk_total > risks.length && (
            <p className="mt-2 text-xs text-[var(--text-dim)]">Showing the {risks.length} most severe of {risk_total}.</p>
          )}
        </Card>

        <Card className="p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--foreground)]">
            <CheckCircle2 className="h-4 w-4 text-[#014251]" aria-hidden />
            Claims vs. evidence
          </h2>
          <p className="mt-1 text-xs text-[var(--text-muted)]">
            {claims.claimed === 0
              ? "No ticket is marked done or in review yet."
              : `${claims.claimed} ticket(s) marked done or in review.`}
          </p>
          {claims.claimed > 0 && (
            <div className="mt-3 flex h-2.5 overflow-hidden rounded-full bg-[var(--surface-raised)]" role="img"
              aria-label={CLAIM_SEGMENTS.map((s) => `${s.label}: ${claims[s.key]}`).join(", ")}>
              {CLAIM_SEGMENTS.map((s) =>
                claims[s.key] > 0 ? (
                  <span key={s.key} className={s.bar} style={{ width: `${(claims[s.key] / claims.claimed) * 100}%` }} />
                ) : null,
              )}
            </div>
          )}
          <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
            {CLAIM_SEGMENTS.map((s) => (
              <div key={s.key} className="flex items-center justify-between rounded-lg bg-[var(--surface-raised)] px-2.5 py-1.5">
                <dt className="flex items-center gap-1.5 text-[var(--text-muted)]">
                  <span className={`h-2 w-2 rounded-full ${s.bar}`} aria-hidden />
                  {s.label}
                </dt>
                <dd className="font-mono font-semibold tabular-nums text-[var(--foreground)]">{claims[s.key]}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-3 text-[11px] leading-relaxed text-[var(--text-dim)]">
            A claim counts as supported only when its latest evidence score is 75 or more and no drift flag on it is open.
          </p>
        </Card>
      </div>

      <Card className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--foreground)]">
            <FileCheck2 className="h-4 w-4 text-[#014251]" aria-hidden />
            Requirement audits
          </h2>
          {requirements.total > 0 && (
            <p className="text-xs text-[var(--text-muted)]">
              {requirements.verified} verified · {requirements.partial} partial ·{" "}
              {requirements.contradicted ? `${requirements.contradicted} contradicted · ` : ""}
              {requirements.missing} missing ·{" "}
              {requirements.inconclusive ? `${requirements.inconclusive} inconclusive · ` : ""}
              {requirements.unverifiable} can&apos;t verify · {requirements.pending} not checked, of {requirements.total}
            </p>
          )}
        </div>
        {projects.length === 0 ? (
          <p className="mt-3 text-sm text-[var(--text-muted)]">
            No requirement audit for this repository yet.{" "}
            <Link href="/assurance" className="font-semibold text-[#014251] underline-offset-2 hover:underline">
              Create one from a spec
            </Link>{" "}
            to see per-requirement verdicts here.
          </p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[560px] text-left text-sm">
              <thead>
                <tr className="text-[11px] uppercase tracking-wider text-[var(--text-dim)]">
                  <th className="py-2 pr-3 font-semibold">Project</th>
                  <th className="py-2 pr-3 font-semibold">Verdict</th>
                  <th className="py-2 pr-3 font-semibold">Verified</th>
                  <th className="py-2 pr-3 font-semibold">Critical / high</th>
                  <th className="py-2 font-semibold">Last audit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--line)]">
                {projects.map((p) => {
                  const r = READINESS_LABEL[p.readiness_status];
                  return (
                    <tr key={p.id}>
                      <td className="py-2.5 pr-3">
                        <Link href={`/assurance?project=${p.id}`} className="font-medium text-[var(--foreground)] hover:underline">
                          {p.name}
                        </Link>
                      </td>
                      <td className="py-2.5 pr-3"><Badge tone={r.tone}>{r.label}</Badge></td>
                      <td className="py-2.5 pr-3 font-mono text-xs tabular-nums">
                        {p.coverage_pct === null ? "No requirements" : `${p.requirements.verified}/${p.requirements.total} (${p.coverage_pct}%)`}
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-xs tabular-nums">{p.critical_findings} / {p.high_findings}</td>
                      <td className="py-2.5 text-xs text-[var(--text-muted)]">{when(p.last_audited_at)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--foreground)]">
          <Clock className="h-4 w-4 text-[#014251]" aria-hidden />
          Evidence freshness
        </h2>
        <dl className="mt-3 grid gap-3 text-xs sm:grid-cols-4">
          {(
            [
              ["Latest commit ingested", freshness.last_commit_at],
              ["Latest claim check", freshness.last_claim_check_at],
              ["Latest requirement check", freshness.last_requirement_check_at],
              ["Latest audit", freshness.last_audit_at],
            ] as const
          ).map(([label, at]) => (
            <div key={label}>
              <dt className="text-[var(--text-dim)]">{label}</dt>
              <dd className={`mt-0.5 font-medium ${at ? "text-[var(--foreground)]" : "text-amber-700"}`}>{when(at)}</dd>
            </div>
          ))}
        </dl>
        {overview.open_flags > 0 && (
          <p className="mt-3 flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-600" aria-hidden />
            {overview.open_flags} open drift flag(s) on this repository.
          </p>
        )}
      </Card>
    </div>
  );
}
