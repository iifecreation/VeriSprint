"use client";

import { useEffect, useState } from "react";
import { GitPullRequest } from "lucide-react";
import { api, apiErrorDetail, type PrCheckRun } from "@/lib/api";
import { Badge, Card } from "@/components/ui";

/**
 * PR checks for the repository (VS-04, A10). Each result is tied to the PR head
 * commit it verified; when the PR gets new commits, older results are marked
 * stale so they can't be mistaken for a check of the current code.
 */
export function PrChecksPanel({ repoId }: { repoId: string }) {
  const [runs, setRuns] = useState<PrCheckRun[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    queueMicrotask(async () => {
      try {
        const r = await api.listRepoPrChecks(repoId);
        if (!cancelled) { setRuns(r); setError(null); }
      } catch (e) {
        if (!cancelled) setError(apiErrorDetail(e, "Couldn't load PR checks."));
      }
    });
    return () => { cancelled = true; };
  }, [repoId]);

  return (
    <Card className="space-y-3">
      <div className="flex items-center gap-2">
        <GitPullRequest className="h-4 w-4 text-[#014251]" aria-hidden />
        <h2 className="text-sm font-semibold text-[var(--foreground)]">PR checks</h2>
      </div>
      <p className="text-xs text-[var(--text-muted)]">
        Checks submitted by CI or agents with a PR number. Advisory only: nothing here blocks a merge.
      </p>
      {error && <p role="alert" className="text-xs text-rose-800">{error}</p>}
      {runs && runs.length === 0 && <p className="text-xs text-[var(--text-muted)]">No PR checks yet.</p>}
      {runs && runs.length > 0 && (
        <ul className="divide-y divide-[var(--line)] rounded-xl border border-[var(--line)]" aria-label="PR checks">
          {runs.map((r) => (
            <li key={r.id} className={`space-y-1 px-3.5 py-2.5 text-xs ${r.status === "stale" ? "opacity-70" : ""}`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold">
                  PR #{r.pr_number} <span className="font-mono font-normal text-[var(--text-muted)]">{r.head_sha.slice(0, 12)}</span>
                </span>
                <span className="flex items-center gap-1.5">
                  {r.status === "stale" ? <Badge tone="warning">Stale</Badge> : <Badge tone="brand">Current</Badge>}
                  {r.passed ? <Badge tone="success">Passed</Badge> : <Badge tone="danger">Blocked</Badge>}
                </span>
              </div>
              <p>{r.summary}</p>
              {r.status === "stale" && (
                <p className="text-amber-900">
                  {r.stale_reason ?? "The PR changed after this check."}
                  {r.superseded_by_sha && ` Now at ${r.superseded_by_sha.slice(0, 12)}.`}
                </p>
              )}
              <p className="text-[11px] text-[var(--text-dim)]">
                {new Date(r.created_at).toLocaleString()} · {r.publish_detail ?? "Not published to GitHub."}
              </p>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
