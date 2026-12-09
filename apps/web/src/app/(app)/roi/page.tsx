"use client";

import { useCallback, useEffect, useState } from "react";
import { Calendar, Clock, DollarSign, FileCheck2, TrendingUp, Users } from "lucide-react";
import { api, type ROISummary } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { StatGridSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import { Card, ConnectRepoPrompt, ErrorState, Input, PageContainer, PageHeader, StatCard } from "@/components/ui";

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
    <PageContainer>
      <PageHeader
        eyebrow="Efficiency Impact"
        icon={<TrendingUp className="h-5 w-5" aria-hidden />}
        title="Time-Saved / ROI"
        subtitle="Real standup meetings avoided via async commit reports — dollar savings are only computed when a real hourly rate is set in Settings."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      <Card className="mt-8 flex flex-wrap items-end gap-4">
        <div>
          <label className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-dim)]">
            <Calendar className="h-3.5 w-3.5" aria-hidden />
            From
          </label>
          <Input type="date" className="mt-1.5" value={start} onChange={(e) => setStart(e.target.value)} />
        </div>
        <div>
          <label className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-dim)]">
            <Calendar className="h-3.5 w-3.5" aria-hidden />
            To
          </label>
          <Input type="date" className="mt-1.5" value={end} onChange={(e) => setEnd(e.target.value)} />
        </div>
      </Card>

      {!repoId && !loading && !error && (
        <div className="mt-6">
          <ConnectRepoPrompt context="async standup ROI metrics" />
        </div>
      )}

      {loading && (
        <div className="mt-6">
          <StatGridSkeleton count={4} />
        </div>
      )}

      {!loading && error && (
        <div className="mt-6">
          <ErrorState title="Couldn't load ROI summary" message={error} onRetry={loadRoi} />
        </div>
      )}

      {!loading && !error && summary && (
        <StaggerGroup className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <StaggerItem>
            <StatCard
              label="Team report days"
              value={summary.team_report_days}
              icon={<FileCheck2 className="h-4 w-4" aria-hidden />}
              hint="Async standup drafts replacing live syncs"
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              label="People covered"
              value={summary.people_covered}
              icon={<Users className="h-4 w-4" aria-hidden />}
              hint="Unique contributors in window"
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              label="Hours saved"
              value={`${summary.hours_saved}h`}
              icon={<Clock className="h-4 w-4" aria-hidden />}
              hint="Computed from configured standup duration"
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              label="Dollars saved"
              value={summary.dollars_saved !== null ? `$${summary.dollars_saved.toLocaleString()}` : "Set rate in Settings"}
              accent={summary.dollars_saved !== null}
              icon={<DollarSign className="h-4 w-4" aria-hidden />}
              hint={summary.dollars_saved !== null ? "Based on configured team hourly rate" : "No synthetic dollar estimate shown"}
            />
          </StaggerItem>
        </StaggerGroup>
      )}
    </PageContainer>
  );
}
