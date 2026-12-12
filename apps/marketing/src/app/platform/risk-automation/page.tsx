import type { Metadata } from "next";
import { Section } from "@/components/ui";
import {
  ClosingCTABanner,
  EditorialPageHero,
  FAQBand,
  FeatureGridSection,
  SectionHeader,
} from "@/components/PageBlocks";
import { GsapCascadeGrid, GsapScrambleBadge, GsapTelemetrySignal } from "@/components/GsapMotion";
import { PlatformSubNav, PlatformPagination } from "@/components/PlatformNav";
import { getProduct } from "@/lib/products";
import { INSTALL_URL } from "@/lib/config";
import {
  Workflow,
  Lock,
} from "lucide-react";

export const metadata: Metadata = {
  title: "Risk & Automation — VeriSprint Platform",
  description:
    "Detect silent scope creep, unlinked orphan commits, and stalled reviews before deadlines slip. Safe PR workflow automation with strict branch protection guardrails.",
};

const RADAR_ALERTS = [
  {
    type: "drift",
    severity: "High",
    badgeColor: "bg-rose-50 text-rose-800 border-rose-200",
    title: "Silent Scope Creep Detected on ENG-512",
    meta: "Branch: feat/payment-retry | Ticket: Refactor Stripe Webhooks",
    desc: "PR #318 modified 6 unexpected database migration files (+340 LOC) outside the original payment gateway boundary without an estimate update.",
    action: "Suggested Action: Re-estimate ticket or split DB changes into ENG-513",
  },
  {
    type: "orphan",
    severity: "Medium",
    badgeColor: "bg-amber-50 text-amber-800 border-amber-200",
    title: "Unlinked Orphan Commits (6 Commits)",
    meta: "Author: @alex | Repo: acme/auth-service",
    desc: "Real engineering effort landed on main branch without a Jira or Linear issue link. Effort would otherwise go uncredited in sprint reports.",
    action: "1-Click Retroactive Link: Associate with ENG-520 (OAuth Security)",
  },
  {
    type: "blocker",
    severity: "Low",
    badgeColor: "bg-indigo-50 text-indigo-800 border-indigo-200",
    title: "Stalled Review Bottleneck on PR #284",
    meta: "Waiting on: @marcus | Idle Time: 52 Hours",
    desc: "PR touched core API handlers and has been waiting on first review. Blocker Nudge prepared for #team-core Slack channel.",
    action: "Slack Blocker Nudge Dispatched (gentle ping, not public shame)",
  },
];

const AUTOMATION_RULES = [
  {
    rule: "Auto-Label Missing Tests",
    trigger: "PR changes code paths without touching any test file",
    outcome: "Labels 'missing-tests'",
    safety: "Informs reviewer; does not block PR build",
  },
  {
    rule: "Auto-Label Security Sensitive",
    trigger: "Changes touch auth, billing, payment, secret, or permission paths",
    outcome: "Labels 'needs-security-review'",
    safety: "Flags the PR for a person; your branch protection decides the signoffs",
  },
  {
    rule: "Label Small Non-Functional Changes",
    trigger: "Small change touching only documentation (Markdown, docs/, LICENSE, CHANGELOG)",
    outcome: "Labels 'safe-changes' so a reviewer can prioritise it",
    safety: "Never approves: approval always comes from a person",
  },
];

export default function RiskAutomationPage() {
  const product = getProduct("risk-automation")!;

  return (
    <>
      <PlatformSubNav />

      <EditorialPageHero
        eyebrow="Product 2 of 4 — Early Warning & Safe Automation"
        title="Risk &"
        accentText="Automation"
        subtitle="Catches the invisible failure modes no status meeting surfaces — quietly grown scope, unlinked work, stalled reviews — before they become missed deadlines, while automating PR busywork safely."
        media={{
          src: "/images/risk-automation-visual.jpg",
          alt: "Concentric matte off-white rings framing a mineral-teal optical sensor with an amber anomaly pin",
          caption: "Early Anomaly Sensor",
        }}
        stat={{
          eyebrow: "Real-Time Risk Detectors",
          value: "3 Watchers",
          note: "Continuous detectors watching every git push: drift, orphan work, and stalled PR reviews.",
        }}
        primaryCta={{ label: "Enable Risk Detectors", href: INSTALL_URL }}
        secondaryCta={{ label: "Inspect Live Risk Radar ↓", href: "#radar-feed" }}
      />

      {/* Interactive Risk Radar Feed */}
      <Section variant="sky" id="radar-feed" className="border-b border-[var(--line)]">
        <div className="mx-auto max-w-5xl mb-14">
          <GsapTelemetrySignal
            title="Proactive Anomaly Detection Loop"
            caption="Continuous Drift & Orphan Signal"
            stages={[
              { code: "01 DRIFT", label: "Scope Expansion", detail: "Compares new diff modules against baseline ticket criteria." },
              { code: "02 ORPHAN", label: "Unlinked Work", detail: "Catches substantial refactoring landing outside any tracked sprint." },
              { code: "03 ROUTE", label: "History Owner", detail: "Scores git blame depth to suggest qualified file reviewers." },
              { code: "04 NUDGE", label: "Calm Escalation", detail: "Posts actionable triage context before standup deadlines." },
            ]}
          />
        </div>
        <SectionHeader
          eyebrow="Early Warning System"
          title="The Proactive"
          accentText="Risk Radar Feed"
          subtitle="Surfaces hidden risks days before standup retrospectives. Here is what an active sprint feed looks like:"
        />

        <GsapCascadeGrid className="mx-auto max-w-5xl space-y-5">
          {RADAR_ALERTS.map((alert) => (
            <div key={alert.title} className="obsidian-panel rounded-2xl p-6 md:p-7 shadow-sm hover:border-brand/40 transition-all">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-[var(--line)]/60">
                <div className="flex items-center gap-3">
                  <span className={`text-xs font-mono font-bold border rounded-md px-2.5 py-0.5 ${alert.badgeColor}`}>
                    {alert.severity} Priority
                  </span>
                  <h3 className="text-base font-bold text-[var(--foreground)]">{alert.title}</h3>
                </div>
                <GsapScrambleBadge text={alert.meta} className="text-xs font-mono text-[var(--text-dim)]" />
              </div>

              <p className="mt-4 text-sm text-[var(--text-muted)] leading-relaxed">{alert.desc}</p>

              <div className="mt-5 rounded-xl border border-[var(--line)] bg-[var(--background)]/70 p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
                <span className="text-[#014251] font-mono font-semibold">{alert.action}</span>
                <span className="shrink-0 rounded-lg bg-[#eef5f6] border border-[#cde0e4] px-3 py-1.5 font-mono text-xs font-semibold text-[#014251]">
                  1-Click Triage Ready
                </span>
              </div>
            </div>
          ))}
        </GsapCascadeGrid>
      </Section>

      {/* PR AutoRoute & Code Ownership */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <SectionHeader
          eyebrow="Intelligent Routing"
          title="PR AutoRoute:"
          accentText="Real Git History, Not Titles"
          subtitle="Stop routing code reviews to whoever happens to be senior or listed in an outdated CODEOWNERS file. AutoRoute checks who actually committed code to the touched files recently."
        />

        <div className="mx-auto max-w-5xl obsidian-panel rounded-2xl p-8">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-6 border-b border-[var(--line)]">
            <div>
              <span className="text-xs font-mono text-[var(--text-dim)] uppercase">Pull Request #412</span>
              <h3 className="text-xl font-bold text-[var(--foreground)] mt-1">Refactor Redis Distributed Lock Pipeline</h3>
            </div>
            <span className="rounded-full bg-[#eef5f6] border border-[#cde0e4] px-3 py-1 text-xs font-mono text-[#014251] font-bold">
              Suggested Reviewers (Evidence Context Match)
            </span>
          </div>

          <div className="mt-6 grid gap-4 sm:grid-cols-2">
            <div className="rounded-xl border border-[var(--line)] bg-[var(--background)]/60 p-5 flex items-start gap-4">
              <div className="h-10 w-10 rounded-full bg-brand/20 text-[#014251] font-bold flex items-center justify-center shrink-0">
                SC
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h4 className="text-sm font-bold text-[var(--foreground)]">@sarah (Staff Eng)</h4>
                  <span className="text-[10px] font-mono text-emerald-800 bg-emerald-50 px-1.5 py-0.5 rounded">
                    94% File Match
                  </span>
                </div>
                <p className="text-xs text-[var(--text-muted)] mt-1">
                  Authored 14 of the last 18 commits in `internal/lock/redis.go`. Deepest architectural context.
                </p>
              </div>
            </div>

            <div className="rounded-xl border border-[var(--line)] bg-[var(--background)]/60 p-5 flex items-start gap-4">
              <div className="h-10 w-10 rounded-full bg-indigo-50 text-indigo-800 border border-indigo-200 font-bold flex items-center justify-center shrink-0">
                DL
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h4 className="text-sm font-bold text-[var(--foreground)]">@david (Backend Eng)</h4>
                  <span className="text-[10px] font-mono text-indigo-800 bg-indigo-50 border border-indigo-200 px-1.5 py-0.5 rounded">
                    78% File Match
                  </span>
                </div>
                <p className="text-xs text-[var(--text-muted)] mt-1">
                  Recently merged PR #389 adding timeout retries in the same lock manager module.
                </p>
              </div>
            </div>
          </div>
        </div>
      </Section>

      {/* PR Workflow Automation Guardrails */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <SectionHeader
          eyebrow="Safe Automation"
          title="PR Automation with"
          accentText="Strict Guardrails"
          subtitle="Automate labels and safe non-functional changes without ever compromising security or branch protection."
        />

        <GsapCascadeGrid className="mx-auto max-w-5xl space-y-4">
          {AUTOMATION_RULES.map((rule) => (
            <div
              key={rule.rule}
              className="obsidian-panel rounded-2xl p-6 flex flex-col md:flex-row md:items-center justify-between gap-6"
            >
              <div className="max-w-md">
                <div className="flex items-center gap-2">
                  <Workflow className="h-4 w-4 text-[#014251] shrink-0" />
                  <h4 className="text-base font-bold text-[var(--foreground)]">{rule.rule}</h4>
                </div>
                <p className="text-xs text-[var(--text-muted)] mt-1.5">
                  <strong className="text-[var(--foreground)]/80">Trigger:</strong> {rule.trigger}
                </p>
                <p className="text-xs text-[#014251] font-medium mt-1">
                  <strong>Outcome:</strong> {rule.outcome}
                </p>
              </div>

              <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 px-4 py-3 shrink-0 md:max-w-xs">
                <span className="text-[11px] font-mono font-bold text-emerald-700 uppercase block mb-1">
                  Safety Guarantee
                </span>
                <p className="text-xs text-[var(--text-muted)] leading-snug">{rule.safety}</p>
              </div>
            </div>
          ))}
        </GsapCascadeGrid>

        {/* Safety Callout */}
        <div className="mx-auto max-w-5xl mt-8 obsidian-panel rounded-2xl p-6 md:p-8 flex items-start gap-4">
          <div className="h-10 w-10 rounded-xl bg-brand/20 text-[#014251] flex items-center justify-center shrink-0 mt-1">
            <Lock className="h-5 w-5" />
          </div>
          <div>
            <h4 className="text-base font-bold text-[var(--foreground)]">Zero Branch Protection Bypass</h4>
            <p className="mt-2 text-sm text-[var(--text-muted)] leading-relaxed">
              VeriSprint automation can never override GitHub branch protection rules, dismiss required reviews, or bypass mandatory status checks. If a repo requires 2 human approvals, VeriSprint leaves that requirement 100% intact.
            </p>
          </div>
        </div>
      </Section>

      <FeatureGridSection
        title="Everything in Risk & Automation"
        features={product.features}
        variant="default"
        columns={3}
      />

      <FAQBand
        title="About Risk & Automation"
        variant="sky"
        items={[
          {
            question: "Can PR AutoRoute assign reviewers automatically?",
            answer:
              "Yes, if configured. By default it suggests reviewers in the PR comment or Slack notification. When auto-assignment is enabled, it adds requested reviewers directly to the GitHub PR thread.",
          },
          {
            question: "How does the Ticket Drift Detector know scope expanded?",
            answer:
              "When an engineer marks a ticket in progress, VeriSprint scans the ticket acceptance criteria and initial diff. If later commits introduce new database schemas or unrelated services without an updated ticket description or estimate, drift is flagged.",
          },
          {
            question: "Does the Blocker Nudge Bot spam public channels?",
            answer:
              "No. Nudges are sent as direct Slack messages or threaded replies to the assigned reviewer after a customizable idle threshold (default: 36 business hours).",
          },
          {
            question: "What permissions does PR Workflow Automation need?",
            answer:
              "Auto-labeling and auto-reviewing require the GitHub App 'Pull requests: Write' permission. This feature is off by default and requires explicit permission acceptance by a repository administrator.",
          },
        ]}
      />

      <PlatformPagination currentSlug="risk-automation" />

      <ClosingCTABanner
        title="Stop Silent Scope Creep"
        accentText="Before Sprint End"
        subtitle="Turn on continuous risk detection for your connected repositories today."
        primaryCta={{ label: "Connect GitHub Repo", href: INSTALL_URL }}
        secondaryCta={{ label: "Compare Features & Plans", href: "/pricing" }}
      />
    </>
  );
}
