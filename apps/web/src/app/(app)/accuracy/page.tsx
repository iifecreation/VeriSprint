"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Target, Users } from "lucide-react";
import { api, type AccuracyPoint } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { TableSkeleton } from "@/components/Skeletons";
import { FadeIn } from "@/components/Reveal";
import { Badge, ConnectRepoPrompt, DataTableWrapper, EmptyState, ErrorState, MetricBar, PageContainer, PageHeader, StatCard } from "@/components/ui";

/** Historical Accuracy Score (spec Phase 2) — calibration, not punishment. */
export default function AccuracyPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [points, setPoints] = useState<AccuracyPoint[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAccuracy = useCallback(() => {
    if (!repoId) return;
    setLoading(true);
    setError(null);
    api
      .getAccuracy(repoId)
      .then(setPoints)
      .catch(() => setError("Couldn't load accuracy metrics from the API."))
      .finally(() => setLoading(false));
  }, [repoId]);

  useEffect(() => {
    if (!repoId) return;
    queueMicrotask(() => {
      loadAccuracy();
    });
  }, [repoId, loadAccuracy]);

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Calibration Signal"
        icon={<Target className="h-5 w-5" aria-hidden />}
        title="Historical Accuracy"
        subtitle="How often claimed progress matched shipped code per person per month — used for planning calibration, never individual ranking."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      {!repoId && !loading && !error && (
        <div className="mt-8">
          <ConnectRepoPrompt context="historical estimation accuracy metrics" />
        </div>
      )}

      {loading && (
        <div className="mt-8">
          <TableSkeleton rows={5} />
        </div>
      )}

      {!loading && error && (
        <div className="mt-8">
          <ErrorState title="Couldn't load historical accuracy" message={error} onRetry={loadAccuracy} />
        </div>
      )}

      {!loading && !error && points.length === 0 && repoId && (
        <div className="mt-8">
          <EmptyState
            icon={<Target className="h-5 w-5" aria-hidden />}
            title="No calibration history yet"
            body="Historical accuracy populates once confidence-scored tickets with an assignee are completed."
          />
        </div>
      )}

      {!loading && !error && points.length > 0 && (() => {
        const avgAccuracy = Math.round(points.reduce((acc, p) => acc + p.accuracy_pct, 0) / points.length);
        const totalOpenFlags = points.reduce((acc, p) => acc + p.tickets_with_unresolved_flags, 0);
        const uniqueEngineers = new Set(points.map((p) => p.person_github_login)).size;

        return (
          <FadeIn className="mt-8 space-y-6">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <StatCard
                label="Average calibration accuracy"
                value={`${avgAccuracy}%`}
                progress={avgAccuracy}
                icon={<Target className="h-4 w-4" aria-hidden />}
                hint={`Across ${points.length} monthly engineer slice(s)`}
              />
              <StatCard
                label="Engineers tracked"
                value={uniqueEngineers}
                icon={<Users className="h-4 w-4" aria-hidden />}
                hint="Distinct contributors in window"
              />
              <StatCard
                label="Open drift flags"
                value={totalOpenFlags}
                accent={totalOpenFlags > 0}
                icon={<AlertTriangle className="h-4 w-4" aria-hidden />}
                hint="Tickets closed with unresolved claims"
              />
            </div>

            <DataTableWrapper label="Historical accuracy calibration table">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-[var(--line)] text-left font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                    <th className="px-5 py-3.5">Month</th>
                    <th className="px-5 py-3.5">Engineer</th>
                    <th className="px-5 py-3.5">Tickets</th>
                    <th className="px-5 py-3.5">Open flags</th>
                    <th className="px-5 py-3.5">Avg. confidence</th>
                    <th className="px-5 py-3.5">Accuracy</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--line)]">
                  {points.map((p, i) => (
                    <tr key={i} className="transition-colors hover:bg-[#fafbfd]">
                      <td className="px-5 py-3.5 font-mono text-xs font-medium text-[var(--foreground)]">{p.month}</td>
                      <td className="px-5 py-3.5 font-mono text-xs text-[var(--text-muted)]">@{p.person_github_login}</td>
                      <td className="px-5 py-3.5 tabular-nums text-[var(--text-muted)]">{p.tickets_completed}</td>
                      <td className="px-5 py-3.5 tabular-nums">
                        {p.tickets_with_unresolved_flags > 0 ? (
                          <Badge tone="warning">{p.tickets_with_unresolved_flags}</Badge>
                        ) : (
                          <span className="text-[var(--text-dim)]">0</span>
                        )}
                      </td>
                      <td className="px-5 py-3.5 tabular-nums text-[var(--text-muted)]">{p.avg_confidence_score ?? "—"}</td>
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-3">
                          <div className="w-20">
                            <MetricBar
                              value={p.accuracy_pct}
                              tone={p.accuracy_pct >= 80 ? "success" : p.accuracy_pct >= 60 ? "warning" : "danger"}
                            />
                          </div>
                          <span className="font-mono text-xs font-bold tabular-nums text-[var(--foreground)]">
                            {p.accuracy_pct}%
                          </span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </DataTableWrapper>
          </FadeIn>
        );
      })()}
    </PageContainer>
  );
}
