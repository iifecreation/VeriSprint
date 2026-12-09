"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowUpRight, Calendar, FileText, Layers, Sparkles } from "lucide-react";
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
    <div className="mx-auto max-w-5xl px-6 py-8 lg:py-10">
      <PageHeader
        eyebrow="Executive & Client Output"
        icon={<FileText className="h-5 w-5" aria-hidden />}
        title="Reports"
        subtitle="Every report here is drafted from real commits and Evidence Ledger checks — never fabricated filler."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      <Card className="mt-8">
        <p className="mb-4 font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
          Quick report presets
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-dim)]">
              <Calendar className="h-3.5 w-3.5" aria-hidden />
              Period start
            </label>
            <Input type="date" className="mt-1.5" value={periodStart} onChange={(e) => setPeriodStart(e.target.value)} />
          </div>
          <div>
            <label className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-dim)]">
              <Calendar className="h-3.5 w-3.5" aria-hidden />
              Period end
            </label>
            <Input type="date" className="mt-1.5" value={periodEnd} onChange={(e) => setPeriodEnd(e.target.value)} />
          </div>
          <SecondaryButton disabled={!repoId || busy} onClick={() => withBusy(() => api.generateInvestorUpdate(repoId!, isoStart, isoEnd))} className="px-4 py-2 text-xs">
            Investor update
          </SecondaryButton>
          <SecondaryButton disabled={!repoId || busy} onClick={() => withBusy(() => api.generateClientPortalReport(repoId!, isoStart, isoEnd))} className="px-4 py-2 text-xs">
            Client portal report
          </SecondaryButton>
          <SecondaryButton disabled={!repoId || busy} onClick={() => withBusy(() => api.generateOnboardingDoc(repoId!))} className="px-4 py-2 text-xs">
            Onboarding doc
          </SecondaryButton>
          {sprints.length > 0 && (
            <SecondaryButton disabled={!repoId || busy} onClick={() => withBusy(() => api.generateSprintRollup(repoId!, sprints[0].id))} className="px-4 py-2 text-xs">
              Rollup: {sprints[0].name}
            </SecondaryButton>
          )}
        </div>
      </Card>

      <Card className="mt-6">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-[#014251]" aria-hidden />
          <h2 className="font-semibold text-[var(--foreground)]">Modular Report Builder</h2>
        </div>
        <p className="mt-1 text-xs text-[var(--text-muted)]">
          Assemble an exact combination of verified delivery sections directly from repository telemetry.
        </p>

        {templates.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">
            {templates.map((t) => (
              <button
                key={t.key}
                type="button"
                title={t.description}
                onClick={() => applyTemplate(t)}
                className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                  activeTemplate === t.key
                    ? "border-[#014251] bg-[#014251] text-white"
                    : "border-[var(--line)] bg-[#fafbfd] text-[var(--text-muted)] hover:bg-[var(--surface-raised)]"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        )}

        <div className="mt-4 grid gap-2.5 sm:grid-cols-2">
          {sectionOptions.map((s) => (
            <label key={s.key} className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3 text-sm transition-colors hover:border-[#cde0e4] hover:bg-white">
              <input
                type="checkbox"
                className="mt-0.5 accent-[#014251]"
                checked={selectedSections.includes(s.key)}
                onChange={() => toggleSection(s.key)}
              />
              <span>
                <span className="font-semibold text-[var(--foreground)]">{s.label}</span>
                <span className="mt-0.5 block text-xs text-[var(--text-dim)]">{s.description}</span>
              </span>
            </label>
          ))}
        </div>
        <PrimaryButton
          className="mt-4"
          disabled={!repoId || busy || selectedSections.length === 0}
          onClick={() => withBusy(() => api.generateCustomReport(repoId!, isoStart, isoEnd, selectedSections))}
        >
          <Sparkles className="h-4 w-4" aria-hidden />
          {busy ? "Building report…" : "Build report"}
        </PrimaryButton>
      </Card>

      <div className="mt-8 space-y-3">
        {actionError && <ErrorState title="Report generation failed" message={actionError} />}
        {loading && <TicketListSkeleton count={3} />}
        {!loading && error && <ErrorState title="Couldn't load reports" message={error} onRetry={refresh} />}
        {!loading && !error && reports.length === 0 && (
          <EmptyState
            icon={<FileText className="h-5 w-5" aria-hidden />}
            title="No reports generated yet"
            body="Use any quick preset or select sections in the Modular Report Builder above."
          />
        )}
        {!loading && !error && reports.length > 0 && (
          <StaggerGroup className="space-y-4">
            {reports.map((r) => (
              <StaggerItem key={r.id}>
                <Card interactive>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <Badge>{r.report_type.replace(/_/g, " ")}</Badge>
                      <h3 className="mt-2 text-base font-semibold text-[var(--foreground)]">{r.title}</h3>
                    </div>
                    <div className="flex items-center gap-2.5">
                      {r.report_type === "client_portal" && r.share_token && (
                        <a
                          href={`/portal/${r.share_token}`}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-full border border-[#cde0e4] bg-[#eef5f6] px-3 py-1 text-xs font-semibold text-[#014251] hover:bg-[#e2eff2]"
                        >
                          Public link
                          <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
                        </a>
                      )}
                      <Badge tone={STATUS_TONE[r.status]}>{r.status}</Badge>
                    </div>
                  </div>
                  {r.status === "ready" && (
                    <p className="mt-3 whitespace-pre-wrap rounded-xl border border-[var(--line)] bg-[#fafbfd] p-4 text-sm leading-relaxed text-[var(--text-muted)]">
                      {r.summary_text}
                    </p>
                  )}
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
