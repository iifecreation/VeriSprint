import type { Metadata } from "next";
import { Section } from "@/components/ui";
import {
  ClosingCTABanner,
  EditorialPageHero,
  FAQBand,
  FeatureGridSection,
  SectionHeader,
} from "@/components/PageBlocks";
import { Reveal } from "@/components/Reveal";
import { PlatformSubNav, PlatformPagination } from "@/components/PlatformNav";
import { getProduct } from "@/lib/products";
import { INSTALL_URL } from "@/lib/config";
import {
  Sparkles,
  TrendingUp,
} from "lucide-react";

export const metadata: Metadata = {
  title: "Team Intelligence — VeriSprint Platform",
  description:
    "Engineering metrics grounded in real evidence. DORA metrics, git efficiency benchmarks, investment profiling, OKR cascades, and delivery forecasting without duplicate data pipelines.",
};

const DORA_METRICS = [
  {
    name: "Deployment Frequency",
    value: "4.2 / day",
    band: "Elite",
    bandColor: "bg-emerald-50 text-emerald-800 border-emerald-200",
    desc: "Multiple deploys per day to production, tracked from verified merge tags and CI releases.",
  },
  {
    name: "Lead Time for Changes",
    value: "14.8 hrs",
    band: "Elite",
    bandColor: "bg-emerald-50 text-emerald-800 border-emerald-200",
    desc: "Average elapsed time from first git commit to code running live in production.",
  },
  {
    name: "Change Failure Rate",
    value: "2.4%",
    band: "Elite",
    bandColor: "bg-emerald-50 text-emerald-800 border-emerald-200",
    desc: "Percentage of releases resulting in a rollback, hotfix commit, or P1 incident.",
  },
  {
    name: "Time to Restore Service",
    value: "36 mins",
    band: "Elite",
    bandColor: "bg-emerald-50 text-emerald-800 border-emerald-200",
    desc: "Mean time from incident opening to verified remediation commit deploy.",
  },
];

const CYCLE_TIME_STAGES = [
  { stage: "Coding Time", duration: "3.4h", pct: "31%", desc: "First commit to PR opened", band: "Elite" },
  { stage: "Pickup Time", duration: "1.8h", pct: "16%", desc: "PR opened to first review comment", band: "Elite" },
  { stage: "Review Time", duration: "4.2h", pct: "38%", desc: "First review to PR approval", band: "Good" },
  { stage: "Deploy Time", duration: "1.6h", pct: "15%", desc: "Approval to production merge & deploy", band: "Elite" },
];

const INVESTMENT_CATEGORIES = [
  { category: "New Value", pct: "44%", color: "bg-brand", desc: "Customer-facing net-new capabilities & revenue features" },
  { category: "Feature Enhancements", pct: "26%", color: "bg-blue-400", desc: "Iterative improvements to existing active workflows" },
  { category: "Developer Experience", pct: "18%", color: "bg-purple-400", desc: "Internal tooling, test framework speedups, CI performance" },
  { category: "KTLO & Maintenance", pct: "12%", color: "bg-amber-400", desc: "Dependency upgrades, security patches, bug fixes" },
];

export default function TeamIntelligencePage() {
  const product = getProduct("team-intelligence")!;

  return (
    <>
      <PlatformSubNav />

      <EditorialPageHero
        eyebrow="Product 2 of 6 — Competitor Parity & Beyond"
        title="Team"
        accentText="Intelligence"
        subtitle="The engineering metrics Jellyfish, LinearB, and Allstacks sell — DORA, git efficiency, investment allocation, and delivery forecasting — computed from your real Evidence Ledger instead of a secondary data pipeline."
        media={{
          src: "/images/team-intelligence-visual.svg",
          alt: "Stepped frosted glass telemetry columns and smooth velocity trend curve",
          caption: "DORA & Velocity Analytics",
        }}
        stat={{
          eyebrow: "DORA & Efficiency Grounding",
          value: "4 DORA",
          note: "Standard metrics benchmarked against your own team's history and real industry percentiles.",
        }}
        primaryCta={{ label: "Unlock Team Intelligence", href: INSTALL_URL }}
        secondaryCta={{ label: "View DORA & Benchmarks ↓", href: "#dora-panel" }}
      />

      {/* DORA Metrics Panel */}
      <Section variant="sky" id="dora-panel" className="border-b border-[var(--line)]">
        <SectionHeader
          eyebrow="Industry Benchmarks"
          title="Live DORA Metrics Grounded in Commits"
          subtitle="Other tools calculate DORA from self-reported Jira status transitions. VeriSprint measures real release commits, deployment webhooks, and incident commits directly."
        />

        <div className="mx-auto max-w-6xl">
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {DORA_METRICS.map((metric) => (
              <div
                key={metric.name}
                className="obsidian-panel rounded-2xl p-6 shadow-sm hover:border-brand/40 transition-all flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-xs font-mono text-[var(--text-dim)] uppercase">DORA Metric</span>
                    <span className={`text-xs font-mono font-bold border rounded-md px-2 py-0.5 ${metric.bandColor}`}>
                      {metric.band}
                    </span>
                  </div>
                  <h3 className="text-base font-bold text-[var(--foreground)]">{metric.name}</h3>
                  <p className="text-3xl font-bold font-mono text-[#014251] mt-3">{metric.value}</p>
                </div>
                <p className="mt-4 text-xs text-[var(--text-muted)] leading-relaxed pt-3 border-t border-[var(--line)]/50">
                  {metric.desc}
                </p>
              </div>
            ))}
          </div>
        </div>
      </Section>

      {/* PR Cycle Time 4-Phase Waterfall */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-16">
          <p className="text-xs font-mono font-bold uppercase tracking-wider text-[#014251] mb-3">Granular Efficiency</p>
          <h2 className="text-3xl font-bold text-[var(--foreground)] tracking-tight sm:text-4xl">
            4-Stage PR Cycle Time Waterfall
          </h2>
          <p className="mt-4 text-base text-[var(--text-muted)] leading-relaxed">
            Diagnose bottlenecks where they actually happen: Coding, Pickup, Review, or Deployment. Every metric benchmarked into Elite, Good, Fair, and Needs-Focus bands.
          </p>
        </Reveal>

        <div className="mx-auto max-w-5xl obsidian-panel rounded-2xl p-8">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-6 border-b border-[var(--line)] gap-4">
            <div>
              <span className="text-xs font-mono text-[var(--text-dim)] uppercase">Rolling 30-Day Average</span>
              <h3 className="text-2xl font-bold text-[var(--foreground)] mt-1">11.0 Hours Total Cycle Time</h3>
            </div>
            <div className="flex items-center gap-2">
              <span className="rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 px-3 py-1 text-xs font-mono font-bold">
                Elite Performance Tier (Top 10%)
              </span>
            </div>
          </div>

          {/* Visual Bar Waterfall */}
          <div className="mt-8">
            <div className="h-4 w-full rounded-full bg-[var(--background)] overflow-hidden flex">
              <div className="h-full bg-brand" style={{ width: "31%" }} title="Coding (31%)" />
              <div className="h-full bg-blue-400" style={{ width: "16%" }} title="Pickup (16%)" />
              <div className="h-full bg-purple-400" style={{ width: "38%" }} title="Review (38%)" />
              <div className="h-full bg-emerald-400" style={{ width: "15%" }} title="Deploy (15%)" />
            </div>

            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {CYCLE_TIME_STAGES.map((stage) => (
                <div key={stage.stage} className="rounded-xl border border-[var(--line)] bg-[var(--background)]/60 p-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-[var(--foreground)]">{stage.stage}</span>
                    <span className="text-xs font-mono text-[#014251] font-bold">{stage.duration}</span>
                  </div>
                  <p className="text-[11px] text-[var(--text-dim)] mt-1">{stage.desc}</p>
                  <div className="mt-3 flex items-center justify-between text-[11px] font-mono text-[var(--text-dim)]">
                    <span>{stage.pct} of cycle</span>
                    <span className="text-emerald-700 font-bold">{stage.band}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </Section>

      {/* Investment Profile & R&D Capitalization */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-16">
          <p className="text-xs font-mono font-bold uppercase tracking-wider text-[#014251] mb-3">Executive Alignment</p>
          <h2 className="text-3xl font-bold text-[var(--foreground)] tracking-tight sm:text-4xl">
            Investment Profiling & Cost Capitalization
          </h2>
          <p className="mt-4 text-base text-[var(--text-muted)] leading-relaxed">
            Know where engineering payroll actually goes: New Value vs. Feature Enhancements vs. Developer Experience vs. KTLO. Generate audit-ready ASC 350-40 reports automatically.
          </p>
        </Reveal>

        <div className="mx-auto max-w-5xl grid gap-8 md:grid-cols-2">
          {/* Investment Profile */}
          <div className="obsidian-panel rounded-2xl p-7">
            <div className="flex items-center justify-between mb-4">
              <span className="text-xs font-mono uppercase tracking-wider text-[#014251] font-bold">Quarterly Breakdown</span>
              <span className="text-xs font-mono text-[var(--text-dim)]">Q3 Active Sprint Cohort</span>
            </div>
            <h3 className="text-xl font-bold text-[var(--foreground)]">Engineering Investment Profile</h3>
            <p className="mt-2 text-xs text-[var(--text-muted)] leading-relaxed">
              Calculated from AI-assisted commit classifications grounded in the Evidence Ledger, plus ticket initiatives — never subjective quarterly surveys.
            </p>

            <div className="mt-6 space-y-4">
              {INVESTMENT_CATEGORIES.map((cat) => (
                <div key={cat.category}>
                  <div className="flex items-center justify-between text-xs font-semibold mb-1">
                    <span className="text-[var(--foreground)]">{cat.category}</span>
                    <span className="font-mono text-[#014251] font-bold">{cat.pct}</span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-[var(--background)] overflow-hidden">
                    <div className={`h-full ${cat.color} rounded-full`} style={{ width: cat.pct }} />
                  </div>
                  <p className="text-[11px] text-[var(--text-dim)] mt-1">{cat.desc}</p>
                </div>
              ))}
            </div>
          </div>

          {/* R&D Cost Capitalization */}
          <div className="obsidian-panel rounded-2xl p-7 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-4">
                <span className="text-xs font-mono uppercase tracking-wider text-[#014251] font-bold">Finance & Tax Audit</span>
                <span className="rounded-full bg-brand/10 px-2 py-0.5 text-[10px] font-mono text-[#014251] font-semibold">
                  GAAP / IFRS Ready
                </span>
              </div>
              <h3 className="text-xl font-bold text-[var(--foreground)]">Automated Cost Capitalization</h3>
              <p className="mt-2 text-xs text-[var(--text-muted)] leading-relaxed">
                Qualify for software capitalization under ASC 350-40. Commits are mapped into Application Development Stage (capitalizable) vs Preliminary Project Stage (expensed) with full audit citations.
              </p>

              <div className="mt-6 rounded-xl border border-[var(--line)] bg-[var(--background)]/70 p-4 space-y-3 font-mono text-xs">
                <div className="flex justify-between text-[var(--text-muted)]">
                  <span>Capitalizable Dev Work:</span>
                  <span className="text-emerald-700 font-bold">72.4% ($284,500)</span>
                </div>
                <div className="flex justify-between text-[var(--text-muted)]">
                  <span>Expensed Maintenance & Bug Fixes:</span>
                  <span className="text-amber-700 font-bold">27.6% ($108,400)</span>
                </div>
                <div className="pt-2 border-t border-[var(--line)] flex justify-between text-[var(--foreground)] font-bold">
                  <span>Audit Trail Export:</span>
                  <span className="text-brand">PDF / CSV with diff hashes</span>
                </div>
              </div>
            </div>

            <div className="mt-6 pt-4 border-t border-[var(--line)]">
              <span className="text-xs text-[var(--text-dim)]">
                Dollar figures stay completely hidden until a Workspace Admin securely configures internal blended rates.
              </span>
            </div>
          </div>
        </div>
      </Section>

      {/* AI Tool ROI & Delivery Forecast */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-16">
          <p className="text-xs font-mono font-bold uppercase tracking-wider text-[#014251] mb-3">Modern Tooling</p>
          <h2 className="text-3xl font-bold text-[var(--foreground)] tracking-tight sm:text-4xl">
            AI Tool Tracking & Delivery Forecasting
          </h2>
          <p className="mt-4 text-base text-[var(--text-muted)] leading-relaxed">
            Detect real AI assistance from Git trailers, evaluate Copilot and Cursor seat ROI, and project sprint deadlines with transparent statistical velocity.
          </p>
        </Reveal>

        <div className="mx-auto max-w-5xl grid gap-8 md:grid-cols-2">
          {/* AI Contribution */}
          <div className="obsidian-panel rounded-2xl p-7">
            <div className="flex items-center gap-2 text-indigo-700 mb-3">
              <Sparkles className="h-5 w-5" />
              <span className="text-xs font-mono font-bold uppercase tracking-wider">AI Contribution Tracker</span>
            </div>
            <h3 className="text-xl font-bold text-[var(--foreground)]">Real AI Disclosure, Not Behavior Guessing</h3>
            <p className="mt-2 text-sm text-[var(--text-muted)] leading-relaxed">
              We look for explicit git commit metadata trailers (&lsquo;Co-Authored-By: GitHub Copilot&rsquo;, &lsquo;Generated with Cursor&rsquo;) instead of opaque behavioral profiling.
            </p>

            <div className="mt-5 rounded-xl border border-[var(--line)] bg-[var(--background)]/80 p-4 space-y-2.5 font-mono text-xs">
              <div className="flex justify-between">
                <span className="text-[var(--text-muted)]">Self-Disclosed AI Commits:</span>
                <span className="text-indigo-700 font-bold">34.2%</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-muted)]">Verified Test Ratio on AI PRs:</span>
                <span className="text-[#014251] font-bold">89.4% (+4.2% vs avg)</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-muted)]">AI Tool Seats Monitored:</span>
                <span className="text-[var(--foreground)] font-bold">Copilot, Cursor, Claude Code</span>
              </div>
            </div>
          </div>

          {/* Delivery Forecast */}
          <div className="obsidian-panel rounded-2xl p-7">
            <div className="flex items-center gap-2 text-[#014251] mb-3">
              <TrendingUp className="h-5 w-5" />
              <span className="text-xs font-mono font-bold uppercase tracking-wider">Statistical Projection</span>
            </div>
            <h3 className="text-xl font-bold text-[var(--foreground)]">Confidence-Weighted Delivery Forecast</h3>
            <p className="mt-2 text-sm text-[var(--text-muted)] leading-relaxed">
              A transparent statistical trendline extrapolating sprint completion from confidence-weighted velocity. No opaque black-box machine learning promises.
            </p>

            <div className="mt-5 rounded-xl border border-[var(--line)] bg-[var(--background)]/80 p-4 space-y-2.5 font-mono text-xs">
              <div className="flex justify-between">
                <span className="text-[var(--text-muted)]">Sprint Posture:</span>
                <span className="text-emerald-700 font-bold">On Track (92% probability)</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-muted)]">Projected Completion:</span>
                <span className="text-[#014251] font-bold">Thursday 4:15 PM</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-muted)]">Capacity Accuracy:</span>
                <span className="text-[var(--foreground)] font-bold">88.5% planned vs unplanned</span>
              </div>
            </div>
          </div>
        </div>
      </Section>

      <FeatureGridSection
        title="Everything in Team Intelligence"
        features={product.features}
        variant="sky"
        columns={3}
      />

      <FAQBand
        title="About Team Intelligence"
        variant="default"
        items={[
          {
            question: "How is Team Intelligence enabled in our workspace?",
            answer:
              "Team Intelligence sits behind a per-workspace feature flag. By default it is off until a Workspace Admin enables it in Settings. This ensures your organization rolls out engineering metrics intentionally with full team alignment.",
          },
          {
            question: "Do you require Jira or Linear integration for DORA metrics?",
            answer:
              "No. VeriSprint calculates standard DORA deployment frequency and change failure rates directly from GitHub release tags, pull request merges, and deployment webhooks. Issue tracker integrations enhance investment classification but are not required for DORA.",
          },
          {
            question: "Can we export R&D Capitalization reports for auditors?",
            answer:
              "Yes. All Cost Capitalization reports can be exported as timestamped PDFs or CSVs with full commit hashes and file references, so your finance team can support ASC 350-40 documentation requirements.",
          },
          {
            question: "Are individual engineers stack-ranked against each other?",
            answer:
              "Never. VeriSprint does not provide developer stack-ranking boards. Metrics are aggregated at the Team, Service, and Repository levels to empower continuous improvement rather than individual competition.",
          },
        ]}
      />

      <PlatformPagination currentSlug="team-intelligence" />

      <ClosingCTABanner
        title="See Your Team's"
        accentText="DORA Metrics Today"
        subtitle="Connect your repository and get automated benchmarks in under 3 minutes."
        primaryCta={{ label: "Start Free with GitHub", href: INSTALL_URL }}
        secondaryCta={{ label: "Explore Pricing Plans", href: "/pricing" }}
      />
    </>
  );
}
