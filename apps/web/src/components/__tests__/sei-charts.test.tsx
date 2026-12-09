import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import {
  AllocationDistributionBar,
  ChangelogTrendChart,
  CycleTimePipeline,
  DateRangeToolbar,
  DeliveryPulseChart,
  DeliveryRiskMatrix,
  DoraScoreboard,
  EfficiencyTrendChart,
  InvestmentPortfolioChart,
} from "../SEICharts";
import type { AllocationEntry, ChangelogDay, DailyActivityPoint, DORAMetrics, EfficiencyReport, EfficiencyTrendPoint, InvestmentProfileReport } from "@/lib/api";

const SAMPLE_EFFICIENCY: EfficiencyReport = {
  period_start: "2026-11-01",
  period_end: "2026-12-01",
  merged_pr_count: 14,
  coding_time_hours: { value: 1.5, band: "good", unit: "hours" },
  pr_pickup_time_hours: { value: 6.2, band: "fair", unit: "hours" },
  pr_review_time_hours: { value: 1.1, band: "good", unit: "hours" },
  deploy_time_hours: { value: 2.0, band: "elite", unit: "hours" },
  cycle_time_hours: { value: 10.8, band: "good", unit: "hours" },
  merge_frequency_per_dev_per_week: { value: 3.1, band: "elite", unit: "PRs/dev/week" },
  pr_size_lines: { value: 180, band: "good", unit: "lines" },
  review_depth_per_pr: 1.8,
  prs_merged_without_review_pct: 7.1,
  rework_rate_pct: { value: 6.5, band: "good", unit: "pct" },
  refactor_rate_pct: { value: 4.2, band: "good", unit: "pct" },
  change_failure_rate_pct: { value: null, band: null, unit: "pct" },
  mttr_hours: { value: null, band: null, unit: "hours" },
  method_note: "Computed from GitHub PR timestamps",
};

const SAMPLE_DORA: DORAMetrics = {
  period_start: "2026-11-01",
  period_end: "2026-12-01",
  deployed_pr_count: 18,
  deployment_frequency_per_day: 0.6,
  lead_time_for_changes_hours: 14.5,
  change_failure_rate: null,
  mean_time_to_restore_hours: null,
  unavailable_metrics_note: "Change Failure Rate and MTTR require GitHub Deployments.",
};

const SAMPLE_INVESTMENT: InvestmentProfileReport = {
  period_start: "2026-11-01",
  period_end: "2026-12-01",
  categories: [
    { category: "new_value", ticket_count: 8, code_change_lines: 1200, pct_of_categorized_lines: 48, target_pct: 40 },
    { category: "feature_enhancements", ticket_count: 5, code_change_lines: 600, pct_of_categorized_lines: 24, target_pct: 25 },
    { category: "developer_experience", ticket_count: 3, code_change_lines: 400, pct_of_categorized_lines: 16, target_pct: 15 },
    { category: "keeping_the_lights_on", ticket_count: 4, code_change_lines: 300, pct_of_categorized_lines: 12, target_pct: 20 },
  ],
  uncategorized_code_change_lines: 250,
  uncategorized_pct_of_total: 9.1,
  inefficiency_pool_pct: 9.1,
  method_note: "Categorized by ticket labels and PR churn.",
};

describe("SEICharts", () => {
  it("updates date range when a preset button is clicked", () => {
    const onChange = vi.fn();
    render(<DateRangeToolbar start="2026-11-01" end="2026-12-01" onChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: "Last 7d" }));
    expect(onChange).toHaveBeenCalledTimes(1);
    const [nextStart, nextEnd] = onChange.mock.calls[0];
    expect(nextStart).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(nextEnd).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(nextStart <= nextEnd).toBe(true);
  });

  it("renders CycleTimePipeline 4-phase breakdown and identifies the primary bottleneck", () => {
    render(<CycleTimePipeline data={SAMPLE_EFFICIENCY} />);
    expect(screen.getByText("10.8 hrs")).toBeInTheDocument();
    expect(screen.getByText("14 PRs")).toBeInTheDocument();
    expect(screen.getByText("Coding Time")).toBeInTheDocument();
    expect(screen.getByText("PR Pickup")).toBeInTheDocument();
    expect(screen.getByText("Review Time")).toBeInTheDocument();
    expect(screen.getByText("Deploy Time")).toBeInTheDocument();
    expect(screen.getByText(/Primary bottleneck: PR Pickup \(6.2h\)/)).toBeInTheDocument();
  });

  it("renders DoraScoreboard Four Keys and unavailability note", () => {
    render(<DoraScoreboard data={SAMPLE_DORA} />);
    expect(screen.getByText("Deployment Frequency")).toBeInTheDocument();
    expect(screen.getByText("Lead Time for Changes")).toBeInTheDocument();
    expect(screen.getByText("Change Failure Rate")).toBeInTheDocument();
    expect(screen.getByText("Mean Time to Restore")).toBeInTheDocument();
    expect(screen.getByText("0.6")).toBeInTheDocument();
    expect(screen.getByText("14.5")).toBeInTheDocument();
    expect(screen.getByText(SAMPLE_DORA.unavailable_metrics_note!)).toBeInTheDocument();
  });

  it("renders InvestmentPortfolioChart categories and target deltas", () => {
    render(<InvestmentPortfolioChart data={SAMPLE_INVESTMENT} />);
    expect(screen.getByText("New Value")).toBeInTheDocument();
    expect(screen.getByText("Feature Enhancements")).toBeInTheDocument();
    expect(screen.getByText("Developer Experience")).toBeInTheDocument();
    expect(screen.getByText("Keeping the Lights On")).toBeInTheDocument();
    expect(screen.getByText("+8%")).toBeInTheDocument();
    expect(screen.getByText("-8%")).toBeInTheDocument();
  });

  it("highlights the active quadrant in DeliveryRiskMatrix", () => {
    render(<DeliveryRiskMatrix activeQuadrant="on_track" />);
    expect(screen.getByText("On Track").closest("div")?.parentElement?.className).toContain("emerald");
    expect(screen.getByText("Overcommitted").closest("div")?.parentElement?.className).toContain("opacity-70");
  });

  it("renders AllocationDistributionBar across repositories", () => {
    const entries: AllocationEntry[] = [
      { label: "verisprint/api", commit_count: 32, additions: 900, deletions: 210, pct_of_commits: 64 },
      { label: "verisprint/web", commit_count: 18, additions: 420, deletions: 90, pct_of_commits: 36 },
    ];
    render(<AllocationDistributionBar entries={entries} />);
    expect(screen.getByText("Commit Distribution by Repository")).toBeInTheDocument();
    expect(screen.getByText(/50 commits · Lead: verisprint\/api \(64%\)/)).toBeInTheDocument();
    expect(screen.getByText("verisprint/api (64%)")).toBeInTheDocument();
    expect(screen.getByText("verisprint/web (36%)")).toBeInTheDocument();
  });

  it("renders DeliveryPulseChart 14-day commit & PR totals", () => {
    const days: DailyActivityPoint[] = [
      { date: "2026-12-08", commits: 4, merged_prs: 1 },
      { date: "2026-12-09", commits: 6, merged_prs: 2 },
    ];
    render(<DeliveryPulseChart days={days} />);
    expect(screen.getByText("10 commits · 3 merged PRs")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "14-day commit and merged PR pulse" })).toBeInTheDocument();
  });

  it("renders EfficiencyTrendChart SVG weekly series", () => {
    const points: EfficiencyTrendPoint[] = [
      { week_start: "2026-11-23", merged_pr_count: 5, avg_cycle_time_hours: 12.4, avg_pr_size_lines: 180 },
      { week_start: "2026-11-30", merged_pr_count: 8, avg_cycle_time_hours: 8.2, avg_pr_size_lines: 140 },
    ];
    render(<EfficiencyTrendChart points={points} />);
    expect(screen.getByText("Weekly Cycle Time & PR Throughput Trend")).toBeInTheDocument();
    expect(screen.getByText("2026-11-23")).toBeInTheDocument();
    expect(screen.getByText("2026-11-30")).toBeInTheDocument();
  });

  it("renders ChangelogTrendChart daily shipped bar visualization", () => {
    const days: ChangelogDay[] = [
      { day: "2026-12-08", merged_pr_count: 2, commit_count: 5, entries: ["PR #1"] },
      { day: "2026-12-09", merged_pr_count: 1, commit_count: 3, entries: ["PR #2"] },
    ];
    render(<ChangelogTrendChart days={days} />);
    expect(screen.getByText("Daily Shipped Activity")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Daily shipped commit and merged PR trend" })).toBeInTheDocument();
  });
});
