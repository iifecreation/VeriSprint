"use client";

import { useCallback, useEffect, useState } from "react";
import { BarChart3, Bot, DollarSign, GitBranch, GitCommitVertical, History, Layers, Lock, PieChart, Plus } from "lucide-react";
import {
  api,
  type AIToolCostReport,
  type AIToolSubscription,
  type AllocationReport,
  type CapitalizationReport,
  type ChangelogDay,
  type CodeProvenanceReport,
  type ContributionReport,
  type ValueStreamReport,
} from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { useAccessTokenClaims, isWorkspaceAdminRole } from "@/lib/auth";
import { PanelGridSkeleton, SkeletonBox } from "@/components/Skeletons";
import { AllocationDistributionBar, ChangelogTrendChart, DateRangeToolbar } from "@/components/SEICharts";
import {
  Badge,
  Card,
  ConnectRepoPrompt,
  ErrorState,
  Input,
  MetricBar,
  PageContainer,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  Select,
} from "@/components/ui";

const FLAG_KEYS = [
  "value_stream_view",
  "cost_capitalization",
  "investment_allocation",
  "visual_changelog",
  "ai_contribution_tracker",
  "ai_tool_cost_tracking",
  "code_provenance",
];

function todayISO() {
  return new Date().toISOString().slice(0, 10);
}
function daysAgoISO(days: number) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

/**
 * Analytics: Value Stream View, Cost Capitalization, Investment Allocation,
 * Visual Changelog, AI Contribution Tracker, AI Tool Cost, and Code Provenance.
 */
export default function AnalyticsPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [start, setStart] = useState(daysAgoISO(30));
  const [end, setEnd] = useState(todayISO());
  const [flags, setFlags] = useState<Record<string, boolean> | null>(null);
  const [flagsError, setFlagsError] = useState<string | null>(null);
  const workspaceId = useAccessTokenClaims()?.workspace_id ?? null;

  const loadFlags = useCallback(() => {
    setFlagsError(null);
    api
      .resolvedFeatureFlags(FLAG_KEYS)
      .then((r) => setFlags(r.flags))
      .catch(() => setFlagsError("Couldn't load Analytics workspace configuration from the API."));
  }, []);

  useEffect(() => {
    queueMicrotask(loadFlags);
  }, [loadFlags]);

  const periodStart = `${start}T00:00:00Z`;
  const periodEnd = `${end}T23:59:59Z`;

  const moduleDefs = flags
    ? [
        {
          key: "value_stream_view",
          title: "Value Stream View",
          description: "Average cycle duration across tracked ticket workflow stages.",
          icon: <Layers className="h-4 w-4" aria-hidden />,
          enabled: !!flags.value_stream_view,
          content: repoId ? (
            <ValueStreamPanel repoId={repoId} start={periodStart} end={periodEnd} />
          ) : (
            <ConnectRepoPrompt context="value stream timing" />
          ),
        },
        {
          key: "cost_capitalization",
          title: "Cost Capitalization",
          description: "Split engineering effort between new product build and maintenance.",
          icon: <DollarSign className="h-4 w-4" aria-hidden />,
          enabled: !!flags.cost_capitalization,
          content: repoId ? (
            <CapitalizationPanel repoId={repoId} start={periodStart} end={periodEnd} />
          ) : (
            <ConnectRepoPrompt context="cost capitalization" />
          ),
        },
        {
          key: "investment_allocation",
          title: "Investment Allocation",
          description: "Commit distribution across repositories and team contributors.",
          icon: <PieChart className="h-4 w-4" aria-hidden />,
          enabled: !!flags.investment_allocation,
          content: workspaceId ? <AllocationPanel workspaceId={workspaceId} start={periodStart} end={periodEnd} /> : null,
        },
        {
          key: "visual_changelog",
          title: "Visual Changelog",
          description: "Chronological feed of merged PRs and shipped commit summaries.",
          icon: <History className="h-4 w-4" aria-hidden />,
          enabled: !!flags.visual_changelog,
          content: repoId ? (
            <ChangelogPanel repoId={repoId} start={periodStart} end={periodEnd} />
          ) : (
            <ConnectRepoPrompt context="the visual changelog" />
          ),
        },
        {
          key: "ai_contribution_tracker",
          title: "AI Contribution Tracker",
          description: "Contributor-level ratio of AI-disclosed vs manual commits.",
          icon: <Bot className="h-4 w-4" aria-hidden />,
          enabled: !!flags.ai_contribution_tracker,
          content: repoId ? (
            <ContributionsPanel repoId={repoId} start={periodStart} end={periodEnd} />
          ) : (
            <ConnectRepoPrompt context="AI contribution ratios" />
          ),
        },
        {
          key: "ai_tool_cost_tracking",
          title: "AI Tool Cost Tracking",
          description: "Track monthly seat spend vs AI-assisted commit adoption.",
          icon: <DollarSign className="h-4 w-4" aria-hidden />,
          enabled: !!flags.ai_tool_cost_tracking,
          content: <AIToolCostPanel repoId={repoId} />,
        },
        {
          key: "code_provenance",
          title: "Code Provenance",
          description: "Commit-by-commit breakdown of original, AI-disclosed, and boilerplate lines.",
          icon: <GitCommitVertical className="h-4 w-4" aria-hidden />,
          enabled: !!flags.code_provenance,
          spanFull: true,
          content: repoId ? (
            <CodeProvenancePanel repoId={repoId} start={periodStart} end={periodEnd} />
          ) : (
            <ConnectRepoPrompt context="code provenance telemetry" />
          ),
        },
      ]
    : [];

  const activeModules = moduleDefs.filter((m) => m.enabled);
  const lockedModules = moduleDefs.filter((m) => !m.enabled);

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Business Alignment & DevFinOps"
        icon={<BarChart3 className="h-5 w-5" aria-hidden />}
        title="Allocation & CapEx"
        subtitle="Resource allocation, software capitalization (CapEx vs OpEx), value stream timing, and code provenance."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      <DateRangeToolbar
        start={start}
        end={end}
        onChange={(nextStart, nextEnd) => {
          setStart(nextStart);
          setEnd(nextEnd);
        }}
        right={
          flags && (
            <Badge tone="brand">{Object.values(flags).filter(Boolean).length} / {FLAG_KEYS.length} modules active</Badge>
          )
        }
      />

      {flagsError ? (
        <div className="mt-8">
          <ErrorState title="Couldn't load Analytics" message={flagsError} onRetry={loadFlags} />
        </div>
      ) : !flags ? (
        <div className="mt-8">
          <PanelGridSkeleton count={4} />
        </div>
      ) : (
        <div className="mt-8 space-y-8">
          {activeModules.length > 0 && (
            <div className="grid gap-6 md:grid-cols-2">
              {activeModules.map((mod) => (
                <div key={mod.key} className={mod.spanFull ? "md:col-span-2" : ""}>
                  <Panel title={mod.title} icon={mod.icon}>
                    {mod.content}
                  </Panel>
                </div>
              ))}
            </div>
          )}

          {lockedModules.length > 0 && (
            <Card>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--line)] pb-4">
                <div>
                  <h2 className="font-semibold text-[var(--foreground)]">Available Analytics Modules</h2>
                  <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                    Some modules aren&apos;t included in your current plan — upgrade from Billing, or contact us to turn them on.
                  </p>
                </div>
                <Badge>{lockedModules.length} disabled</Badge>
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {lockedModules.map((mod) => (
                  <div
                    key={mod.key}
                    className="flex flex-col justify-between rounded-xl border border-dashed border-[var(--line-strong)] bg-[#fafbfd] p-4"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-[var(--line)] bg-white text-[var(--text-dim)]">
                          {mod.icon}
                        </span>
                        <span className="inline-flex items-center gap-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                          <Lock className="h-3 w-3" aria-hidden />
                          Flag off
                        </span>
                      </div>
                      <p className="mt-3 text-sm font-semibold text-[var(--foreground)]">{mod.title}</p>
                      <p className="mt-1 text-xs leading-relaxed text-[var(--text-muted)]">{mod.description}</p>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </div>
      )}
    </PageContainer>
  );
}

function AnalyticsPanelSkeleton() {
  return (
    <div className="mt-2 space-y-2.5" aria-busy="true">
      <SkeletonBox className="h-3.5 w-44" />
      <SkeletonBox className="h-9 w-full rounded-xl" />
      <SkeletonBox className="h-9 w-full rounded-xl" />
    </div>
  );
}

function Panel({
  title,
  icon,
  children,
}: {
  title: string;
  icon: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <Card interactive className="flex flex-col">
      <div className="mb-3 flex items-center justify-between gap-2 border-b border-[var(--line)] pb-3">
        <div className="flex items-center gap-2">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-[#cde0e4] bg-[#eef5f6] text-[#014251]">
            {icon}
          </span>
          <h2 className="font-semibold text-[var(--foreground)]">{title}</h2>
        </div>
        <Badge tone="success">Active</Badge>
      </div>
      {children}
    </Card>
  );
}

function ValueStreamPanel({ repoId, start, end }: { repoId: string; start: string; end: string }) {
  const [data, setData] = useState<ValueStreamReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  useEffect(() => {
    queueMicrotask(() => {
      setData(null);
      setError(null);
      api
        .getValueStream(repoId, start, end)
        .then(setData)
        .catch(() => setError("Couldn't load value stream timing."));
    });
  }, [repoId, start, end, reloadKey]);

  if (error) return <div className="mt-2"><ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /></div>;
  if (!data) return <AnalyticsPanelSkeleton />;
  if (data.stages.length === 0) return <p className="text-sm text-[var(--text-dim)]">No tracked status transitions in this period yet.</p>;

  const maxHours = Math.max(1, ...data.stages.map((s) => s.avg_hours));

  return (
    <div className="space-y-3">
      <p className="text-xs text-[var(--text-dim)]">{data.tracked_ticket_count} ticket(s) with tracked transitions.</p>
      <ul className="space-y-2">
        {data.stages.map((s) => (
          <li key={s.status} className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3 text-sm">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-[var(--foreground)]">{s.status}</span>
              <span className="font-mono text-xs text-[var(--text-muted)]">{s.avg_hours}h avg · {s.sample_count} sample(s)</span>
            </div>
            <div className="mt-2">
              <MetricBar value={s.avg_hours} max={maxHours} />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

function CapitalizationPanel({ repoId, start, end }: { repoId: string; start: string; end: string }) {
  const [data, setData] = useState<CapitalizationReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  useEffect(() => {
    queueMicrotask(() => {
      setData(null);
      setError(null);
      api
        .getCapitalization(repoId, start, end)
        .then(setData)
        .catch(() => setError("Couldn't load cost capitalization."));
    });
  }, [repoId, start, end, reloadKey]);

  if (error) return <div className="mt-2"><ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /></div>;
  if (!data) return <AnalyticsPanelSkeleton />;

  const totalHours = data.entries.reduce((acc, e) => acc + e.estimated_hours, 0);
  const capexHours =
    data.entries.find((e) => e.category === "capitalizable_new_development")?.estimated_hours ?? 0;
  const capexPct = totalHours > 0 ? Math.round((capexHours / totalHours) * 100) : 0;

  return (
    <div className="space-y-3">
      {totalHours > 0 && (
        <div className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3">
          <div className="flex justify-between text-xs">
            <span className="font-semibold text-[var(--foreground)]">CapEx vs OpEx Hours Split</span>
            <span className="font-mono font-bold text-[#014251]">{capexPct}% Capitalizable</span>
          </div>
          <div className="mt-2 flex h-2.5 w-full overflow-hidden rounded-full bg-amber-200">
            <div className="h-full bg-[#014251] transition-all duration-500" style={{ width: `${capexPct}%` }} />
          </div>
        </div>
      )}
      <ul className="space-y-2">
        {data.entries.map((e) => (
          <li key={e.category} className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3 text-sm">
            <p className="font-semibold text-[var(--foreground)]">
              {e.category === "capitalizable_new_development" ? "Capitalizable new development (CapEx)" : "Non-capitalizable maintenance (OpEx)"}
            </p>
            <p className="mt-1 font-mono text-xs text-[var(--text-muted)]">
              {e.estimated_hours}h est. · {e.commit_count} commit(s) · {e.ticket_count} ticket(s)
              {e.estimated_cost_usd !== null && <> · ${e.estimated_cost_usd.toLocaleString()}</>}
            </p>
          </li>
        ))}
      </ul>
      {data.hourly_rate_usd === null && (
        <p className="text-xs text-[var(--text-dim)]">Set an hourly rate in Settings to see dollar figures.</p>
      )}
      <p className="text-xs text-[var(--text-dim)]">{data.method_note}</p>
    </div>
  );
}

function AllocationPanel({ workspaceId, start, end }: { workspaceId: string; start: string; end: string }) {
  const [data, setData] = useState<AllocationReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  useEffect(() => {
    queueMicrotask(() => {
      setData(null);
      setError(null);
      api
        .getAllocation(workspaceId, start, end)
        .then(setData)
        .catch(() => setError("Couldn't load investment allocation."));
    });
  }, [workspaceId, start, end, reloadKey]);

  if (error) return <div className="mt-2"><ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /></div>;
  if (!data) return <AnalyticsPanelSkeleton />;
  if (data.by_repo.length === 0) return <p className="text-sm text-[var(--text-dim)]">No commit activity in this period yet.</p>;

  return (
    <div className="space-y-4">
      <AllocationDistributionBar entries={data.by_repo} />
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">By repo</p>
          <ul className="mt-2 space-y-2">
            {data.by_repo.map((e) => (
              <li key={e.label} className="space-y-1 text-xs">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1 font-mono text-[var(--foreground)]">
                    <GitBranch className="h-3 w-3 text-[#014251]" aria-hidden />
                    {e.label}
                  </span>
                  <span className="font-mono font-semibold text-[var(--text-muted)]">
                    {e.commit_count} · {e.pct_of_commits}%
                  </span>
                </div>
                <MetricBar value={e.pct_of_commits} />
              </li>
            ))}
          </ul>
        </div>
        <div>
          <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">By contributor</p>
          <ul className="mt-2 space-y-2">
            {data.by_person.map((e) => (
              <li key={e.label} className="space-y-1 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[var(--foreground)]">@{e.label}</span>
                  <span className="font-mono font-semibold text-[var(--text-muted)]">
                    {e.commit_count} · {e.pct_of_commits}%
                  </span>
                </div>
                <MetricBar value={e.pct_of_commits} tone="success" />
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

function ChangelogPanel({ repoId, start, end }: { repoId: string; start: string; end: string }) {
  const [data, setData] = useState<ChangelogDay[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  useEffect(() => {
    queueMicrotask(() => {
      setData(null);
      setError(null);
      api
        .getChangelog(repoId, start, end)
        .then(setData)
        .catch(() => setError("Couldn't load visual changelog."));
    });
  }, [repoId, start, end, reloadKey]);

  if (error) return <div className="mt-2"><ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /></div>;
  if (!data) return <AnalyticsPanelSkeleton />;
  if (data.length === 0) return <p className="text-sm text-[var(--text-dim)]">No merged PRs in this period yet.</p>;

  return (
    <div className="space-y-4">
      <ChangelogTrendChart days={data} />
      {data.map((day) => (
        <div key={day.day} className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3">
          <p className="font-mono text-[11px] font-semibold text-[#014251]">
            {new Date(day.day).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })} — {day.merged_pr_count} merged, {day.commit_count} commit(s)
          </p>
          <ul className="mt-1.5 space-y-1">
            {day.entries.map((e) => (
              <li key={e} className="text-xs leading-relaxed text-[var(--text-muted)]">• {e}</li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function AIToolCostPanel({ repoId }: { repoId: string | null }) {
  const role = useAccessTokenClaims()?.role ?? null;
  const isAdmin = isWorkspaceAdminRole(role);
  const [report, setReport] = useState<AIToolCostReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [toolName, setToolName] = useState("");
  const [seatCount, setSeatCount] = useState("1");
  const [costPerSeat, setCostPerSeat] = useState("");
  const [billingPeriod, setBillingPeriod] = useState<"monthly" | "annual">("monthly");
  const [startedOn, setStartedOn] = useState(todayISO());
  const [saving, setSaving] = useState(false);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      setReport(await api.getAIToolCostReport(repoId));
    } catch {
      setError("Couldn't load AI tool cost report.");
    }
  }, [repoId]);

  useEffect(() => {
    queueMicrotask(() => {
      setReport(null);
      refresh();
    });
  }, [refresh]);

  async function handleAdd() {
    if (!toolName.trim() || !costPerSeat) return;
    setSaving(true);
    try {
      await api.createAIToolSubscription({
        tool_name: toolName.trim(),
        seat_count: Number(seatCount) || 1,
        cost_per_seat_usd: Number(costPerSeat),
        billing_period: billingPeriod,
        started_on: startedOn,
      });
      setToolName("");
      setCostPerSeat("");
      setSeatCount("1");
      setShowForm(false);
      await refresh();
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(id: string) {
    await api.deleteAIToolSubscription(id);
    await refresh();
  }

  if (error) return <div className="mt-2"><ErrorState message={error} onRetry={refresh} /></div>;
  if (!report) return <AnalyticsPanelSkeleton />;

  return (
    <div>
      <div className="flex items-baseline justify-between">
        <p className="text-2xl font-bold tabular-nums text-[var(--foreground)]">
          ${report.total_monthly_cost_usd.toLocaleString()}
          <span className="ml-1 text-sm font-normal text-[var(--text-dim)]">/mo</span>
        </p>
        <Badge tone="brand">{report.active_subscription_count} active</Badge>
      </div>

      {report.repo_ai_assisted_pct !== null && (
        <p className="mt-3 rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3 py-2 text-xs text-[var(--text-muted)]">
          Repo AI-disclosed adoption: <span className="font-mono font-bold text-[var(--foreground)]">{report.repo_ai_assisted_pct}%</span>
          {report.cost_per_adoption_point_usd !== null && (
            <> · ${report.cost_per_adoption_point_usd.toLocaleString()}/mo per adoption point</>
          )}
        </p>
      )}
      {report.repo_ai_assisted_pct === null && repoId && (
        <p className="mt-2 text-xs text-[var(--text-dim)]">No commits in the selected repo yet to compute adoption.</p>
      )}

      <ul className="mt-3 space-y-1.5">
        {report.subscriptions.map((s: AIToolSubscription) => (
          <li key={s.id} className="flex items-center justify-between rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3 py-2 text-xs">
            <div>
              <span className={`font-semibold ${s.is_active ? "text-[var(--foreground)]" : "text-[var(--text-dim)] line-through"}`}>{s.tool_name}</span>
              <span className="ml-2 font-mono text-[var(--text-dim)]">{s.seat_count} seat(s) · ${s.monthly_cost_usd.toLocaleString()}/mo</span>
            </div>
            {isAdmin && (
              <button type="button" onClick={() => handleDelete(s.id)} className="font-medium text-rose-600 hover:text-rose-700 cursor-pointer">
                Remove
              </button>
            )}
          </li>
        ))}
        {report.subscriptions.length === 0 && <p className="text-sm text-[var(--text-dim)]">No AI tool subscriptions tracked yet.</p>}
      </ul>

      {isAdmin && (
        <div className="mt-4 border-t border-[var(--line)] pt-4">
          {!showForm ? (
            <SecondaryButton onClick={() => setShowForm(true)} className="px-4 py-1.5 text-xs">
              <Plus className="h-3.5 w-3.5" aria-hidden />
              Add subscription
            </SecondaryButton>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              <Input placeholder="Tool name (e.g. GitHub Copilot)" value={toolName} onChange={(e) => setToolName(e.target.value)} />
              <Input placeholder="Cost per seat (USD)" type="number" value={costPerSeat} onChange={(e) => setCostPerSeat(e.target.value)} />
              <Input placeholder="Seat count" type="number" value={seatCount} onChange={(e) => setSeatCount(e.target.value)} />
              <Select
                aria-label="Billing period"
                className="w-full"
                value={billingPeriod}
                onChange={(e) => setBillingPeriod(e.target.value as "monthly" | "annual")}
              >
                <option value="monthly">Monthly</option>
                <option value="annual">Annual</option>
              </Select>
              <Input type="date" value={startedOn} onChange={(e) => setStartedOn(e.target.value)} />
              <div className="flex items-center gap-2">
                <PrimaryButton onClick={handleAdd} disabled={saving || !toolName.trim() || !costPerSeat} className="px-4 py-2 text-xs">
                  {saving ? "Saving…" : "Save"}
                </PrimaryButton>
                <SecondaryButton onClick={() => setShowForm(false)} className="px-4 py-2 text-xs">Cancel</SecondaryButton>
              </div>
            </div>
          )}
        </div>
      )}

      <p className="mt-3 text-xs text-[var(--text-dim)]">{report.method_note}</p>
    </div>
  );
}

function ContributionsPanel({ repoId, start, end }: { repoId: string; start: string; end: string }) {
  const [data, setData] = useState<ContributionReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  useEffect(() => {
    queueMicrotask(() => {
      setData(null);
      setError(null);
      api
        .getContributions(repoId, start, end)
        .then(setData)
        .catch(() => setError("Couldn't load AI contribution data."));
    });
  }, [repoId, start, end, reloadKey]);

  if (error) return <div className="mt-2"><ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /></div>;
  if (!data) return <AnalyticsPanelSkeleton />;
  if (data.contributors.length === 0) return <p className="text-sm text-[var(--text-dim)]">No commits in this period yet.</p>;

  const totalCommits = data.contributors.reduce((acc, c) => acc + c.commit_count, 0);
  const aiCommits = data.contributors.reduce((acc, c) => acc + c.ai_assisted_commit_count, 0);
  const aiPct = totalCommits > 0 ? Math.round((aiCommits / totalCommits) * 100) : 0;

  return (
    <div className="space-y-3">
      {totalCommits > 0 && (
        <div className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3">
          <div className="flex items-center justify-between text-xs">
            <span className="font-semibold text-[var(--foreground)]">AI-Disclosed vs Manual Split</span>
            <span className="font-mono font-bold text-[#014251]">
              {aiCommits}/{totalCommits} AI-assisted ({aiPct}%)
            </span>
          </div>
          <div className="mt-2 flex h-2.5 w-full overflow-hidden rounded-full bg-[var(--surface-raised)]">
            <div className="h-full bg-violet-600 transition-all duration-500" style={{ width: `${aiPct}%` }} />
          </div>
        </div>
      )}
      <ul className="space-y-2">
        {data.contributors.map((c) => (
          <li key={c.author_github_login} className="space-y-1 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-2.5 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-mono font-semibold text-[var(--foreground)]">@{c.author_github_login}</span>
              <span className="font-mono text-[var(--text-muted)]">
                {c.ai_assisted_commit_count}/{c.commit_count} AI-disclosed ({c.ai_assisted_pct}%)
              </span>
            </div>
            <MetricBar value={c.ai_assisted_pct} />
          </li>
        ))}
      </ul>
      <p className="text-xs text-[var(--text-dim)]">{data.method_note}</p>
    </div>
  );
}

function ProvenanceBar({ report }: { report: CodeProvenanceReport }) {
  const original = report.original_engineering_pct ?? 0;
  const ai = report.ai_disclosed_pct ?? 0;
  const dup = report.duplicate_or_boilerplate_pct ?? 0;
  return (
    <div>
      <div className="flex h-3 w-full overflow-hidden rounded-full bg-[var(--surface-raised)]">
        {original > 0 && <div className="h-full bg-[#014251]" style={{ width: `${original}%` }} />}
        {ai > 0 && <div className="h-full bg-violet-600" style={{ width: `${ai}%` }} />}
        {dup > 0 && <div className="h-full bg-amber-500" style={{ width: `${dup}%` }} />}
      </div>
      <div className="mt-2.5 flex flex-wrap gap-x-5 gap-y-1 text-xs text-[var(--text-muted)]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-[#014251]" /> Original engineering ({original}%)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-violet-600" /> AI-disclosed ({ai}%)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-amber-500" /> Duplicate/boilerplate ({dup}%)
        </span>
      </div>
    </div>
  );
}

function CodeProvenancePanel({ repoId, start, end }: { repoId: string; start: string; end: string }) {
  const [report, setReport] = useState<CodeProvenanceReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  useEffect(() => {
    queueMicrotask(() => {
      setReport(null);
      setError(null);
      api
        .getCodeProvenance(repoId, start, end)
        .then(setReport)
        .catch(() => setError("Couldn't load code provenance."));
    });
  }, [repoId, start, end, reloadKey]);

  if (error) return <div className="mt-2"><ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /></div>;
  if (!report) return <AnalyticsPanelSkeleton />;
  if (report.commits.length === 0) return <p className="text-sm text-[var(--text-dim)]">No commits in this period yet.</p>;

  const grandTotal =
    report.total_original_engineering_lines + report.total_ai_disclosed_lines + report.total_duplicate_or_boilerplate_lines;

  return (
    <div>
      {grandTotal > 0 ? (
        <ProvenanceBar report={report} />
      ) : (
        <p className="text-sm text-[var(--text-dim)]">No analyzed lines yet in this period.</p>
      )}
      {report.pending_commit_count > 0 && (
        <p className="mt-3 text-xs text-[var(--text-dim)]">
          {report.pending_commit_count} commit{report.pending_commit_count === 1 ? "" : "s"} in this period{" "}
          {report.pending_commit_count === 1 ? "hasn't" : "haven't"} been analyzed yet — line counts appear once ingestion finishes.
        </p>
      )}

      <div className="mt-4 space-y-1.5">
        {report.commits.slice(0, 25).map((c) => (
          <div key={c.commit_id} className="flex items-center justify-between gap-3 rounded-lg border border-[var(--line)] bg-[#fafbfd] px-3 py-2 text-xs">
            <div className="min-w-0 flex-1 truncate">
              <span className="font-mono font-semibold text-[#014251]">{c.sha.slice(0, 7)}</span>{" "}
              <span className="text-[var(--foreground)]">{c.message_summary || "(no message)"}</span>
            </div>
            {c.total_lines === null ? (
              <Badge tone="default">pending</Badge>
            ) : (
              <span className="shrink-0 font-mono text-[var(--text-dim)]">
                {c.original_engineering_lines}/{c.ai_disclosed_lines}/{c.duplicate_or_boilerplate_lines}
              </span>
            )}
          </div>
        ))}
      </div>
      {report.commits.length > 25 && (
        <p className="mt-2 text-xs text-[var(--text-dim)]">Showing the 25 most recent of {report.commits.length} commits.</p>
      )}

      <p className="mt-3 text-xs text-[var(--text-dim)]">{report.method_note}</p>
    </div>
  );
}
