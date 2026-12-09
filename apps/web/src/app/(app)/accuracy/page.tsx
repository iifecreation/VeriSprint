"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type AccuracyPoint } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { TableSkeleton } from "@/components/Skeletons";
import { FadeIn } from "@/components/Reveal";
import { Card, EmptyState, ErrorState, PageHeader } from "@/components/ui";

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
    <div className="mx-auto max-w-4xl px-6 py-10">
      <PageHeader
        title="Historical Accuracy"
        subtitle="How often claimed progress matched shipped code, per person per month — a calibration signal, not a scorecard."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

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
            title="No calibration history yet"
            body="No confidence-scored tickets with an assignee yet."
          />
        </div>
      )}

      {!loading && !error && points.length > 0 && (
        <FadeIn>
          <Card className="mt-8 overflow-x-auto p-0">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--line)] text-left text-xs font-semibold uppercase tracking-wide text-[var(--text-dim)]">
                  <th className="px-5 py-3">Month</th>
                  <th className="px-5 py-3">Person</th>
                  <th className="px-5 py-3">Tickets</th>
                  <th className="px-5 py-3">Open flags</th>
                  <th className="px-5 py-3">Avg. confidence</th>
                  <th className="px-5 py-3">Accuracy</th>
                </tr>
              </thead>
              <tbody>
                {points.map((p, i) => (
                  <tr key={i} className="border-b border-[var(--line)] last:border-0">
                    <td className="px-5 py-3 font-mono text-xs text-[var(--text-muted)]">{p.month}</td>
                    <td className="px-5 py-3 text-[var(--text-muted)]">@{p.person_github_login}</td>
                    <td className="px-5 py-3 text-[var(--text-muted)]">{p.tickets_completed}</td>
                    <td className="px-5 py-3 text-[var(--text-muted)]">{p.tickets_with_unresolved_flags}</td>
                    <td className="px-5 py-3 text-[var(--text-muted)]">{p.avg_confidence_score ?? "—"}</td>
                    <td className="px-5 py-3 font-bold text-[var(--foreground)]">{p.accuracy_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </FadeIn>
      )}
    </div>
  );
}
