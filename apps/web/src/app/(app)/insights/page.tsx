"use client";

import { useEffect, useState } from "react";
import { Activity, AlertTriangle, Calendar, Gauge, HeartPulse, Lock, PieChart, Plus, ShieldAlert, Target, X } from "lucide-react";
import {
  api,
  type BenchmarkedValue,
  type CodeHealthSignals,
  type DORAMetrics,
  type EfficiencyReport,
  type InvestmentProfileReport,
  type MetricsScope,
  type RiskRadar,
  type Service,
  type Team,
  type TeamGoal,
} from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { useAccessTokenClaims } from "@/lib/auth";
import { PanelGridSkeleton, SkeletonBox } from "@/components/Skeletons";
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
  "dora_panel",
  "code_health_signals",
  "risk_radar",
  "team_goals",
  "git_efficiency_metrics",
  "investment_profile",
];

const CATEGORY_LABELS: Record<string, string> = {
  new_value: "New Value",
  feature_enhancements: "Feature Enhancements",
  developer_experience: "Developer Experience",
  keeping_the_lights_on: "Keeping the Lights On",
};

function todayISO() {
  return new Date().toISOString().slice(0, 10);
}
function daysAgoISO(days: number) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

/**
 * Insights: DORA metrics, Git efficiency benchmarks, investment profile,
 * code health signals, risk radar, and cascading team goals.
 */
export default function InsightsPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [serviceId, setServiceId] = useState<string | null>(null);
  const [services, setServices] = useState<Service[]>([]);
  const [start, setStart] = useState(daysAgoISO(30));
  const [end, setEnd] = useState(todayISO());
  const [flags, setFlags] = useState<Record<string, boolean> | null>(null);
  const [flagsError, setFlagsError] = useState<string | null>(null);
  const workspaceId = useAccessTokenClaims()?.workspace_id ?? null;

  function loadFlags() {
    setFlagsError(null);
    api
      .resolvedFeatureFlags(FLAG_KEYS)
      .then((r) => setFlags(r.flags))
      .catch(() => setFlagsError("Couldn't load Insights workspace configuration from the API."));
  }

  useEffect(() => {
    queueMicrotask(loadFlags);
    api.listServices().then(setServices).catch(() => setServices([]));
  }, []);

  const metricsScope: MetricsScope | null = serviceId ? { serviceId } : repoId ? { repoId } : null;

  const moduleDefs = flags
    ? [
        {
          key: "dora_panel",
          title: "DORA Metrics",
          description: "Merged PR throughput, deployment frequency, and lead time.",
          icon: <Gauge className="h-4 w-4" aria-hidden />,
          enabled: !!flags.dora_panel,
          content: repoId ? <DoraPanel repoId={repoId} start={start} end={end} /> : <ConnectRepoPrompt context="DORA metrics" />,
        },
        {
          key: "git_efficiency_metrics",
          title: "Git Efficiency Metrics",
          description: "PR size, cycle time breakdown, pickup/review latency, and rework rate.",
          icon: <Activity className="h-4 w-4" aria-hidden />,
          enabled: !!flags.git_efficiency_metrics,
          content: metricsScope ? (
            <EfficiencyPanel scope={metricsScope} start={start} end={end} />
          ) : (
            <ConnectRepoPrompt context="git efficiency benchmarks" />
          ),
        },
        {
          key: "investment_profile",
          title: "Investment Profile",
          description: "Allocation across new value, enhancements, DX, and maintenance.",
          icon: <PieChart className="h-4 w-4" aria-hidden />,
          enabled: !!flags.investment_profile,
          content: metricsScope ? (
            <InvestmentProfilePanel scope={metricsScope} start={start} end={end} />
          ) : (
            <ConnectRepoPrompt context="investment allocation breakdowns" />
          ),
        },
        {
          key: "code_health_signals",
          title: "Code Health",
          description: "Test coverage additions vs gaps, dead code, and TODO trends.",
          icon: <HeartPulse className="h-4 w-4" aria-hidden />,
          enabled: !!flags.code_health_signals,
          content: repoId ? (
            <CodeHealthPanel repoId={repoId} start={start} end={end} />
          ) : (
            <ConnectRepoPrompt context="code health signals" />
          ),
        },
        {
          key: "risk_radar",
          title: "Risk Radar",
          description: "Low-confidence tickets, stale work in progress, and open drift flags.",
          icon: <ShieldAlert className="h-4 w-4" aria-hidden />,
          enabled: !!flags.risk_radar,
          content: repoId ? <RiskPanel repoId={repoId} /> : <ConnectRepoPrompt context="repository risk radar" />,
        },
        {
          key: "team_goals",
          title: "Team Goals",
          description: "Cascading engineering objectives tied directly to verified telemetry.",
          icon: <Target className="h-4 w-4" aria-hidden />,
          enabled: !!flags.team_goals,
          content: workspaceId ? <GoalsPanel workspaceId={workspaceId} /> : null,
        },
      ]
    : [];

  const activeModules = moduleDefs.filter((m) => m.enabled);
  const lockedModules = moduleDefs.filter((m) => !m.enabled);

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Engineering Telemetry"
        icon={<Activity className="h-5 w-5" aria-hidden />}
        title="Insights"
        subtitle="DORA metrics, git efficiency benchmarks, investment profile, code health, risk radar, and team goals."
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <RepoPicker selectedRepoId={repoId} onChange={setRepoId} />
            {services.length > 0 && (
              <Select
                aria-label="Service scope"
                value={serviceId ?? ""}
                onChange={(e) => setServiceId(e.target.value || null)}
                title="Scope Git Efficiency Metrics and Investment Profile by a Service instead of the repo above"
              >
                <option value="">Service scope: off (use repo)</option>
                {services.map((s) => (
                  <option key={s.id} value={s.id}>
                    Service: {s.name}
                  </option>
                ))}
              </Select>
            )}
          </div>
        }
      />

      <Card className="mt-8 flex flex-wrap items-end gap-4 py-4">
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
        <div className="ml-auto flex items-center gap-2 text-xs text-[var(--text-dim)]">
          {flags && (
            <Badge tone="brand">
              {Object.values(flags).filter(Boolean).length} / {FLAG_KEYS.length} modules active
            </Badge>
          )}
        </div>
      </Card>

      {flagsError ? (
        <div className="mt-8">
          <ErrorState title="Couldn't load Insights" message={flagsError} onRetry={loadFlags} />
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
                <Panel key={mod.key} title={mod.title} icon={mod.icon}>
                  {mod.content}
                </Panel>
              ))}
            </div>
          )}

          {lockedModules.length > 0 && (
            <Card>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--line)] pb-4">
                <div>
                  <h2 className="font-semibold text-[var(--foreground)]">Available Telemetry Modules</h2>
                  <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                    Optional Insights modules can be toggled per workspace from Operator Console → Feature Flags.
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

function Stat({ label, value }: { label: string; value: string | number | null }) {
  return (
    <div className="flex items-center justify-between rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3 py-2 text-sm">
      <span className="text-[var(--text-muted)]">{label}</span>
      <span className="font-mono text-xs font-bold tabular-nums text-[var(--foreground)]">{value ?? "—"}</span>
    </div>
  );
}

function PanelBodySkeleton() {
  return (
    <div className="mt-2 space-y-2.5" aria-busy="true">
      <SkeletonBox className="h-9 w-full rounded-xl" />
      <SkeletonBox className="h-9 w-full rounded-xl" />
      <SkeletonBox className="h-9 w-full rounded-xl" />
    </div>
  );
}

function DoraPanel({ repoId, start, end }: { repoId: string; start: string; end: string }) {
  const [data, setData] = useState<DORAMetrics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  useEffect(() => {
    queueMicrotask(() => {
      setError(null);
      setData(null);
      api
        .getDora(repoId, `${start}T00:00:00Z`, `${end}T23:59:59Z`)
        .then(setData)
        .catch(() => setError("Couldn't load DORA metrics."));
    });
  }, [repoId, start, end, reloadKey]);
  if (error) return <div className="mt-2"><ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /></div>;
  if (!data) return <PanelBodySkeleton />;
  return (
    <div className="space-y-2">
      <Stat label="Merged PRs" value={data.deployed_pr_count} />
      <Stat label="Deploys / day" value={data.deployment_frequency_per_day} />
      <Stat label="Lead time (hrs)" value={data.lead_time_for_changes_hours} />
      <p className="pt-1 text-xs text-[var(--text-dim)]">{data.unavailable_metrics_note}</p>
    </div>
  );
}

const BAND_TONE = {
  elite: "brand",
  good: "success",
  fair: "warning",
  needs_focus: "danger",
} as const;

function BenchmarkStat({ label, stat }: { label: string; stat: BenchmarkedValue }) {
  return (
    <div className="flex items-center justify-between rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3 py-2 text-sm">
      <span className="text-[var(--text-muted)]">{label}</span>
      <span className="flex items-center gap-2">
        <span className="font-mono text-xs font-bold tabular-nums text-[var(--foreground)]">
          {stat.value ?? "—"}
          {stat.value !== null && stat.unit ? ` ${stat.unit}` : ""}
        </span>
        {stat.band && <Badge tone={BAND_TONE[stat.band]}>{stat.band.replace("_", " ")}</Badge>}
      </span>
    </div>
  );
}

function EfficiencyPanel({ scope, start, end }: { scope: MetricsScope; start: string; end: string }) {
  const [data, setData] = useState<EfficiencyReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [person, setPerson] = useState("");
  const [teamId, setTeamId] = useState("");
  const [teams, setTeams] = useState<Team[]>([]);

  useEffect(() => {
    api.listTeams().then(setTeams).catch(() => setTeams([]));
  }, []);

  useEffect(() => {
    const trimmed = person.trim();
    queueMicrotask(() => {
      setError(null);
      setData(null);
      api
        .getEfficiency(scope, `${start}T00:00:00Z`, `${end}T23:59:59Z`, trimmed || null, teamId || null)
        .then(setData)
        .catch(() => setError("Couldn't load git efficiency metrics."));
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(scope), start, end, person, teamId, reloadKey]);

  return (
    <div className="space-y-2">
      <div className="grid gap-2 sm:grid-cols-2">
        <Input
          value={person}
          onChange={(e) => {
            setPerson(e.target.value);
            if (e.target.value) setTeamId("");
          }}
          placeholder="Filter by GitHub login"
          className="w-full py-1.5 text-xs"
        />
        {teams.length > 0 && (
          <Select
            aria-label="Filter by team"
            value={teamId}
            onChange={(e) => {
              setTeamId(e.target.value);
              if (e.target.value) setPerson("");
            }}
            className="w-full py-1.5 text-xs"
          >
            <option value="">All teams</option>
            {teams.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name} ({t.member_github_logins.length})
              </option>
            ))}
          </Select>
        )}
      </div>
      {error ? (
        <div className="mt-2"><ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /></div>
      ) : !data ? (
        <PanelBodySkeleton />
      ) : (
        <div className="space-y-1.5 pt-1">
          <Stat label="Merged PRs" value={data.merged_pr_count} />
          <BenchmarkStat label="PR size" stat={data.pr_size_lines} />
          <BenchmarkStat label="Coding time" stat={data.coding_time_hours} />
          <BenchmarkStat label="Pickup time" stat={data.pr_pickup_time_hours} />
          <BenchmarkStat label="Review time" stat={data.pr_review_time_hours} />
          <BenchmarkStat label="Deploy time" stat={data.deploy_time_hours} />
          <BenchmarkStat label="Cycle time" stat={data.cycle_time_hours} />
          <BenchmarkStat label="Merge frequency" stat={data.merge_frequency_per_dev_per_week} />
          <BenchmarkStat label="Rework rate" stat={data.rework_rate_pct} />
          <BenchmarkStat label="Refactor rate" stat={data.refactor_rate_pct} />
          <BenchmarkStat label="Change failure rate" stat={data.change_failure_rate_pct} />
          <BenchmarkStat label="MTTR" stat={data.mttr_hours} />
          <Stat label="Review depth (reviews/PR)" value={data.review_depth_per_pr} />
          <Stat
            label="Merged without review"
            value={data.prs_merged_without_review_pct !== null ? `${data.prs_merged_without_review_pct}%` : null}
          />
          <p className="pt-1 text-xs text-[var(--text-dim)]">{data.method_note}</p>
        </div>
      )}
    </div>
  );
}

function InvestmentCategoryBar({ label, pct, targetPct }: { label: string; pct: number; targetPct: number }) {
  const overTarget = pct > targetPct;
  return (
    <div className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3">
      <div className="flex justify-between text-xs">
        <span className="font-semibold text-[var(--foreground)]">{label}</span>
        <span className="font-mono text-[var(--text-dim)]">
          {pct}% <span className="opacity-70">(target {targetPct}%)</span>
        </span>
      </div>
      <div className="relative mt-2 h-2 w-full rounded-full bg-[var(--surface-raised)]">
        <div
          className={`h-2 rounded-full transition-all duration-500 ${overTarget ? "bg-amber-500" : "bg-[#014251]"}`}
          style={{ width: `${Math.min(pct, 100)}%` }}
        />
        <div className="absolute top-0 h-2 w-0.5 bg-[var(--foreground)]/50" style={{ left: `${Math.min(targetPct, 100)}%` }} />
      </div>
    </div>
  );
}

function InvestmentProfilePanel({ scope, start, end }: { scope: MetricsScope; start: string; end: string }) {
  const [data, setData] = useState<InvestmentProfileReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  useEffect(() => {
    queueMicrotask(() => {
      setError(null);
      setData(null);
      api
        .getInvestmentProfile(scope, `${start}T00:00:00Z`, `${end}T23:59:59Z`)
        .then(setData)
        .catch(() => setError("Couldn't load investment profile."));
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(scope), start, end, reloadKey]);
  if (error) return <div className="mt-2"><ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /></div>;
  if (!data) return <PanelBodySkeleton />;
  return (
    <div className="space-y-2.5">
      {data.categories.map((c) => (
        <InvestmentCategoryBar
          key={c.category}
          label={CATEGORY_LABELS[c.category] ?? c.category}
          pct={c.pct_of_categorized_lines}
          targetPct={c.target_pct}
        />
      ))}
      <Stat label="Uncategorized (no/unmatched ticket)" value={`${data.uncategorized_pct_of_total}%`} />
      <Stat
        label="Inefficiency pool (rework)"
        value={data.inefficiency_pool_pct !== null ? `${data.inefficiency_pool_pct}%` : null}
      />
      <p className="pt-1 text-xs text-[var(--text-dim)]">{data.method_note}</p>
    </div>
  );
}

function CodeHealthPanel({ repoId, start, end }: { repoId: string; start: string; end: string }) {
  const [data, setData] = useState<CodeHealthSignals | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  useEffect(() => {
    queueMicrotask(() => {
      setError(null);
      setData(null);
      api
        .getCodeHealth(repoId, `${start}T00:00:00Z`, `${end}T23:59:59Z`)
        .then(setData)
        .catch(() => setError("Couldn't load code health signals."));
    });
  }, [repoId, start, end, reloadKey]);
  if (error) return <div className="mt-2"><ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /></div>;
  if (!data) return <PanelBodySkeleton />;
  return (
    <div className="space-y-2">
      <div className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3">
        <div className="flex justify-between text-xs">
          <span className="font-semibold text-[var(--foreground)]">Health score</span>
          <span className="font-mono font-bold text-[#014251]">
            {data.health_score !== null ? `${data.health_score}%` : "Not enough evidence yet"}
          </span>
        </div>
        {data.health_score !== null && (
          <div className="mt-2">
            <MetricBar value={data.health_score} tone={data.health_score >= 75 ? "success" : "warning"} />
          </div>
        )}
      </div>
      <Stat label="Tests added" value={data.test_added_count} />
      <Stat label="Tests missing" value={data.test_missing_count} />
      <Stat label="Dead code / TODOs" value={data.dead_code_count + data.todo_count} />
    </div>
  );
}

function RiskPanel({ repoId }: { repoId: string }) {
  const [data, setData] = useState<RiskRadar | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  useEffect(() => {
    queueMicrotask(() => {
      setError(null);
      setData(null);
      api
        .getRiskRadar(repoId)
        .then(setData)
        .catch(() => setError("Couldn't load risk radar."));
    });
  }, [repoId, reloadKey]);
  if (error) return <div className="mt-2"><ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /></div>;
  if (!data) return <PanelBodySkeleton />;
  return (
    <div className="space-y-2">
      <div className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3">
        <div className="flex justify-between text-xs">
          <span className="flex items-center gap-1.5 font-semibold text-[var(--foreground)]">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-500" aria-hidden />
            Risk index
          </span>
          <span className="font-mono font-bold text-[var(--foreground)]">{data.risk_score}%</span>
        </div>
        <div className="mt-2">
          <MetricBar value={data.risk_score} tone={data.risk_score >= 50 ? "danger" : "warning"} />
        </div>
      </div>
      <Stat label="Low-confidence tickets" value={data.low_confidence_ticket_count} />
      <Stat label="Stale in-progress tickets" value={data.stale_in_progress_ticket_count} />
      {Object.entries(data.open_flags_by_type).map(([type, count]) => (
        <Stat key={type} label={type.replace(/_/g, " ")} value={count} />
      ))}
    </div>
  );
}

const GOAL_METRIC_KEYS = [
  "avg_confidence_score",
  "reconciliation_accuracy_pct",
  "deployment_frequency_per_day",
  "merged_pr_count",
  "pr_size_lines",
  "cycle_time_hours",
  "pr_pickup_time_hours",
  "pr_review_time_hours",
  "rework_rate_pct",
  "prs_merged_without_review_pct",
  "change_failure_rate_pct",
  "mttr_hours",
  "new_value_pct",
  "feature_enhancements_pct",
  "developer_experience_pct",
  "keeping_the_lights_on_pct",
];

function GoalRow({ goal, parentName, onDeleted }: { goal: TeamGoal; parentName?: string; onDeleted: () => void }) {
  return (
    <div className={`mt-3 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3 ${parentName ? "ml-4" : ""}`}>
      <div className="flex items-center justify-between gap-2 text-sm">
        <span className="font-medium text-[var(--foreground)]">
          {parentName && <span className="mr-1 text-[var(--text-dim)]">↳</span>}
          {goal.name}
        </span>
        <span className="flex items-center gap-2 font-mono text-xs text-[var(--text-dim)]">
          {goal.current_value ?? "—"} / {goal.target_value}
          {goal.is_breaching && <Badge tone="danger">off track</Badge>}
          <button
            type="button"
            onClick={onDeleted}
            className="rounded-md p-0.5 text-[var(--text-dim)] hover:bg-white hover:text-[var(--foreground)] cursor-pointer"
            aria-label="Delete goal"
          >
            <X className="h-3.5 w-3.5" aria-hidden />
          </button>
        </span>
      </div>
      <div className="mt-2">
        <MetricBar value={goal.progress_pct ?? 0} tone={goal.is_breaching ? "danger" : "brand"} />
      </div>
    </div>
  );
}

function GoalsPanel({ workspaceId }: { workspaceId: string }) {
  const [goals, setGoals] = useState<TeamGoal[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [metricKey, setMetricKey] = useState(GOAL_METRIC_KEYS[0]);
  const [targetValue, setTargetValue] = useState("");
  const [parentGoalId, setParentGoalId] = useState("");
  const [periodStart, setPeriodStart] = useState(daysAgoISO(0));
  const [periodEnd, setPeriodEnd] = useState(daysAgoISO(-90));

  function reload() {
    api.listTeamGoals(workspaceId).then(setGoals).catch(() => setGoals([]));
  }
  useEffect(reload, [workspaceId]);

  async function create() {
    if (!name || !targetValue) return;
    await api.createTeamGoal({
      name,
      metric_key: metricKey,
      target_value: parseFloat(targetValue),
      period_start: `${periodStart}T00:00:00Z`,
      period_end: `${periodEnd}T23:59:59Z`,
      parent_goal_id: parentGoalId || null,
    });
    setName("");
    setTargetValue("");
    setParentGoalId("");
    setShowForm(false);
    reload();
  }

  async function remove(goalId: string) {
    await api.deleteTeamGoal(goalId);
    reload();
  }

  const topLevel = goals.filter((g) => !g.parent_goal_id);
  const childrenOf = (id: string) => goals.filter((g) => g.parent_goal_id === id);
  const goalById = Object.fromEntries(goals.map((g) => [g.id, g]));

  return (
    <div>
      {goals.length === 0 && <p className="text-xs text-[var(--text-dim)]">No goals set yet.</p>}
      {topLevel.map((g) => (
        <div key={g.id}>
          <GoalRow goal={g} onDeleted={() => remove(g.id)} />
          {childrenOf(g.id).map((child) => (
            <GoalRow key={child.id} goal={child} parentName={g.name} onDeleted={() => remove(child.id)} />
          ))}
        </div>
      ))}
      {goals
        .filter((g) => g.parent_goal_id && !goalById[g.parent_goal_id])
        .map((g) => (
          <GoalRow key={g.id} goal={g} onDeleted={() => remove(g.id)} />
        ))}

      {showForm ? (
        <div className="mt-4 space-y-2.5 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3.5">
          <Input placeholder="Goal name" value={name} onChange={(e) => setName(e.target.value)} className="w-full" />
          <Select aria-label="Metric key" value={metricKey} onChange={(e) => setMetricKey(e.target.value)} className="w-full">
            {GOAL_METRIC_KEYS.map((k) => (
              <option key={k} value={k}>
                {k.replace(/_/g, " ")}
              </option>
            ))}
          </Select>
          <Input type="number" placeholder="Target value" value={targetValue} onChange={(e) => setTargetValue(e.target.value)} className="w-full" />
          <Select aria-label="Parent goal" value={parentGoalId} onChange={(e) => setParentGoalId(e.target.value)} className="w-full">
            <option value="">No parent (org-level objective)</option>
            {goals.map((g) => (
              <option key={g.id} value={g.id}>
                Cascades from: {g.name}
              </option>
            ))}
          </Select>
          <div className="flex flex-wrap gap-2">
            <Input type="date" value={periodStart} onChange={(e) => setPeriodStart(e.target.value)} />
            <Input type="date" value={periodEnd} onChange={(e) => setPeriodEnd(e.target.value)} />
          </div>
          <div className="flex gap-2">
            <PrimaryButton onClick={create} className="px-4 py-1.5 text-xs">
              Create goal
            </PrimaryButton>
            <SecondaryButton onClick={() => setShowForm(false)} className="px-4 py-1.5 text-xs">
              Cancel
            </SecondaryButton>
          </div>
        </div>
      ) : (
        <SecondaryButton onClick={() => setShowForm(true)} className="mt-4 px-4 py-1.5 text-xs">
          <Plus className="h-3.5 w-3.5" aria-hidden />
          New goal
        </SecondaryButton>
      )}
    </div>
  );
}
