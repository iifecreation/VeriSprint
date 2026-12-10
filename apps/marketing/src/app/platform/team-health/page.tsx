import type { Metadata } from "next";
import { Section } from "@/components/ui";
import {
  ClosingCTABanner,
  EditorialPageHero,
  FAQBand,
  FeatureGridSection,
  SectionHeader,
} from "@/components/PageBlocks";
import { GsapBarFill, GsapCascadeGrid } from "@/components/GsapMotion";
import { PlatformSubNav, PlatformPagination } from "@/components/PlatformNav";
import { getProduct } from "@/lib/products";
import { INSTALL_URL } from "@/lib/config";
import {
  Lock,
  Activity,
  Moon,
  Clock,
} from "lucide-react";

export const metadata: Metadata = {
  title: "Team Health — VeriSprint Platform",
  description:
    "Genuinely anonymous pulse surveys correlated with real delivery metrics, living working agreements, and burnout indicators that preserve engineering culture.",
};

const WORKING_AGREEMENTS = [
  {
    name: "PR Size Under 400 LOC",
    target: "< 400 lines",
    actual: "89% of PRs meet target",
    status: "Good",
    statusColor: "text-emerald-800 bg-emerald-50 border-emerald-200",
    desc: "Smaller PRs are easier to review thoroughly and safer to roll back.",
  },
  {
    name: "Review Turnaround SLA",
    target: "< 4 business hours",
    actual: "94% pickup rate",
    status: "Elite",
    statusColor: "text-emerald-800 bg-emerald-50 border-emerald-200",
    desc: "First review comment provided promptly to prevent PR staleness and context decay.",
  },
  {
    name: "Protected Focus Fridays",
    target: "Zero deploys after 4 PM",
    actual: "98% compliance",
    status: "Elite",
    statusColor: "text-emerald-800 bg-emerald-50 border-emerald-200",
    desc: "No risky production changes entering the weekend, protecting on-call engineering sanity.",
  },
  {
    name: "Integration Test Requirement",
    target: "All new public routes",
    actual: "92% verified by diff analysis",
    status: "Good",
    statusColor: "text-[#014251] bg-brand/10 border-brand/30",
    desc: "Enforced via the Evidence Ledger; highlights uncovered API routes automatically.",
  },
];

export default function TeamHealthPage() {
  const product = getProduct("team-health")!;

  return (
    <>
      <PlatformSubNav />

      <EditorialPageHero
        eyebrow="Product 5 of 6 — Culture & Developer Experience"
        title="Team"
        accentText="Health"
        subtitle="Developer experience signals correlated with real delivery data, and team norms that track themselves instead of living in a dusty wiki nobody reads."
        media={{
          src: "/images/team-intelligence-visual.jpg",
          alt: "Aggregate developer pulse and working-agreement compliance telemetry curves",
          caption: "Anonymous Telemetry",
        }}
        stat={{
          eyebrow: "Survey Privacy Guarantee",
          value: "100%",
          note: "Anonymous — no survey response is ever traceable to an individual, even in audit logs.",
        }}
        primaryCta={{ label: "Setup Working Agreements", href: INSTALL_URL }}
        secondaryCta={{ label: "Explore Anonymous Pulse ↓", href: "#pulse-surveys" }}
      />

      {/* Anonymous Pulse Surveys */}
      <Section variant="sky" id="pulse-surveys" className="border-b border-[var(--line)]">
        <SectionHeader
          eyebrow="Psychological Safety"
          title="Anonymous Pulse Surveys"
          subtitle="Engineers only give honest feedback when they know it cannot be weaponized. VeriSprint keeps survey responses anonymous and reports results only in aggregate across the squad."
        />

        <div className="mx-auto max-w-5xl obsidian-panel rounded-2xl p-8">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-6 border-b border-[var(--line)] gap-4">
            <div>
              <span className="text-xs font-mono text-[var(--text-dim)] uppercase">Bi-Weekly Developer Pulse</span>
              <h3 className="text-xl font-bold text-[var(--foreground)] mt-1">Platform Engineering Squad (14 Responses)</h3>
            </div>
            <div className="flex items-center gap-2">
              <span className="rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 px-3 py-1 text-xs font-mono font-bold">
                k-Anonymity Verified (n ≥ 5)
              </span>
            </div>
          </div>

          <div className="mt-6 space-y-6">
            {/* Question 1 */}
            <div>
              <div className="flex justify-between text-xs font-semibold mb-2">
                <span className="text-[var(--foreground)]">Is local CI build latency blocking your daily flow?</span>
                <span className="text-rose-700 font-mono">72% Friction Reported</span>
              </div>
              <div className="h-2.5 w-full rounded-full bg-[var(--background)] overflow-hidden flex">
                <GsapBarFill className="bg-rose-500" widthPct="72%" />
                <GsapBarFill className="bg-emerald-500" widthPct="28%" delay={0.12} />
              </div>
              <span className="text-[11px] text-[var(--text-dim)] mt-1 block">
                Correlated with 48-minute GitHub Actions test execution in backend service.
              </span>
            </div>

            {/* Question 2 */}
            <div>
              <div className="flex justify-between text-xs font-semibold mb-2">
                <span className="text-[var(--foreground)]">Do you have sufficient blocks of uninterrupted focus time?</span>
                <span className="text-amber-700 font-mono">54% Adequate</span>
              </div>
              <div className="h-2.5 w-full rounded-full bg-[var(--background)] overflow-hidden flex">
                <GsapBarFill className="bg-emerald-500" widthPct="54%" />
                <GsapBarFill className="bg-amber-400" widthPct="46%" delay={0.12} />
              </div>
              <span className="text-[11px] text-[var(--text-dim)] mt-1 block">
                Correlated with meeting overload on Tuesdays and Thursdays.
              </span>
            </div>

            {/* Question 3 */}
            <div>
              <div className="flex justify-between text-xs font-semibold mb-2">
                <span className="text-[var(--foreground)]">Do you feel psychologically safe discussing technical roadblocks?</span>
                <span className="text-emerald-700 font-mono">92% Strongly Agree</span>
              </div>
              <div className="h-2.5 w-full rounded-full bg-[var(--background)] overflow-hidden flex">
                <GsapBarFill className="bg-emerald-500" widthPct="92%" />
                <GsapBarFill className="bg-[#014251]" widthPct="8%" delay={0.12} />
              </div>
              <span className="text-[11px] text-[var(--text-dim)] mt-1 block">
                High team safety score correlates with constructive standup reconciliation.
              </span>
            </div>
          </div>

          <div className="mt-8 rounded-xl border border-[var(--line)] bg-[var(--background)]/60 p-4 flex items-center gap-3 text-xs text-[var(--text-dim)]">
            <Lock className="h-4 w-4 text-[#014251] shrink-0" />
            <span>Zero user ID, email, or IP address stored. Responses are severed from identities before persistence.</span>
          </div>
        </div>
      </Section>

      {/* Living Working Agreements */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <SectionHeader
          eyebrow="Self-Monitoring Norms"
          title="Living Working"
          accentText="Agreements"
          subtitle="Team-authored engineering standards that monitor themselves. When an agreement drifts, the team sees it together in the sprint retro, not via a manager reprimand."
        />
        <p className="mx-auto -mt-6 mb-8 max-w-5xl text-center text-xs font-mono uppercase tracking-wider text-[var(--text-dim)]">
          Example agreements with sample figures — your dashboard shows your team&apos;s real numbers.
        </p>

        <GsapCascadeGrid className="mx-auto max-w-5xl grid gap-6 sm:grid-cols-2">
          {WORKING_AGREEMENTS.map((wa) => (
            <div
              key={wa.name}
              className="obsidian-panel rounded-2xl p-6 flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between mb-3">
                  <span className="text-xs font-mono text-[var(--text-dim)] uppercase">Target: {wa.target}</span>
                  <span className={`text-xs font-mono font-bold border rounded-md px-2 py-0.5 ${wa.statusColor}`}>
                    {wa.status}
                  </span>
                </div>
                <h4 className="text-base font-bold text-[var(--foreground)]">{wa.name}</h4>
                <p className="text-xs text-[var(--text-muted)] mt-2 leading-relaxed">{wa.desc}</p>
              </div>

              <div className="mt-6 pt-4 border-t border-[var(--line)] flex items-center justify-between text-xs font-mono">
                <span className="text-[var(--text-dim)]">Live Metric:</span>
                <span className="text-[#014251] font-bold">{wa.actual}</span>
              </div>
            </div>
          ))}
        </GsapCascadeGrid>
      </Section>

      {/* Wellbeing & Burnout Signals */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <SectionHeader
          eyebrow="Sustainable Pace"
          title="Wellbeing &"
          accentText="Workload Balance"
          subtitle="Spot burnout indicators early — late-night commit spikes, weekend activity, and excessive context switching across repos."
        />

        <div className="mx-auto max-w-5xl grid gap-8 md:grid-cols-3">
          <div className="obsidian-panel rounded-2xl p-6 text-center">
            <div className="h-10 w-10 rounded-xl bg-indigo-50 text-indigo-700 border border-indigo-200 flex items-center justify-center mx-auto mb-4">
              <Moon className="h-5 w-5" />
            </div>
            <h4 className="text-base font-bold text-[var(--foreground)]">Off-Hours Activity</h4>
            <p className="text-xs text-[var(--text-muted)] mt-2 leading-relaxed">
              Detects unusual surges in midnight or weekend commits, gently suggesting check-ins framed around team wellbeing.
            </p>
          </div>

          <div className="obsidian-panel rounded-2xl p-6 text-center">
            <div className="h-10 w-10 rounded-xl bg-sky-50 text-sky-700 border border-sky-200 flex items-center justify-center mx-auto mb-4">
              <Clock className="h-5 w-5" />
            </div>
            <h4 className="text-base font-bold text-[var(--foreground)]">Focus Time Blocks</h4>
            <p className="text-xs text-[var(--text-muted)] mt-2 leading-relaxed">
              Monitors uninterrupted coding periods between calendar events to safeguard deep engineering flow states.
            </p>
          </div>

          <div className="obsidian-panel rounded-2xl p-6 text-center">
            <div className="h-10 w-10 rounded-xl bg-emerald-50 text-emerald-700 flex items-center justify-center mx-auto mb-4">
              <Activity className="h-5 w-5" />
            </div>
            <h4 className="text-base font-bold text-[var(--foreground)]">Context Switching Index</h4>
            <p className="text-xs text-[var(--text-muted)] mt-2 leading-relaxed">
              Flags when an engineer is juggling 4+ active repositories simultaneously, reducing cognitive overload.
            </p>
          </div>
        </div>
      </Section>

      <FeatureGridSection
        title="Everything in Team Health"
        features={product.features}
        variant="default"
        columns={2}
      />

      <FAQBand
        title="About Team Health"
        variant="sky"
        items={[
          {
            question: "Can an admin see who submitted a specific survey answer?",
            answer:
              "No. Survey answers are anonymous: they are reported only in aggregate, aren't stored with identifying details, and aren't linked to individual performance or review data.",
          },
          {
            question: "Can teams define custom working agreements?",
            answer:
              "Yes. While we provide standard industry templates (PR size caps, review turnaround times), teams can create custom agreements evaluated against any Evidence Ledger or git metric.",
          },
          {
            question: "Does Team Health send notifications to HR or management?",
            answer:
              "No. Wellbeing nudges and pulse results are shared within the squad itself to facilitate retro discussions, never forwarded to HR as disciplinary reports.",
          },
        ]}
      />

      <PlatformPagination currentSlug="team-health" />

      <ClosingCTABanner
        title="Protect Engineering Sanity"
        accentText="and High Standards"
        subtitle="Empower your team with living working agreements and anonymous developer pulse surveys."
        primaryCta={{ label: "Get Started Free", href: INSTALL_URL }}
        secondaryCta={{ label: "Explore Pricing Plans", href: "/pricing" }}
      />
    </>
  );
}
