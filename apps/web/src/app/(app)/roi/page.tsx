"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type ROISummary } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { StatGridSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import { ErrorState, Input, PageHeader, StatCard } from "@/components/ui";

function todayISO() {
  return new Date().toISOString().slice(0, 10);
}
function daysAgoISO(days: number) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

/** Async Standup Replacement ROI / Time-Saved Calculator (spec Section 5.4). */
export default function RoiPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [start, setStart] = useState(daysAgoISO(30));
  const [end, setEnd] = useState(todayISO());
  const [summary, setSummary] = useState<ROISummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadRoi = useCallback(() => {
    if (!repoId) return;
    setLoading(true);
    setError(null);
    api
      .getRoi(repoId, `${start}T00:00:00Z`, `${end}T23:59:59Z`)
      .then(setSummary)
      .catch(() => setError("Couldn't compute ROI summary from the API."))
      .finally(() => setLoading(false));
  }, [repoId, start, end]);

  useEffect(() => {
    if (!repoId) return;
    queueMicrotask(() => {
      loadRoi();
    });
  }, [repoId, loadRoi]);

  return (
    <div className="mx-auto max-w-2xl px-6 py-10">
      <PageHeader
        title="Time-Saved / ROI"
        subtitle="Real standup meetings avoided via async reports — never a guessed dollar figure unless an hourly rate is configured in Settings."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      <div className="mt-8 flex gap-3">
        <Input type="date" value={start} onChange={(e) => setStart(e.target.value)} />
        <Input type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
      </div>

      {loading && <StatGridSkeleton count={4} />}

      {!loading && error && (
        <div className="mt-6">
          <ErrorState title="Couldn't load ROI summary" message={error} onRetry={loadRoi} />
        </div>
      )}

      {!loading && !error && summary && (
        <StaggerGroup className="mt-6 grid grid-cols-2 gap-4">
          <StaggerItem><StatCard label="Team report days" value={summary.team_report_days} /></StaggerItem>
          <StaggerItem><StatCard label="People covered" value={summary.people_covered} /></StaggerItem>
          <StaggerItem><StatCard label="Hours saved" value={summary.hours_saved} /></StaggerItem>
          <StaggerItem>
            <StatCard
              label="Dollars saved"
              value={summary.dollars_saved !== null ? `$${summary.dollars_saved.toLocaleString()}` : "Set a rate in Settings"}
              accent={summary.dollars_saved !== null}
            />
          </StaggerItem>
        </StaggerGroup>
      )}
    </div>
  );
}
