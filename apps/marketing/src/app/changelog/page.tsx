import type { Metadata } from "next";
import { Section } from "@/components/ui";
import { EditorialPageHero, ClosingCTABanner } from "@/components/PageBlocks";
import { PipelineTimeline } from "@/components/PipelineTimeline";
import { INSTALL_URL } from "@/lib/config";
import { Rocket, TrendingUp, Sparkles } from "lucide-react";

export const metadata: Metadata = { title: "Changelog — VeriSprint" };

const RELEASES = [
  {
    version: "v3.0 — Growth & Enterprise Expansion",
    icon: Rocket,
    accentBg: "bg-violet-50 ring-1 ring-violet-200",
    accentText: "text-violet-800",
    items: [
      "Client Proof-of-Work Portal (white-labeled) and Investor Update Generator",
      "Confidence-Weighted Burndown and Statistical Delivery Forecasts",
      "Onboarding Doc Generator and Async Standup Replacements",
      "Multi-repo/monorepo intelligence and Value Stream Mapping",
      "Cost Capitalization Reports (audit-ready R&D spend)",
      "Enterprise SSO (OIDC) + SCIM, Compliance & Audit Trail mode, and Private/On-Prem LLM options",
      "PR AutoRoute (policy-based reviewer assignment) and Pulse Surveys",
    ],
  },
  {
    version: "v2.0 — Early Paid Tier",
    icon: TrendingUp,
    accentBg: "bg-teal-50 ring-1 ring-teal-200",
    accentText: "text-teal-800",
    items: [
      "AI Repo Chat: Ask your codebase questions, answered with real citations",
      "Sprint rollups, visual changelogs, and Slack/email digests",
      "Ticket Drift Detector, Orphan Commit Detector, and Risk Radar",
      "DORA Metrics Panel and Team Goals benchmarked against history",
      "Blocker Nudge Bot and cross-file impact maps",
      "Code Health Signals and AI Contribution Tracker",
      "Investment Allocation and Team Allocation Dashboards",
      "Ticket sync (Linear and Jira) plus integration configuration scaffolding (PagerDuty, Datadog, Opsgenie)",
    ],
  },
  {
    version: "v1.0 — MVP Launch",
    icon: Sparkles,
    accentBg: "bg-amber-50 ring-1 ring-amber-200",
    accentText: "text-amber-800",
    items: [
      "GitHub connection (OAuth + App install; read-only ingestion scopes, plus write scopes for optional PR workflow automation)",
      "Deep commit/PR analysis with plain-English summaries",
      "Evidence Ledger (cited evidence behind every judgment)",
      "Completion-confidence score per ticket",
      "Auto-drafted standup update and Claimed vs Shipped view",
      "Mismatch alerts (framed as questions) and PM/Developer dashboards",
    ],
  },
];

export default function ChangelogPage() {
  return (
    <>
      <EditorialPageHero
        eyebrow="Release History"
        title="What's"
        accentText="shipped."
        subtitle="We release updates continuously. Here is the major historical log across v1.0 through v3.0."
        primaryCta={{ label: "Connect a repo, free", href: INSTALL_URL }}
        secondaryCta={{ label: "Check platform modules", href: "/platform" }}
        media={{
          src: "/images/platform-ecosystem.jpg",
          alt: "Six interlocking modular VeriSprint product layers across releases v1.0 through v3.0",
          caption: "Continuous Releases • v1.0 → v3.0",
        }}
        stat={{
          eyebrow: "Latest Milestone",
          value: "v3.0 Expansion",
          note: "Client Proof-of-Work Portal, OIDC SSO + SCIM, Value Stream Mapping, and Cost Capitalization.",
        }}
      />
      <Section>
        <div className="mx-auto max-w-3xl">
          <PipelineTimeline
            steps={RELEASES.map((release) => ({
              title: (
                <span className="inline-flex items-center gap-3">
                  <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${release.accentBg} ${release.accentText}`}>
                    <release.icon className="h-4.5 w-4.5" strokeWidth={2} />
                  </span>
                  <span>{release.version}</span>
                </span>
              ),
              body: (
                <ul className="mt-3 space-y-2.5 border-t border-[var(--line)] pt-4">
                  {release.items.map((item) => (
                    <li key={item} className="flex gap-2.5 text-sm text-[var(--text-muted)]">
                      <span className={`mt-0.5 shrink-0 ${release.accentText}`}>●</span>
                      <span className="leading-relaxed">{item}</span>
                    </li>
                  ))}
                </ul>
              ),
            }))}
          />
        </div>
      </Section>

      <ClosingCTABanner
        title="See what's live"
        accentText="on your own code"
        subtitle="Connect any GitHub repository for a free 30-day trial — no credit card required."
        primaryCta={{ label: "Connect GitHub repo", href: INSTALL_URL }}
        secondaryCta={{ label: "View Pricing", href: "/pricing" }}
      />
    </>
  );
}
