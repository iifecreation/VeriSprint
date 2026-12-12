"use client";

import { useCallback, useEffect, useState } from "react";
import { Copy, Download, FileText, Link2, Printer, Plus } from "lucide-react";
import {
  api,
  apiErrorDetail,
  type AssuranceProject,
  type ReportDocument,
  type ReportExportFormat,
  type ReportShare,
  type ReportVersion,
} from "@/lib/api";
import { useAccessTokenClaims } from "@/lib/auth";
import { useModuleFlags } from "@/lib/moduleFlags";
import { RepoPicker } from "@/components/RepoPicker";
import { AssuranceReportView } from "@/components/AssuranceReportView";
import { LegacyReports } from "@/components/LegacyReports";
import { TicketListSkeleton } from "@/components/Skeletons";
import { Card, ConnectRepoPrompt, EmptyState, ErrorState, PageContainer, PageHeader, PrimaryButton, SecondaryButton, Select } from "@/components/ui";

const SHARE_ROLES = new Set(["owner", "workspace_admin", "reviewer", "super_admin"]);
const EXPORTS: { format: ReportExportFormat; label: string }[] = [
  { format: "json", label: "JSON" },
  { format: "csv", label: "CSV" },
  { format: "md", label: "Markdown" },
  { format: "pdf", label: "PDF" },
];

function shareState(s: ReportShare): string {
  if (s.revoked) return "Revoked";
  if (s.expires_at && new Date(s.expires_at) < new Date()) return "Expired";
  return s.expires_at ? `Active until ${new Date(s.expires_at).toLocaleDateString()}` : "Active";
}

/** Versioned delivery assurance reports (VS-08): frozen snapshots, exports and scoped share links. */
export default function ReportsPage() {
  const claims = useAccessTokenClaims();
  const role = claims?.role ?? "";
  const canCreate = role !== "" && role !== "viewer";
  const canShare = SHARE_ROLES.has(role);
  const flags = useModuleFlags();

  const [repoId, setRepoId] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [projects, setProjects] = useState<AssuranceProject[] | null>(null);
  const [projectId, setProjectId] = useState<string | null>(null);
  const [versions, setVersions] = useState<ReportVersion[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [report, setReport] = useState<ReportDocument | null>(null);
  const [shares, setShares] = useState<ReportShare[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [shareScope, setShareScope] = useState<ReportShare["scope"]>("summary");
  const [shareDays, setShareDays] = useState(14);

  useEffect(() => {
    if (!repoId) return;
    let cancelled = false;
    queueMicrotask(() => {
      setProjects(null);
      setLoadError(null);
      api
        .listAssuranceProjects(repoId)
        .then((p) => {
          if (cancelled) return;
          setProjects(p);
          setProjectId(p[0]?.id ?? null);
        })
        .catch(() => !cancelled && setLoadError("Couldn't load projects for this repository."));
    });
    return () => {
      cancelled = true;
    };
  }, [repoId, reloadKey]);

  const loadVersions = useCallback(
    (select?: string) => {
      if (!projectId) return;
      api
        .listReportVersions(projectId)
        .then((v) => {
          setVersions(v);
          setSelectedId(select ?? v[0]?.id ?? null);
        })
        .catch(() => setLoadError("Couldn't load report versions."));
    },
    [projectId],
  );

  useEffect(() => {
    queueMicrotask(() => {
      setVersions([]);
      setSelectedId(null);
      loadVersions();
    });
  }, [loadVersions]);

  useEffect(() => {
    if (!selectedId) {
      queueMicrotask(() => setReport(null));
      return;
    }
    let cancelled = false;
    api
      .getReport(selectedId)
      .then((r) => !cancelled && setReport(r))
      .catch(() => !cancelled && setLoadError("Couldn't load this report version."));
    api
      .listReportShares(selectedId)
      .then((s) => !cancelled && setShares(s))
      .catch(() => !cancelled && setShares([]));
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const act = async (label: string, fn: () => Promise<void>, fallback: string) => {
    setBusy(label);
    setActionError(null);
    try {
      await fn();
    } catch (e) {
      setActionError(apiErrorDetail(e, fallback));
    } finally {
      setBusy(null);
    }
  };

  const createVersion = () =>
    act(
      "create",
      async () => {
        const v = await api.createReportVersion(projectId!);
        loadVersions(v.id);
      },
      "Couldn't create a report version.",
    );

  const download = (format: ReportExportFormat) =>
    act(
      `export-${format}`,
      async () => {
        const { blob, filename } = await api.exportReport(selectedId!, format);
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        a.click();
        URL.revokeObjectURL(url);
      },
      "Couldn't export this report.",
    );

  const print = () => {
    document.body.dataset.print = "report";
    const done = () => {
      delete document.body.dataset.print;
      window.removeEventListener("afterprint", done);
    };
    window.addEventListener("afterprint", done);
    window.print();
  };

  const createShare = () =>
    act(
      "share",
      async () => {
        const s = await api.createReportShare(selectedId!, shareScope, shareDays);
        setShares((prev) => [s, ...prev]);
      },
      "Couldn't create the share link.",
    );

  const revoke = (id: string) =>
    act(
      `revoke-${id}`,
      async () => {
        const s = await api.revokeReportShare(selectedId!, id);
        setShares((prev) => prev.map((x) => (x.id === id ? s : x)));
      },
      "Couldn't revoke the share link.",
    );

  const selected = versions.find((v) => v.id === selectedId) ?? null;
  const snapshot = report?.id === selectedId ? report?.snapshot_json ?? null : null;

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Delivery assurance"
        icon={<FileText className="h-5 w-5" aria-hidden />}
        title="Reports"
        subtitle="Each version freezes a project's requirements, findings, evidence and sign-off at one moment. Exports and share links show exactly that version."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      {!repoId && (
        <div className="mt-8">
          <ConnectRepoPrompt context="assurance reports" />
        </div>
      )}
      {loadError && (
        <div className="mt-8">
          <ErrorState title="Couldn't load reports" message={loadError} onRetry={() => setReloadKey((k) => k + 1)} />
        </div>
      )}
      {repoId && projects === null && !loadError && (
        <div className="mt-8">
          <TicketListSkeleton count={3} />
        </div>
      )}
      {projects && projects.length === 0 && (
        <div className="mt-8">
          <EmptyState
            icon={<FileText className="h-5 w-5" aria-hidden />}
            title="No assurance projects in this repository"
            body="Create a project and add its requirements on Requirements & Audits, then come back to freeze a report."
          />
        </div>
      )}

      {projects && projects.length > 0 && (
        <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,18rem)_minmax(0,1fr)]">
          <div className="space-y-4">
            <Card className="!p-4">
              <label className="text-xs font-semibold text-[var(--text-dim)]" htmlFor="report-project">
                Project
              </label>
              <Select id="report-project" value={projectId ?? ""} onChange={(e) => setProjectId(e.target.value)} className="mt-1 w-full">
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
              {canCreate && (
                <PrimaryButton className="mt-3 w-full text-xs" disabled={!projectId || busy !== null} onClick={createVersion}>
                  <Plus className="h-3.5 w-3.5" aria-hidden /> Create report version
                </PrimaryButton>
              )}
            </Card>
            <Card className="!p-2">
              {versions.length === 0 ? (
                <p className="p-3 text-xs text-[var(--text-muted)]">No versions yet. Each version is a frozen snapshot you can export and share.</p>
              ) : (
                <ul aria-label="Report versions">
                  {versions.map((v) => (
                    <li key={v.id}>
                      <button
                        type="button"
                        onClick={() => setSelectedId(v.id)}
                        aria-current={v.id === selectedId}
                        className={`w-full rounded-lg px-3 py-2 text-left text-xs ${
                          v.id === selectedId ? "bg-[#f0f7f8] text-[var(--foreground)]" : "text-[var(--text-muted)] hover:bg-[#fafbfd]"
                        }`}
                      >
                        <span className="font-semibold">Version {v.version}</span> · {new Date(v.created_at).toLocaleString()}
                        <span className="block text-[var(--text-dim)]">
                          {v.readiness_label} · {v.coverage_pct}% verified
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>

          <div className="min-w-0 space-y-4">
            {actionError && (
              <p role="alert" className="rounded-xl border border-[#fde68a] bg-[#fffbeb] p-3 text-xs text-[#92400e]">
                {actionError}
              </p>
            )}
            {selected && snapshot && (
              <>
                <Card>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="text-base font-semibold text-[var(--foreground)]">
                        {selected.title} · version {selected.version}
                      </h2>
                      <p className="mt-0.5 font-mono text-[11px] text-[var(--text-dim)]" title={selected.input_hash}>
                        Input hash {selected.input_hash.slice(0, 16)}…
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {EXPORTS.map((e) => (
                        <SecondaryButton key={e.format} className="text-xs" disabled={busy !== null} onClick={() => download(e.format)}>
                          <Download className="h-3.5 w-3.5" aria-hidden /> {e.label}
                        </SecondaryButton>
                      ))}
                      <SecondaryButton className="text-xs" onClick={print}>
                        <Printer className="h-3.5 w-3.5" aria-hidden /> Print
                      </SecondaryButton>
                    </div>
                  </div>
                  <div id="report-print" className="mt-5">
                    <h2 className="hidden text-lg font-semibold print:block">
                      {selected.title} · version {selected.version}
                    </h2>
                    <AssuranceReportView snapshot={snapshot} />
                  </div>
                </Card>

                <Card>
                  <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--foreground)]">
                    <Link2 className="h-4 w-4" aria-hidden /> Share links
                  </h2>
                  <p className="mt-1 text-xs text-[var(--text-muted)]">
                    A link opens this version only, without signing in, until it expires or is revoked. A summary link leaves out file
                    paths and evidence references.
                  </p>
                  {canShare && (
                    <div className="mt-3 flex flex-wrap items-end gap-2">
                      <label className="text-xs">
                        <span className="block text-[var(--text-dim)]">Scope</span>
                        <Select value={shareScope} onChange={(e) => setShareScope(e.target.value as ReportShare["scope"])}>
                          <option value="summary">Summary (no code locations)</option>
                          <option value="full">Full</option>
                        </Select>
                      </label>
                      <label className="text-xs">
                        <span className="block text-[var(--text-dim)]">Expires after (days)</span>
                        <input
                          type="number"
                          min={1}
                          max={90}
                          value={shareDays}
                          onChange={(e) => setShareDays(Number(e.target.value))}
                          className="h-10 w-24 rounded-xl border border-[var(--line)] px-3 text-sm"
                        />
                      </label>
                      <PrimaryButton
                        className="text-xs"
                        disabled={busy !== null || !(shareDays >= 1 && shareDays <= 90)}
                        onClick={createShare}
                      >
                        Create link
                      </PrimaryButton>
                    </div>
                  )}
                  <ul className="mt-3 divide-y divide-[var(--line)]" aria-label="Share links">
                    {shares.length === 0 && <li className="py-2 text-xs text-[var(--text-muted)]">No links yet.</li>}
                    {shares.map((s) => {
                      const url = typeof window !== "undefined" ? `${window.location.origin}${s.portal_path}` : s.portal_path;
                      const live = !s.revoked && !(s.expires_at && new Date(s.expires_at) < new Date());
                      return (
                        <li key={s.id} className="flex flex-wrap items-center gap-2 py-2 text-xs">
                          <span className="font-medium capitalize text-[var(--foreground)]">{s.scope}</span>
                          <span className="text-[var(--text-dim)]">{shareState(s)}</span>
                          {live && (
                            <button
                              type="button"
                              onClick={() => navigator.clipboard?.writeText(url)}
                              className="inline-flex items-center gap-1 font-semibold text-[#014251] hover:underline"
                            >
                              <Copy className="h-3 w-3" aria-hidden /> Copy link
                            </button>
                          )}
                          {live && canShare && (
                            <button
                              type="button"
                              disabled={busy !== null}
                              onClick={() => revoke(s.id)}
                              className="font-semibold text-[#92400e] hover:underline disabled:opacity-50"
                            >
                              Revoke
                            </button>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </Card>
              </>
            )}
          </div>
        </div>
      )}

      {flags?.legacy_reports && repoId && <LegacyReports repoId={repoId} />}
    </PageContainer>
  );
}
