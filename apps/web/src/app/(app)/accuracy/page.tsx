"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, ListChecks, Target, TrendingDown, TrendingUp } from "lucide-react";
import { api, type CalibrationMonth } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { TableSkeleton } from "@/components/Skeletons";
import { FadeIn } from "@/components/Reveal";
import { Badge, ConnectRepoPrompt, DataTableWrapper, EmptyState, ErrorState, MetricBar, PageContainer, PageHeader, StatCard } from "@/components/ui";

function monthLabel(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString(undefined, { month: "long", year: "numeric", timeZone: "UTC" });
}

/**
 * Calibration — how often claimed progress in this repository held up
 * against the evidence, month by month. Workspace-level only: VeriSprint 2.0
 * rules out ranking individuals, so nothing here names a person.
 */
export default function CalibrationPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [months, setMonths] = useState<CalibrationMonth[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!repoId) return;
    setLoading(true);
    setError(null);
    api
      .getCalibration(repoId)
      .then(setMonths)
      .catch(() => setError("Couldn't load calibration from the API."))
      .finally(() => setLoading(false));
  }, [repoId]);

  useEffect(() => {
    if (!repoId) return;
    queueMicrotask(() => {
      load();
    });
  }, [repoId, load]);

  const latest = months.at(-1);
  const previous = months.length > 1 ? months.at(-2) : undefined;
  const change = latest && previous ? Math.round((latest.supported_pct - previous.supported_pct) * 10) / 10 : null;

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Calibration"
        icon={<Target className="h-5 w-5" aria-hidden />}
        title="Claim calibration"
        subtitle="How often work marked as progressed in this repository was backed by evidence, month by month. For calibrating plans and the engine, never for judging people."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      {!repoId && !loading && !error && (
        <div className="mt-8">
          <ConnectRepoPrompt context="claim calibration" />
        </div>
      )}

      {loading && (
        <div className="mt-8">
          <TableSkeleton rows={5} />
        </div>
      )}

      {!loading && error && (
        <div className="mt-8">
          <ErrorState title="Couldn't load calibration" message={error} onRetry={load} />
        </div>
      )}

      {!loading && !error && months.length === 0 && repoId && (
        <div className="mt-8">
          <EmptyState
            icon={<Target className="h-5 w-5" aria-hidden />}
            title="No calibration history yet"
            body="This fills in once tickets in this repository have had their evidence checked."
          />
        </div>
      )}

      {!loading && !error && latest && (
        <FadeIn className="mt-8 space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <StatCard
              label={`Claims supported · ${monthLabel(latest.month)}`}
              value={`${latest.supported_pct}%`}
              progress={latest.supported_pct}
              icon={<Target className="h-4 w-4" aria-hidden />}
              hint={`${latest.tickets_supported} of ${latest.tickets_checked} checked ticket(s)`}
            />
            <StatCard
              label="Change from previous month"
              value={change === null ? "—" : `${change > 0 ? "+" : ""}${change} pts`}
              icon={change !== null && change < 0 ? <TrendingDown className="h-4 w-4" aria-hidden /> : <TrendingUp className="h-4 w-4" aria-hidden />}
              hint={previous ? `${monthLabel(previous.month)}: ${previous.supported_pct}%` : "Needs at least two months of checks"}
            />
            <StatCard
              label={`Open drift flags · ${monthLabel(latest.month)}`}
              value={latest.tickets_with_open_flags}
              accent={latest.tickets_with_open_flags > 0}
              icon={<AlertTriangle className="h-4 w-4" aria-hidden />}
              hint="Checked tickets whose scope or claim is still in question"
            />
          </div>

          <DataTableWrapper label="Monthly claim calibration">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--line)] text-left font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                  <th className="px-5 py-3.5">Month</th>
                  <th className="px-5 py-3.5">Tickets checked</th>
                  <th className="px-5 py-3.5">Open flags</th>
                  <th className="px-5 py-3.5">Avg. evidence score</th>
                  <th className="px-5 py-3.5">Claims supported</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--line)]">
                {[...months].reverse().map((m) => (
                  <tr key={m.month} className="transition-colors hover:bg-[#fafbfd]">
                    <td className="px-5 py-3.5 text-xs font-medium text-[var(--foreground)]">{monthLabel(m.month)}</td>
                    <td className="px-5 py-3.5 tabular-nums text-[var(--text-muted)]">{m.tickets_checked}</td>
                    <td className="px-5 py-3.5 tabular-nums">
                      {m.tickets_with_open_flags > 0 ? (
                        <Badge tone="warning">{m.tickets_with_open_flags}</Badge>
                      ) : (
                        <span className="text-[var(--text-dim)]">0</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 tabular-nums text-[var(--text-muted)]">{m.avg_confidence_score}</td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-3">
                        <div className="w-20">
                          <MetricBar value={m.supported_pct} tone="brand" />
                        </div>
                        <span className="font-mono text-xs font-bold tabular-nums text-[var(--foreground)]">
                          {m.supported_pct}% <span className="font-normal text-[var(--text-dim)]">({m.tickets_supported}/{m.tickets_checked})</span>
                        </span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </DataTableWrapper>

          <p className="flex items-start gap-2 text-xs leading-relaxed text-[var(--text-dim)]">
            <ListChecks className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
            A month counts every ticket whose evidence was checked that month. A ticket is supported when its latest evidence
            score is 75 or more and no drift flag on it is open, the same rule as the Overview. Scores are today&apos;s, so
            older months can change as tickets are rechecked.
          </p>
        </FadeIn>
      )}
    </PageContainer>
  );
}
