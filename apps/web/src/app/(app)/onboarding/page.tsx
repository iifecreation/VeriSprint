"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, Circle, Loader2, Lock, RotateCw, Rocket } from "lucide-react";
import { api, apiErrorDetail, type Onboarding, type OnboardingRepo, type OnboardingStep } from "@/lib/api";
import { useAccessTokenClaims } from "@/lib/auth";
import { API_BASE_URL } from "@/lib/config";
import { TableSkeleton } from "@/components/Skeletons";
import { Badge, Card, ErrorState, MetricBar, PageContainer, PageHeader, PrimaryButton } from "@/components/ui";

const ADMIN_ROLES = new Set(["owner", "workspace_admin", "super_admin"]);
const POLL_MS = 5000;

function StepIcon({ status }: { status: OnboardingStep["status"] }) {
  if (status === "done") return <CheckCircle2 className="h-5 w-5 text-[#0f766e]" aria-label="Done" />;
  if (status === "in_progress") return <Loader2 className="h-5 w-5 animate-spin text-[#014251]" aria-label="In progress" />;
  if (status === "failed") return <AlertTriangle className="h-5 w-5 text-[#b45309]" aria-label="Failed" />;
  if (status === "blocked") return <Lock className="h-5 w-5 text-[var(--text-dim)]" aria-label="Waiting" />;
  return <Circle className="h-5 w-5 text-[var(--text-dim)]" aria-label="To do" />;
}

const IMPORT_LABEL: Record<OnboardingRepo["import_status"], { text: string; tone: "default" | "success" | "warning" | "brand" }> = {
  not_started: { text: "Not imported", tone: "default" },
  queued: { text: "Queued", tone: "brand" },
  running: { text: "Importing", tone: "brand" },
  done: { text: "Imported", tone: "success" },
  failed: { text: "Failed", tone: "warning" },
  not_in_plan: { text: "Outside plan", tone: "default" },
};

function stepHref(step: OnboardingStep): string | null {
  if (!step.href) return null;
  return step.href.startsWith("/github/") ? `${API_BASE_URL}${step.href}` : step.href;
}

/** Onboarding (VS-01). Every status comes from the server; nothing here is assumed done. */
export default function OnboardingPage() {
  const claims = useAccessTokenClaims();
  const canEdit = ADMIN_ROLES.has(claims?.role ?? "");
  const [state, setState] = useState<Onboarding | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [selection, setSelection] = useState<Set<string> | null>(null);

  const load = useCallback(() => {
    setLoadError(null);
    api
      .getOnboarding()
      .then((s) => setState(s))
      .catch(() => setLoadError("Couldn't load your setup progress from the API."));
  }, []);

  useEffect(() => {
    queueMicrotask(load);
  }, [load]);

  const importing = state?.repos.some((r) => r.in_plan && (r.import_status === "queued" || r.import_status === "running"));
  useEffect(() => {
    if (!importing) return;
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [importing, load]);

  const selected = useMemo(
    () => selection ?? new Set((state?.repos ?? []).filter((r) => r.selected).map((r) => r.id)),
    [selection, state],
  );
  const cap = state?.budget.max_repos ?? null;
  const overCap = cap !== null && selected.size > cap;
  const selectionChanged =
    selection !== null && state !== null && !state.repos.every((r) => r.selected === selection.has(r.id));

  const run = async (label: string, fn: () => Promise<Onboarding>, fallback: string) => {
    setBusy(label);
    setActionError(null);
    try {
      setState(await fn());
      setSelection(null);
    } catch (e) {
      setActionError(apiErrorDetail(e, fallback));
    } finally {
      setBusy(null);
    }
  };

  const toggle = (id: string) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelection(next);
  };

  const step = (key: string) => state?.steps.find((s) => s.key === key);

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Setup"
        icon={<Rocket className="h-5 w-5" aria-hidden />}
        title="Set up VeriSprint"
        subtitle="Connect your code, choose what to analyse, and run your first verification. Each step is checked against what's actually in your workspace."
      />

      {!state && !loadError && (
        <div className="mt-8">
          <TableSkeleton rows={6} />
        </div>
      )}
      {loadError && (
        <div className="mt-8">
          <ErrorState title="Couldn't load setup" message={loadError} onRetry={load} />
        </div>
      )}

      {state && (
        <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
          <Card>
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[var(--foreground)]">Progress</h2>
              <span className="font-mono text-xs text-[var(--text-muted)]">
                {state.completed} of {state.total}
              </span>
            </div>
            <div className="mt-3">
              <MetricBar value={(100 * state.completed) / state.total} tone="brand" />
            </div>
            <ol className="mt-5 space-y-4" aria-label="Setup steps">
              {state.steps.map((s) => {
                const href = stepHref(s);
                return (
                  <li key={s.key} className="flex gap-3" data-status={s.status}>
                    <StepIcon status={s.status} />
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-[var(--foreground)]">{s.label}</p>
                      <p className="text-xs leading-relaxed text-[var(--text-muted)]">{s.detail}</p>
                      {href && s.status !== "done" && (
                        <Link href={href} className="mt-1 inline-block text-xs font-semibold text-[#014251] underline-offset-2 hover:underline">
                          Go there
                        </Link>
                      )}
                    </div>
                  </li>
                );
              })}
            </ol>
            {state.complete && (
              <p className="mt-5 rounded-xl bg-[#f0fdfa] p-3 text-xs text-[#0f766e]">
                Setup is complete. Your Overview now shows real results.{" "}
                <Link href="/dashboard" className="font-semibold underline">
                  Open Overview
                </Link>
              </p>
            )}
          </Card>

          <div className="space-y-6">
            {!canEdit && (
              <p className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3 text-xs text-[var(--text-muted)]">
                Only a workspace owner or admin can change these settings. You can see progress here.
              </p>
            )}
            {actionError && (
              <p role="alert" className="rounded-xl border border-[#fde68a] bg-[#fffbeb] p-3 text-xs text-[#92400e]">
                {actionError}
              </p>
            )}

            <Card>
              <h2 className="text-sm font-semibold text-[var(--foreground)]">1. What do you want to verify first?</h2>
              <div className="mt-3 grid gap-2" role="radiogroup" aria-label="Use case">
                {Object.entries(state.use_cases).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    role="radio"
                    aria-checked={state.use_case === key}
                    disabled={!canEdit || busy !== null}
                    onClick={() => run("use_case", () => api.setOnboardingUseCase(key), "Couldn't save your choice.")}
                    className={`rounded-xl border px-4 py-3 text-left text-sm transition-colors disabled:cursor-not-allowed ${
                      state.use_case === key
                        ? "border-[#014251] bg-[#f0f7f8] font-medium text-[var(--foreground)]"
                        : "border-[var(--line)] text-[var(--text-muted)] hover:border-[var(--line-strong)]"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </Card>

            <Card>
              <h2 className="text-sm font-semibold text-[var(--foreground)]">2. Repositories to analyse</h2>
              <p className="mt-1 text-xs text-[var(--text-muted)]">
                {cap === null
                  ? "Your plan analyses every repository you select."
                  : `Your plan analyses up to ${cap} repositor${cap === 1 ? "y" : "ies"}. Others stay connected but aren't analysed.`}
              </p>
              {state.repos.length === 0 ? (
                <p className="mt-3 text-xs text-[var(--text-muted)]">{step("github")?.detail}</p>
              ) : (
                <ul className="mt-3 divide-y divide-[var(--line)]" aria-label="Repositories">
                  {state.repos.map((r) => {
                    const label = IMPORT_LABEL[r.import_status];
                    return (
                      <li key={r.id} className="flex flex-wrap items-center gap-3 py-2.5">
                        <label className="flex min-w-0 flex-1 items-center gap-2 text-sm">
                          <input
                            type="checkbox"
                            checked={selected.has(r.id)}
                            disabled={!canEdit || busy !== null}
                            onChange={() => toggle(r.id)}
                          />
                          <span className="truncate font-mono text-xs text-[var(--foreground)]">{r.full_name}</span>
                        </label>
                        {r.selected && <Badge tone={label.tone}>{label.text}</Badge>}
                        {(r.import_status === "running" || r.import_status === "failed") && r.import_total ? (
                          <span className="font-mono text-[11px] text-[var(--text-dim)]">
                            {r.import_done} of {r.import_total} commits{r.import_status === "failed" ? " kept" : ""}
                          </span>
                        ) : null}
                        {r.import_status === "done" && (
                          <span className="font-mono text-[11px] text-[var(--text-dim)]">{r.commit_count} commits</span>
                        )}
                        {r.import_status === "failed" && canEdit && (
                          <button
                            type="button"
                            disabled={busy !== null}
                            onClick={() => run(`retry-${r.id}`, () => api.retryOnboardingImport(r.id), "Couldn't retry the import.")}
                            className="inline-flex items-center gap-1 text-xs font-semibold text-[#014251] hover:underline disabled:opacity-50"
                          >
                            <RotateCw className="h-3 w-3" aria-hidden /> Retry
                          </button>
                        )}
                        {r.import_error && <p className="basis-full text-[11px] text-[#92400e]">{r.import_error}</p>}
                      </li>
                    );
                  })}
                </ul>
              )}
              {overCap && (
                <p className="mt-2 text-xs text-[#92400e]">
                  {selected.size} selected; your plan analyses {cap}. Untick some to continue.
                </p>
              )}
              {canEdit && state.repos.length > 0 && (
                <PrimaryButton
                  className="mt-3 text-xs"
                  disabled={!selectionChanged || overCap || selected.size === 0 || busy !== null}
                  onClick={() => run("repos", () => api.selectOnboardingRepos([...selected]), "Couldn't save the selection.")}
                >
                  Save selection
                </PrimaryButton>
              )}
            </Card>

            <Card>
              <h2 className="text-sm font-semibold text-[var(--foreground)]">3. Import history</h2>
              <p className="mt-1 text-xs leading-relaxed text-[var(--text-muted)]">
                VeriSprint imports up to {state.budget.history_days} days of default-branch history, at most{" "}
                {state.budget.max_commits_per_repo} commits per repository, for the {state.budget.selected_count} selected
                {cap !== null ? ` (up to ${cap} on your plan)` : ""}. New pushes are picked up as they happen.
              </p>
              {state.budget.confirmed_at ? (
                <p className="mt-3 text-xs text-[var(--text-muted)]">
                  Confirmed {new Date(state.budget.confirmed_at).toLocaleString()}. {step("import")?.detail}
                </p>
              ) : (
                canEdit && (
                  <PrimaryButton
                    className="mt-3 text-xs"
                    disabled={busy !== null || selectionChanged || overCap || state.budget.selected_count === 0 || step("repos")?.status !== "done"}
                    onClick={() => run("import", () => api.confirmOnboardingImport(), "Couldn't start the import.")}
                  >
                    Confirm and import
                  </PrimaryButton>
                )
              )}
            </Card>
          </div>
        </div>
      )}
    </PageContainer>
  );
}
