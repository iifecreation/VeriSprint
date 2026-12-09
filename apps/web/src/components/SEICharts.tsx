"use client";

import type { ReactNode } from "react";
import { AlertCircle, Calendar, CheckCircle2, Clock, Flame, Layers, ShieldCheck, Zap } from "lucide-react";
import type {
  AllocationEntry,
  BenchmarkedValue,
  ChangelogDay,
  DailyActivityPoint,
  DORAMetrics,
  EfficiencyReport,
  EfficiencyTrendPoint,
  InvestmentProfileReport,
} from "@/lib/api";
import { Badge, Card, Input } from "./ui";

const BAND_STYLE: Record<
  NonNullable<BenchmarkedValue["band"]>,
  { label: string; tone: "brand" | "success" | "warning" | "danger"; dot: string }
> = {
  elite: { label: "Elite", tone: "brand", dot: "bg-[#014251]" },
  good: { label: "Good", tone: "success", dot: "bg-emerald-500" },
  fair: { label: "Fair", tone: "warning", dot: "bg-amber-500" },
  needs_focus: { label: "Needs focus", tone: "danger", dot: "bg-rose-500" },
};

function isoDaysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

export function DateRangeToolbar({
  start,
  end,
  onChange,
  right,
}: {
  start: string;
  end: string;
  onChange: (nextStart: string, nextEnd: string) => void;
  right?: ReactNode;
}) {
  const today = isoDaysAgo(0);
  const presets = [
    { label: "7d", days: 7 },
    { label: "30d", days: 30 },
    { label: "90d", days: 90 },
  ];

  const activePreset = presets.find((p) => end === today && start === isoDaysAgo(p.days))?.days ?? null;

  return (
    <Card className="mt-8 flex flex-wrap items-end justify-between gap-4 py-4">
      <div className="flex flex-wrap items-end gap-4">
        <div>
          <span className="block font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
            Timeframe presets
          </span>
          <div className="mt-1.5 inline-flex h-10 items-center gap-1 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-1">
            {presets.map((p) => (
              <button
                key={p.days}
                type="button"
                onClick={() => onChange(isoDaysAgo(p.days), today)}
                className={`h-8 rounded-lg px-3 font-mono text-xs font-semibold transition-colors cursor-pointer ${
                  activePreset === p.days
                    ? "bg-[#014251] text-white shadow-2xs"
                    : "text-[var(--text-muted)] hover:bg-white hover:text-[var(--foreground)]"
                }`}
              >
                Last {p.label}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-dim)]">
            <Calendar className="h-3.5 w-3.5" aria-hidden />
            From
          </label>
          <Input type="date" className="mt-1.5" value={start} onChange={(e) => onChange(e.target.value, end)} />
        </div>

        <div>
          <label className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-dim)]">
            <Calendar className="h-3.5 w-3.5" aria-hidden />
            To
          </label>
          <Input type="date" className="mt-1.5" value={end} onChange={(e) => onChange(start, e.target.value)} />
        </div>
      </div>

      {right && <div className="flex items-center gap-2.5">{right}</div>}
    </Card>
  );
}

export function CycleTimePipeline({ data }: { data: EfficiencyReport }) {
  const phases: Array<{
    key: string;
    label: string;
    stat: BenchmarkedValue;
    color: string;
    dot: string;
    target: string;
  }> = [
    { key: "coding", label: "Coding Time", stat: data.coding_time_hours, color: "bg-[#014251]", dot: "bg-[#014251]", target: "Elite ≤ 0.5h" },
    { key: "pickup", label: "PR Pickup", stat: data.pr_pickup_time_hours, color: "bg-sky-500", dot: "bg-sky-500", target: "Elite ≤ 1h" },
    { key: "review", label: "Review Time", stat: data.pr_review_time_hours, color: "bg-amber-500", dot: "bg-amber-500", target: "Elite ≤ 0.5h" },
    { key: "deploy", label: "Deploy Time", stat: data.deploy_time_hours, color: "bg-emerald-500", dot: "bg-emerald-500", target: "Elite ≤ 3h" },
  ];

  const numericSum = phases.reduce((acc, p) => acc + (p.stat.value ?? 0), 0);
  const bottleneck = phases.reduce<{ label: string; value: number } | null>((best, p) => {
    if (p.stat.value === null) return best;
    if (!best || p.stat.value > best.value) return { label: p.label, value: p.stat.value };
    return best;
  }, null);

  const cycleBand = data.cycle_time_hours.band ? BAND_STYLE[data.cycle_time_hours.band] : null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#232734] bg-[#111318] p-4 text-white">
        <div>
          <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">Total End-to-End Cycle Time</p>
          <div className="mt-1 flex items-baseline gap-2.5">
            <span className="font-mono text-2xl font-bold tabular-nums">
              {data.cycle_time_hours.value !== null ? `${data.cycle_time_hours.value} hrs` : "—"}
            </span>
            {cycleBand && (
              <span className="inline-flex items-center gap-1 rounded-full bg-white/10 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-emerald-300">
                <span className={`h-1.5 w-1.5 rounded-full ${cycleBand.dot}`} aria-hidden />
                {cycleBand.label}
              </span>
            )}
          </div>
        </div>
        <div className="text-right">
          <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">Merged PR Sample</p>
          <p className="mt-1 font-mono text-lg font-bold tabular-nums">{data.merged_pr_count} PRs</p>
        </div>
      </div>

      <div>
        <div className="mb-1.5 flex items-center justify-between text-xs">
          <span className="font-semibold text-[var(--foreground)]">Phase Allocation Breakdown</span>
          {bottleneck && bottleneck.value > 0 && (
            <span className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-amber-700">
              <Flame className="h-3.5 w-3.5 text-amber-500" aria-hidden />
              Primary bottleneck: {bottleneck.label} ({bottleneck.value}h)
            </span>
          )}
        </div>
        <div className="flex h-3 w-full overflow-hidden rounded-full bg-[var(--surface-raised)]">
          {numericSum > 0 &&
            phases.map((p) => {
              const pct = p.stat.value !== null ? (p.stat.value / numericSum) * 100 : 0;
              if (pct <= 0) return null;
              return (
                <div
                  key={p.key}
                  className={`${p.color} h-full transition-all duration-500`}
                  style={{ width: `${pct}%` }}
                  title={`${p.label}: ${p.stat.value}h (${Math.round(pct)}%)`}
                />
              );
            })}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        {phases.map((p) => {
          const band = p.stat.band ? BAND_STYLE[p.stat.band] : null;
          const isBottleneck = bottleneck?.label === p.label && bottleneck.value > 0;
          return (
            <div
              key={p.key}
              className={`rounded-xl border p-3 ${
                isBottleneck ? "border-amber-300 bg-amber-50/45" : "border-[var(--line)] bg-[#fafbfd]"
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-[var(--foreground)]">
                  <span className={`h-2 w-2 rounded-full ${p.dot}`} aria-hidden />
                  {p.label}
                </span>
              </div>
              <p className="mt-2 font-mono text-lg font-bold tabular-nums text-[var(--foreground)]">
                {p.stat.value !== null ? `${p.stat.value}h` : "—"}
              </p>
              <div className="mt-1.5 flex items-center justify-between gap-1">
                {band ? (
                  <Badge tone={band.tone}>{band.label}</Badge>
                ) : (
                  <span className="font-mono text-[10px] text-[var(--text-dim)]">{p.target}</span>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function DoraScoreboard({ data }: { data: DORAMetrics }) {
  const keys = [
    {
      label: "Deployment Frequency",
      value: data.deployment_frequency_per_day !== null ? `${data.deployment_frequency_per_day}` : "—",
      unit: "/day",
      sub: `${data.deployed_pr_count} merged PRs`,
      icon: Zap,
    },
    {
      label: "Lead Time for Changes",
      value: data.lead_time_for_changes_hours !== null ? `${data.lead_time_for_changes_hours}` : "—",
      unit: "hrs",
      sub: "First commit to ship",
      icon: Clock,
    },
    {
      label: "Change Failure Rate",
      value: data.change_failure_rate !== null ? `${data.change_failure_rate}` : "—",
      unit: "%",
      sub: data.change_failure_rate === null ? "Awaiting GitHub Deployments" : "Deployments rolled back/failed",
      icon: AlertCircle,
    },
    {
      label: "Mean Time to Restore",
      value: data.mean_time_to_restore_hours !== null ? `${data.mean_time_to_restore_hours}` : "—",
      unit: "hrs",
      sub: data.mean_time_to_restore_hours === null ? "Awaiting GitHub Deployments" : "Incident recovery speed",
      icon: ShieldCheck,
    },
  ];

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {keys.map((item) => {
          const Icon = item.icon;
          return (
            <div key={item.label} className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                  {item.label}
                </span>
                <Icon className="h-3.5 w-3.5 text-[#014251]" aria-hidden />
              </div>
              <p className="mt-2 font-mono text-2xl font-bold tabular-nums text-[var(--foreground)]">
                {item.value}
                {item.value !== "—" && <span className="ml-1 text-xs font-normal text-[var(--text-dim)]">{item.unit}</span>}
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-muted)]">{item.sub}</p>
            </div>
          );
        })}
      </div>
      {data.unavailable_metrics_note && (
        <p className="rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3 py-2 text-xs text-[var(--text-dim)]">
          {data.unavailable_metrics_note}
        </p>
      )}
    </div>
  );
}

const PORTFOLIO_COLORS: Record<string, { label: string; bar: string; dot: string }> = {
  new_value: { label: "New Value", bar: "bg-[#014251]", dot: "bg-[#014251]" },
  feature_enhancements: { label: "Feature Enhancements", bar: "bg-sky-500", dot: "bg-sky-500" },
  developer_experience: { label: "Developer Experience", bar: "bg-emerald-500", dot: "bg-emerald-500" },
  keeping_the_lights_on: { label: "Keeping the Lights On", bar: "bg-amber-500", dot: "bg-amber-500" },
};

export function InvestmentPortfolioChart({ data }: { data: InvestmentProfileReport }) {
  const totalCategorized = data.categories.reduce((acc, c) => acc + c.pct_of_categorized_lines, 0);

  return (
    <div className="space-y-4">
      <div>
        <div className="mb-1.5 flex items-center justify-between text-xs">
          <span className="flex items-center gap-1.5 font-semibold text-[var(--foreground)]">
            <Layers className="h-3.5 w-3.5 text-[#014251]" aria-hidden />
            Engineering Investment Mix
          </span>
          <span className="font-mono text-[11px] text-[var(--text-dim)]">Actual vs Target</span>
        </div>
        <div className="flex h-3.5 w-full overflow-hidden rounded-full bg-[var(--surface-raised)]">
          {totalCategorized > 0 &&
            data.categories.map((c) => {
              const style = PORTFOLIO_COLORS[c.category] ?? { bar: "bg-slate-400", dot: "bg-slate-400", label: c.category };
              if (c.pct_of_categorized_lines <= 0) return null;
              return (
                <div
                  key={c.category}
                  className={`${style.bar} h-full transition-all duration-500`}
                  style={{ width: `${c.pct_of_categorized_lines}%` }}
                  title={`${style.label}: ${c.pct_of_categorized_lines}% (target ${c.target_pct}%)`}
                />
              );
            })}
        </div>
      </div>

      <div className="space-y-2.5">
        {data.categories.map((c) => {
          const style = PORTFOLIO_COLORS[c.category] ?? { bar: "bg-slate-400", dot: "bg-slate-400", label: c.category };
          const delta = Number((c.pct_of_categorized_lines - c.target_pct).toFixed(1));
          return (
            <div key={c.category} className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--foreground)]">
                  <span className={`h-2 w-2 rounded-full ${style.dot}`} aria-hidden />
                  {style.label}
                </span>
                <span className="flex items-center gap-2 font-mono">
                  <span className="font-bold text-[var(--foreground)]">{c.pct_of_categorized_lines}%</span>
                  <span className="text-[var(--text-dim)]">target {c.target_pct}%</span>
                  <Badge tone={Math.abs(delta) <= 5 ? "success" : delta > 0 ? "warning" : "brand"}>
                    {delta > 0 ? `+${delta}%` : `${delta}%`}
                  </Badge>
                </span>
              </div>
              <div className="relative mt-2 h-1.5 w-full rounded-full bg-[var(--surface-raised)]">
                <div
                  className={`h-1.5 rounded-full transition-all duration-500 ${style.bar}`}
                  style={{ width: `${Math.min(c.pct_of_categorized_lines, 100)}%` }}
                />
                <div className="absolute top-0 h-1.5 w-0.5 bg-[var(--foreground)]/60" style={{ left: `${Math.min(c.target_pct, 100)}%` }} />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

const QUADRANTS = [
  { key: "on_track", title: "On Track", desc: "High planning & capacity fit" },
  { key: "capacity_mismatch", title: "Capacity Mismatch", desc: "Plan missed, total volume steady" },
  { key: "scope_creep", title: "Scope Creep", desc: "Planned work plus unplanned influx" },
  { key: "overcommitted", title: "Overcommitted", desc: "Planned scope exceeded capacity" },
] as const;

export function DeliveryRiskMatrix({ activeQuadrant }: { activeQuadrant: string | null }) {
  return (
    <div className="grid grid-cols-2 gap-2">
      {QUADRANTS.map((q) => {
        const isActive = activeQuadrant === q.key;
        return (
          <div
            key={q.key}
            className={`rounded-xl border p-2.5 text-xs transition-all ${
              isActive
                ? q.key === "on_track"
                  ? "border-emerald-300 bg-emerald-50 text-emerald-950"
                  : q.key === "overcommitted"
                    ? "border-rose-300 bg-rose-50 text-rose-950"
                    : "border-amber-300 bg-amber-50 text-amber-950"
                : "border-[var(--line)] bg-[#fafbfd] text-[var(--text-dim)] opacity-70"
            }`}
          >
            <div className="flex items-center justify-between gap-1">
              <span className="font-semibold">{q.title}</span>
              {isActive && <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden />}
            </div>
            <p className="mt-0.5 text-[11px] leading-snug">{q.desc}</p>
          </div>
        );
      })}
    </div>
  );
}

const ALLOCATION_PALETTE = [
  { bar: "bg-[#014251]", dot: "bg-[#014251]" },
  { bar: "bg-sky-500", dot: "bg-sky-500" },
  { bar: "bg-emerald-500", dot: "bg-emerald-500" },
  { bar: "bg-amber-500", dot: "bg-amber-500" },
  { bar: "bg-violet-500", dot: "bg-violet-500" },
];

export function AllocationDistributionBar({ entries, title = "Commit Distribution by Repository" }: { entries: AllocationEntry[]; title?: string }) {
  const totalCommits = entries.reduce((acc, e) => acc + e.commit_count, 0);
  const top = entries[0] ?? null;

  return (
    <div className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-semibold text-[var(--foreground)]">{title}</span>
        <span className="font-mono text-[var(--text-muted)]">
          {totalCommits.toLocaleString()} commit{totalCommits === 1 ? "" : "s"}
          {top ? ` · Lead: ${top.label} (${top.pct_of_commits}%)` : ""}
        </span>
      </div>
      <div className="mt-2.5 flex h-3 w-full overflow-hidden rounded-full bg-[var(--surface-raised)]">
        {entries.map((entry, idx) => {
          const tone = ALLOCATION_PALETTE[idx % ALLOCATION_PALETTE.length];
          if (entry.pct_of_commits <= 0) return null;
          return (
            <div
              key={entry.label}
              className={`${tone.bar} h-full transition-all duration-500`}
              style={{ width: `${entry.pct_of_commits}%` }}
              title={`${entry.label}: ${entry.commit_count} commits (${entry.pct_of_commits}%)`}
            />
          );
        })}
      </div>
      <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[var(--text-muted)]">
        {entries.slice(0, 5).map((entry, idx) => {
          const tone = ALLOCATION_PALETTE[idx % ALLOCATION_PALETTE.length];
          return (
            <span key={entry.label} className="inline-flex items-center gap-1.5 font-mono">
              <span className={`h-2 w-2 rounded-full ${tone.dot}`} aria-hidden />
              {entry.label} ({entry.pct_of_commits}%)
            </span>
          );
        })}
      </div>
    </div>
  );
}

export function DeliveryPulseChart({ days }: { days: DailyActivityPoint[] }) {
  if (!days || days.length === 0) return null;
  const maxVal = Math.max(1, ...days.map((d) => d.commits + d.merged_prs));
  const totalCommits = days.reduce((acc, d) => acc + d.commits, 0);
  const totalPrs = days.reduce((acc, d) => acc + d.merged_prs, 0);

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
        <span className="font-mono uppercase tracking-wider">14-day commit &amp; PR pulse</span>
        <span className="font-mono">
          {totalCommits} commit{totalCommits === 1 ? "" : "s"} · {totalPrs} merged PR{totalPrs === 1 ? "" : "s"}
        </span>
      </div>
      <div className="flex h-12 items-end gap-1 rounded-xl border border-white/10 bg-white/[0.03] px-2.5 py-2" role="img" aria-label="14-day commit and merged PR pulse">
        {days.map((day) => {
          const total = day.commits + day.merged_prs;
          const heightPct = total === 0 ? 6 : Math.max(14, Math.round((total / maxVal) * 100));
          const prPct = total === 0 ? 0 : Math.round((day.merged_prs / total) * 100);
          return (
            <div
              key={day.date}
              className="group relative flex h-full flex-1 flex-col justify-end"
              title={`${day.date}: ${day.commits} commit(s), ${day.merged_prs} merged PR(s)`}
            >
              <div
                className="flex w-full flex-col justify-end overflow-hidden rounded-sm bg-emerald-400/80 transition-all group-hover:bg-emerald-300"
                style={{ height: `${heightPct}%` }}
              >
                {prPct > 0 && <div className="w-full bg-sky-400" style={{ height: `${prPct}%` }} />}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function EfficiencyTrendChart({ points }: { points: EfficiencyTrendPoint[] }) {
  if (!points || points.length === 0) return null;
  const maxPrs = Math.max(1, ...points.map((p) => p.merged_pr_count));
  const cycleValues = points.map((p) => p.avg_cycle_time_hours).filter((v): v is number => v !== null);
  const maxCycle = Math.max(1, ...cycleValues);

  const width = 560;
  const height = 140;
  const padX = 24;
  const padY = 16;
  const chartW = width - padX * 2;
  const chartH = height - padY * 2;

  const linePoints = points
    .map((pt, idx) => {
      if (pt.avg_cycle_time_hours === null) return null;
      const x = points.length === 1 ? padX + chartW / 2 : padX + (idx / (points.length - 1)) * chartW;
      const y = padY + chartH - (pt.avg_cycle_time_hours / maxCycle) * chartH;
      return { x, y, pt };
    })
    .filter((v): v is { x: number; y: number; pt: EfficiencyTrendPoint } => v !== null);

  const polyline = linePoints.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");

  return (
    <div className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-4">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-semibold text-[var(--foreground)]">Weekly Cycle Time &amp; PR Throughput Trend</span>
        <div className="flex items-center gap-3 font-mono text-[11px] text-[var(--text-dim)]">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-[#014251]/20" aria-hidden />
            Merged PRs
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#014251]" aria-hidden />
            Avg Cycle Time (h)
          </span>
        </div>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="h-36 w-full overflow-visible"
        role="img"
        aria-label="Weekly cycle time and merged PR throughput trend"
      >
        <line x1={padX} y1={padY + chartH} x2={padX + chartW} y2={padY + chartH} stroke="#e7e9f0" strokeWidth="1" />
        <line x1={padX} y1={padY + chartH / 2} x2={padX + chartW} y2={padY + chartH / 2} stroke="#e7e9f0" strokeDasharray="3 3" strokeWidth="1" />

        {points.map((pt, idx) => {
          const slotW = chartW / Math.max(1, points.length);
          const barW = Math.min(24, Math.max(8, slotW * 0.45));
          const xCenter = points.length === 1 ? padX + chartW / 2 : padX + (idx / (points.length - 1)) * chartW;
          const barH = (pt.merged_pr_count / maxPrs) * (chartH * 0.85);
          return (
            <g key={pt.week_start}>
              <rect
                x={xCenter - barW / 2}
                y={padY + chartH - barH}
                width={barW}
                height={Math.max(2, barH)}
                rx="3"
                fill="rgba(1, 66, 81, 0.16)"
              >
                <title>{`Week of ${pt.week_start}: ${pt.merged_pr_count} merged PR(s)`}</title>
              </rect>
            </g>
          );
        })}

        {linePoints.length > 1 && (
          <polyline fill="none" stroke="#014251" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" points={polyline} />
        )}

        {linePoints.map(({ x, y, pt }) => (
          <circle key={pt.week_start} cx={x} cy={y} r="4" fill="#014251" stroke="#ffffff" strokeWidth="1.5">
            <title>{`Week of ${pt.week_start}: ${pt.avg_cycle_time_hours}h avg cycle time (${pt.merged_pr_count} PRs)`}</title>
          </circle>
        ))}
      </svg>

      <div className="mt-1 flex items-center justify-between font-mono text-[10px] text-[var(--text-dim)]">
        <span>{points[0].week_start}</span>
        {points.length > 2 && <span>{points[Math.floor(points.length / 2)].week_start}</span>}
        <span>{points[points.length - 1].week_start}</span>
      </div>
    </div>
  );
}

export function ChangelogTrendChart({ days }: { days: ChangelogDay[] }) {
  if (!days || days.length === 0) return null;
  const chronological = [...days].reverse().slice(-14);
  const maxActivity = Math.max(1, ...chronological.map((d) => d.commit_count + d.merged_pr_count));

  return (
    <div className="rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3.5">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-semibold text-[var(--foreground)]">Daily Shipped Activity</span>
        <div className="flex items-center gap-3 font-mono text-[10px] text-[var(--text-dim)]">
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-[#014251]" aria-hidden />
            Commits
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-emerald-500" aria-hidden />
            Merged PRs
          </span>
        </div>
      </div>
      <div className="flex h-20 items-end gap-1.5" role="img" aria-label="Daily shipped commit and merged PR trend">
        {chronological.map((day) => {
          const total = day.commit_count + day.merged_pr_count;
          const pct = total === 0 ? 4 : Math.max(12, Math.round((total / maxActivity) * 100));
          const prRatio = total === 0 ? 0 : Math.round((day.merged_pr_count / total) * 100);
          return (
            <div
              key={day.day}
              className="flex h-full flex-1 flex-col items-center justify-end gap-1"
              title={`${day.day}: ${day.commit_count} commit(s), ${day.merged_pr_count} merged PR(s)`}
            >
              <div className="flex w-full max-w-[20px] flex-col justify-end overflow-hidden rounded-t-sm bg-[#014251]" style={{ height: `${pct}%` }}>
                {prRatio > 0 && <div className="w-full bg-emerald-500" style={{ height: `${prRatio}%` }} />}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
