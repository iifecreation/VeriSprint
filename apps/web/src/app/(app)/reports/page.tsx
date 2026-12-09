"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type ReportDocument, type ReportSectionOption, type ReportTemplateOption, type Sprint } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { TicketListSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import { Badge, Card, EmptyState, ErrorState, Input, PageHeader, PrimaryButton, SecondaryButton } from "@/components/ui";

const STATUS_TONE: Record<ReportDocument["status"], "warning" | "success" | "danger"> = {
  generating: "warning",
  ready: "success",
  failed: "danger",
};

function todayISO() {
  return new Date().toISOString().slice(0, 10);
}
function daysAgoISO(days: number) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

/** Sprint rollups, investor updates, onboarding docs, and client portal reports — spec Sections 4/5.2/5.3/5.8. */
export default function ReportsPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [reports, setReports] = useState<ReportDocument[]>([]);
  const [sprints, setSprints] = useState<Sprint[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [periodStart, setPeriodStart] = useState(daysAgoISO(30));
  const [periodEnd, setPeriodEnd] = useState(todayISO());
  const [busy, setBusy] = useState(false);
  const [sectionOptions, setSectionOptions] = useState<ReportSectionOption[]>([]);
  const [selectedSections, setSelectedSections] = useState<string[]>([]);
  const [templates, setTemplates] = useState<ReportTemplateOption[]>([]);
  const [activeTemplate, setActiveTemplate] = useState<string | null>(null);

  useEffect(() => {
    api.listCustomReportSections().then(setSectionOptions).catch(() => {});
    api.listReportTemplates().then(setTemplates).catch(() => {});
  }, []);

  function applyTemplate(template: ReportTemplateOption) {
    setSelectedSections(template.sections);
    setActiveTemplate(template.key);
  }

  function toggleSection(key: string) {
    setActiveTemplate(null);
    setSelectedSections((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));
  }

  const refresh = useCallback(async () => {
    if (!repoId) return;
    setLoading(true);
    setError(null);
    try {
      const [reportData, sprintData] = await Promise.all([api.listReports(repoId), api.listSprints(repoId)]);
      setReports(reportData);
      setSprints(sprintData);
    } catch {
      setError("Couldn't load reports from the API.");
    } finally {
      setLoading(false);
    }
  }, [repoId]);

  useEffect(() => {
    // Deferred to a microtask — see dashboard/page.tsx for why.
    queueMicrotask(() => {
      refresh();
    });
  }, [refresh]);

  async function withBusy(fn: () => Promise<unknown>) {
    setBusy(true);
    setActionError(null);
    try {
      await fn();
      await refresh();
    } catch {
      setActionError("Couldn't generate that report — check the API connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  const isoStart = `${periodStart}T00:00:00Z`;
  const isoEnd = `${periodEnd}T23:59:59Z`;

  return (
    <div className="mx-auto max-w-4xl px-6 py-10">
      <PageHeader title="Reports" subtitle="Every summary here is drafted from real commits and evidence — a failed generation says so, never a fabricated fallback." actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />} />

      <Card className="mt-8 flex flex-wrap items-end gap-3">
        <div>
          <label className="block text-xs font-semibold text-[var(--text-dim)]">Period start</label>
          <Input type="date" className="mt-1.5" value={periodStart} onChange={(e) => setPeriodStart(e.target.value)} />
        </div>
        <div>
          <label className="block text-xs font-semibold text-[var(--text-dim)]">Period end</label>
          <Input type="date" className="mt-1.5" value={periodEnd} onChange={(e) => setPeriodEnd(e.target.value)} />
        </div>
        <SecondaryButton disabled={!repoId || busy} onClick={() => withBusy(() => api.generateInvestorUpdate(repoId!, isoStart, isoEnd))}>
          Generate investor update
        </SecondaryButton>
        <SecondaryButton disabled={!repoId || busy} onClick={() => withBusy(() => api.generateClientPortalReport(repoId!, isoStart, isoEnd))}>
          Generate client portal report
        </SecondaryButton>
        <SecondaryButton disabled={!repoId || busy} onClick={() => withBusy(() => api.generateOnboardingDoc(repoId!))}>
          Generate onboarding doc
        </SecondaryButton>
        {sprints.length > 0 && (
          <SecondaryButton disabled={!repoId || busy} onClick={() => withBusy(() => api.generateSprintRollup(repoId!, sprints[0].id))}>
            Rollup for &ldquo;{sprints[0].name}&rdquo;
          </SecondaryButton>
        )}
      </Card>

      <Card className="mt-6">
        <h2 className="font-semibold text-[var(--foreground)]">Report Builder</h2>
        <p className="mt-1 text-xs text-[var(--text-dim)]">
          Pick exactly which real sections go in — no LLM rewrite, each section is computed directly from the same
          data as its standalone report.
        </p>

        {templates.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-2">
            {templates.map((t) => (
              <button
                key={t.key}
                type="button"
                title={t.description}
                onClick={() => applyTemplate(t)}
                className={`rounded-full border px-3 py-1.5 text-xs font-medium ${
                  activeTemplate === t.key
                    ? "border-[var(--accent-neon-hover)] bg-[var(--accent-neon-hover)]/10 text-[var(--foreground)]"
                    : "border-[var(--line)] text-[var(--text-muted)] hover:bg-[var(--background)]"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        )}

        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {sectionOptions.map((s) => (
            <label key={s.key} className="flex cursor-pointer items-start gap-2 rounded-lg border border-[var(--line)] p-2.5 text-sm hover:bg-[var(--background)]">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={selectedSections.includes(s.key)}
                onChange={() => toggleSection(s.key)}
              />
              <span>
                <span className="font-medium text-[var(--text-muted)]">{s.label}</span>
                <span className="block text-xs text-[var(--text-dim)]">{s.description}</span>
              </span>
            </label>
          ))}
        </div>
        <PrimaryButton
          className="mt-3"
          disabled={!repoId || busy || selectedSections.length === 0}
          onClick={() => withBusy(() => api.generateCustomReport(repoId!, isoStart, isoEnd, selectedSections))}
        >
          Build report
        </PrimaryButton>
      </Card>

      <div className="mt-8 space-y-3">
        {actionError && <ErrorState title="Report generation failed" message={actionError} />}
        {loading && <TicketListSkeleton count={3} />}
        {!loading && error && <ErrorState title="Couldn't load reports" message={error} onRetry={refresh} />}
        {!loading && !error && reports.length === 0 && <EmptyState title="No reports generated yet" />}
        {!loading && !error && reports.length > 0 && (
          <StaggerGroup className="space-y-3">
            {reports.map((r) => (
              <StaggerItem key={r.id}>
                <Card>
                  <div className="flex items-center justify-between">
                    <div>
                      <Badge>{r.report_type.replace(/_/g, " ")}</Badge>
                      <h3 className="mt-1.5 font-semibold text-[var(--foreground)]">{r.title}</h3>
                    </div>
                    <div className="flex items-center gap-2">
                      {r.report_type === "client_portal" && r.share_token && (
                        <a href={`/portal/${r.share_token}`} target="_blank" className="text-xs font-medium text-brand hover:underline">
                          Public link ↗
                        </a>
                      )}
                      <Badge tone={STATUS_TONE[r.status]}>{r.status}</Badge>
                    </div>
                  </div>
                  {r.status === "ready" && <p className="mt-3 whitespace-pre-wrap text-sm text-[var(--text-muted)]">{r.summary_text}</p>}
                  {r.status === "failed" && (
                    <p className="mt-3 text-sm text-rose-600">Generation failed — check the worker logs (likely a missing ANTHROPIC_API_KEY).</p>
                  )}
                </Card>
              </StaggerItem>
            ))}
          </StaggerGroup>
        )}
      </div>
    </div>
  );
}
