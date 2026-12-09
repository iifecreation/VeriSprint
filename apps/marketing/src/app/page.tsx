import Image from "next/image";
import Link from "next/link";
import { Section, Card, SecondaryButton, FAQSection, TrustBadgeRow, KineticArrow } from "@/components/ui";
import { VisualShowcaseBand } from "@/components/PageBlocks";
import { GsapParallaxFrame } from "@/components/GsapMotion";
import { Reveal, RevealGroup, RevealItem, FadeInOnLoad } from "@/components/Reveal";
import { KineticHeading, AnimatedMetric } from "@/components/KineticText";
import { StickyShowcaseStack, type ShowcaseFeatureItem } from "@/components/StickyShowcaseStack";
import { ProblemGraphic } from "@/components/ProblemIllustrations";
import { HeroParallax } from "@/components/HeroParallax";
import { IntegrationBeams } from "@/components/IntegrationBeams";
import { ConstellationHero } from "@/components/ConstellationHero";
import { ShimmerButton } from "@/components/magicui/shimmer-button";
import { Marquee } from "@/components/magicui/marquee";
import { MagicCard } from "@/components/magicui/magic-card";
import { LiveVerificationShowcase } from "@/components/LiveVerificationShowcase";
import { cardAccent } from "@/lib/palette";
import { INSTALL_URL } from "@/lib/config";
import {
  ShieldCheck,
  Code2,
  Rocket,
  Sparkles,
  GitBranch,
  MessageCircle,
  Ticket,
  Siren,
  Database,
  FileCheck2,
  Landmark,
  ClipboardCheck,
  Building2,
  UserCog,
  GraduationCap,
  Check,
  Minus,
} from "lucide-react";

const INTEGRATIONS = [
  { icon: GitBranch, label: "GitHub" },
  { icon: MessageCircle, label: "Slack" },
  { icon: Ticket, label: "Jira / Linear" },
  { icon: Database, label: "pgvector + S3" },
  { icon: Siren, label: "Risk & Drift Alerts" },
  { icon: FileCheck2, label: "Stripe / Paystack" },
];

const PROBLEMS: { variant: "tangle" | "score" | "audit"; title: string; body: string }[] = [
  {
    variant: "tangle",
    title: "Status is self-reported",
    body: "A standup update or a \"Done\" ticket is a claim, not a fact — and by the time it's wrong, it's expensive to find out.",
  },
  {
    variant: "score",
    title: "Scores are a black box",
    body: "Most engineering-analytics tools show you a number with no way to check it. If you can't see the evidence, you're back to trusting a claim.",
  },
  {
    variant: "audit",
    title: "Audits start from zero",
    body: "Cost capitalization, investor updates, client billing — every one of them means someone manually reconstructing what actually happened, again.",
  },
];

const PILLARS = [
  { icon: ShieldCheck, title: "Evidence-first judgment", body: "Every score is traceable to cited evidence (tests, call graph, TODOs, acceptance-criteria match) — inspectable, not a black box. Click a score, see exactly why." },
  { icon: Code2, title: "Developer-first framing", body: "Saves developers time first, with auto-drafted standups and onboarding docs. Verification for PMs is a byproduct of a tool developers actually want to use, not a surveillance layer imposed on them." },
  { icon: Rocket, title: "Outward-facing, not just internal", body: "The same engine faces clients (agency proof-of-work portal), investors (update generator), and new hires (onboarding docs) — audiences the engineering-intelligence category never touches." },
  { icon: Sparkles, title: "Narrow, fast, self-serve", body: "No sales call, no multi-week rollout, no dedicated implementation team. Connect a repo and see your first Evidence Ledger the same day." },
];

const PERSONAS = [
  { icon: Landmark, role: "Founders & Execs", need: "Know if progress is real before the next investor update, without pulling an engineer off real work to translate it for you.", feature: "Investor Update Generator" },
  { icon: ClipboardCheck, role: "Product Managers", need: "Verify standup claims without learning to read a diff yourself — the evidence is already summarized in plain English.", feature: "Claimed vs Shipped & Risk Radar" },
  { icon: Building2, role: "Agency Owners", need: "Prove billed hours match real delivered work, with a link a client can check any time — no codebase access required.", feature: "Client Proof-of-Work Portal" },
  { icon: UserCog, role: "Engineering Managers", need: "Spot stuck work and team health signals before they become a missed deadline, not after.", feature: "Blocker Nudge Bot & DORA Panel" },
  { icon: Code2, role: "Developers", need: "Stop re-explaining work in every standup; get credit for real progress automatically, and see the exact same evidence a PM sees about you.", feature: "Auto-Drafted Standups" },
  { icon: GraduationCap, role: "New Hires", need: "Understand an unfamiliar codebase fast, from docs generated off what actually changed recently and why.", feature: "Onboarding Doc Generator" },
];

const STEPS = [
  {
    title: "Connect a repo",
    body: "Install the GitHub App — ingestion uses read-only scopes (Contents, Metadata, Pull requests). Its optional PR workflow automation also requests Pull requests and Issues write, for auto-labeling and doc-review comments only; analysis never needs write access.",
    metric: "Read-by-default",
    metricLabel: "GitHub App scopes",
    image: "/images/pipeline-architecture.jpg",
    alt: "Sequential studio pipeline blocks moving along a precision metallic rail",
  },
  {
    title: "Every commit becomes evidence",
    body: "Each diff is checked for tests added, TODOs, dead code, and call-graph context — logged as a structured, inspectable Evidence Item, not a one-line summary.",
    metric: "Cited",
    metricLabel: "Every judgment, traceable",
    image: "/images/hero-evidence-sculpture.jpg",
    alt: "Frosted-glass triangular prisms framing a mineral-teal verification core",
  },
  {
    title: "A real Confidence Score",
    body: "Tickets get a 0–100 score computed deterministically from their own Evidence Ledger, with the plain-English rationale always visible next to the number.",
    metric: "0–100",
    metricLabel: "Formula-backed & auditable",
    image: "/images/claimed-vs-shipped-visual.jpg",
    alt: "Optical alignment prism reconciling claimed tickets against delivered code",
  },
];

const FEATURES: ShowcaseFeatureItem[] = [
  {
    iconKey: "verification",
    title: "The Verification Engine",
    eyebrow: "Product 1 of 6 • Foundation",
    body: "Turns raw commits into an inspectable Evidence Ledger, deterministic 0–100 Confidence Scores, Code Health Signals, Code Provenance, and constructive Claimed vs. Shipped reconciliation.",
    highlights: ["Evidence Ledger", "Confidence Score", "Claimed vs. Shipped", "Code Provenance", "Code Health"],
    href: "/platform/verification-engine",
  },
  {
    iconKey: "intelligence",
    title: "Team Intelligence",
    eyebrow: "Product 2 of 6 • Metrics & Forecasting",
    body: "The DORA, Git efficiency, investment allocation, OKR goals, cost capitalization, AI tool spend ROI, and delivery forecast engine — computed from the exact same verified commits.",
    highlights: ["DORA Panel", "Git Efficiency", "Investment Allocation", "Cost Capitalization", "Delivery Forecast", "Team Goals"],
    href: "/platform/team-intelligence",
  },
  {
    iconKey: "risk",
    title: "Risk & Automation",
    eyebrow: "Product 3 of 6 • Early Warning & PR Workflows",
    body: "Surfaces silent scope creep, unlinked orphan commits, stalled PR reviews, and anomalous activity drops — plus safe PR labeling, auto-approval on trivial docs/tests, and file-history reviewer routing.",
    highlights: ["Ticket Drift Detector", "Orphan Commits", "Risk Radar", "Blocker Nudge Bot", "PR AutoRoute", "PR Workflow Automation"],
    href: "/platform/risk-automation",
  },
  {
    iconKey: "reporting",
    title: "Communication & Reporting",
    eyebrow: "Product 4 of 6 • AI Chat, MCP & Portals",
    body: "The single Evidence Ledger translated for every stakeholder: AI Repo Chat with diff citations, Claude & Cursor MCP server, Client Proof-of-Work Portals, standup drafts, and investor updates.",
    highlights: ["AI Repo Chat", "MCP Server", "Client Proof Portal", "Auto Standups", "Investor Updates", "Onboarding Docs"],
    href: "/platform/reporting",
  },
  {
    iconKey: "health",
    title: "Team Health",
    eyebrow: "Product 5 of 6 • Developer Experience",
    body: "Short, strictly anonymous pulse surveys paired with team-authored Working Agreements (PR size caps, review SLAs) tracked automatically against real delivery telemetry.",
    highlights: ["Anonymous Pulse Surveys", "Working Agreements", "Friction Correlation"],
    href: "/platform/team-health",
  },
  {
    iconKey: "enterprise",
    title: "Enterprise & Compliance",
    eyebrow: "Product 6 of 6 • Governance & Private AI",
    body: "Built for strict security reviews with OIDC SSO & SCIM provisioning, 5-role RBAC, exportable audit logs, open integration scaffolding, and private VPC / on-premise LLM routing.",
    highlights: ["OIDC SSO + SCIM", "Audit Trail Exports", "5-Role RBAC", "Private / On-Prem LLM", "Open Integrations"],
    href: "/platform/enterprise",
  },
];

const COMPARISON_MATRIX = [
  { feature: "Evidence-first verification (Commit ↔ Ticket)", vs: true, jelly: false, linear: false, gitclear: false, swarmia: false, allstacks: false },
  { feature: "AI Repo Chat", vs: true, jelly: false, linear: false, gitclear: false, swarmia: false, allstacks: false },
  { feature: "Client Proof-of-Work Portal", vs: true, jelly: false, linear: false, gitclear: false, swarmia: false, allstacks: false },
  { feature: "Investor Update Generator", vs: true, jelly: false, linear: false, gitclear: false, swarmia: false, allstacks: false },
  { feature: "Onboarding Doc Generator", vs: true, jelly: false, linear: false, gitclear: false, swarmia: false, allstacks: false },
  { feature: "Multi-Repo / Monorepo Intelligence", vs: true, jelly: false, linear: false, gitclear: false, swarmia: false, allstacks: false },
  { feature: "Ticket Drift & Orphan Commit Detectors", vs: true, jelly: false, linear: false, gitclear: false, swarmia: false, allstacks: false },
  { feature: "Investment Allocation", vs: true, jelly: true, linear: false, gitclear: false, swarmia: false, allstacks: false },
  { feature: "Cost Capitalization Report", vs: true, jelly: true, linear: false, gitclear: false, swarmia: false, allstacks: true },
  { feature: "SSO (OIDC) + SCIM Provisioning", vs: true, jelly: true, linear: false, gitclear: false, swarmia: false, allstacks: false },
  { feature: "DORA Metrics Panel", vs: true, jelly: false, linear: true, gitclear: false, swarmia: false, allstacks: false },
  { feature: "Team Goals & Targets", vs: true, jelly: false, linear: true, gitclear: false, swarmia: false, allstacks: false },
  { feature: "Blocker Nudge Bot", vs: true, jelly: false, linear: true, gitclear: false, swarmia: false, allstacks: false },
  { feature: "PR AutoRoute (reviewer assignment)", vs: true, jelly: false, linear: true, gitclear: false, swarmia: false, allstacks: false },
  { feature: "AI Contribution Tracker", vs: true, jelly: false, linear: true, gitclear: true, swarmia: true, allstacks: false },
  { feature: "Code Health Signals", vs: true, jelly: false, linear: false, gitclear: true, swarmia: false, allstacks: false },
  { feature: "Visual Changelog", vs: true, jelly: false, linear: false, gitclear: true, swarmia: false, allstacks: false },
  { feature: "Private / On-Prem LLM Option", vs: true, jelly: false, linear: false, gitclear: true, swarmia: false, allstacks: false },
  { feature: "Pulse Surveys", vs: true, jelly: false, linear: false, gitclear: false, swarmia: true, allstacks: false },
  { feature: "Working Agreements", vs: true, jelly: false, linear: false, gitclear: false, swarmia: true, allstacks: false },
  { feature: "Delivery Forecast", vs: true, jelly: false, linear: false, gitclear: false, swarmia: false, allstacks: true },
  { feature: "Risk Radar", vs: true, jelly: false, linear: false, gitclear: false, swarmia: false, allstacks: true },
  { feature: "Value Stream View", vs: true, jelly: false, linear: false, gitclear: false, swarmia: false, allstacks: true },
  { feature: "Open Integration Framework", vs: true, jelly: false, linear: false, gitclear: false, swarmia: false, allstacks: true },
  { feature: "MCP Server (query your evidence from Claude/Cursor)", vs: true, jelly: true, linear: false, gitclear: false, swarmia: false, allstacks: false },
  { feature: "AI Tool Cost Tracking", vs: true, jelly: true, linear: false, gitclear: false, swarmia: false, allstacks: false },
  { feature: "Report Builder (pick-your-sections reports)", vs: true, jelly: true, linear: false, gitclear: false, swarmia: false, allstacks: false },
];

export default function HomePage() {
  return (
    <>
      {/* Editorial Asymmetric Split Hero on Light Paper (Kerny + Oxnod Swiss layout) */}
      <Section
        variant="default"
        className="relative overflow-hidden"
        innerClassName="pt-12 pb-10 sm:pt-16 sm:pb-14"
        background={<ConstellationHero />}
      >
        <div className="grid gap-10 lg:grid-cols-12 lg:items-end">
          {/* Left Copy Column */}
          <div className="lg:col-span-7">
            <KineticHeading
              as="h1"
              immediate
              delay={0.04}
              text="What your team actually shipped —"
              accentText="and proof it happened."
              className="text-4xl font-medium tracking-[-0.04em] text-[#111111] sm:text-6xl lg:text-[72px] !leading-[1.02]"
            />
            <FadeInOnLoad delay={0.14}>
              <p className="mt-6 max-w-xl text-base sm:text-lg text-[#52576b] leading-relaxed">
                VeriSprint reads every commit and pull request in depth and turns raw code activity into a verified,
                plain-language account of what was really built — reconciled against what was claimed in standups,
                tickets, and status updates.
              </p>
            </FadeInOnLoad>
          </div>

          {/* Right Bottom-Anchored Signup Cluster */}
          <div className="lg:col-span-5 lg:pb-1">
            <FadeInOnLoad delay={0.2}>
              <div className="flex flex-col gap-4 rounded-3xl border border-[#e7e9f0] bg-white p-6 shadow-[0_8px_28px_rgba(170,169,193,0.14)]">
                <div className="flex items-center gap-3.5">
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[#014251] text-white">
                    <GitBranch className="h-5 w-5" strokeWidth={2} />
                  </div>
                  <div className="text-sm leading-snug text-[#52576b]">
                    Works directly with{" "}
                    <strong className="block text-[#111111] font-semibold">GitHub, Linear, Jira &amp; Slack</strong>
                  </div>
                </div>

                <div className="flex flex-col gap-2.5 sm:flex-row">
                  <Link href={INSTALL_URL} className="group flex-1">
                    <ShimmerButton className="w-full py-3.5 text-sm sm:text-base">
                      <span>Connect a repo, free</span>
                      <KineticArrow className="h-4 w-4" />
                    </ShimmerButton>
                  </Link>
                  <SecondaryButton href="/how-it-works" className="px-5 py-3.5 text-sm">
                    How it works
                  </SecondaryButton>
                </div>

                <p className="text-xs font-mono text-[#6f7589]">
                  2-day free trial • No credit card • First Evidence Ledger same day
                </p>
              </div>
            </FadeInOnLoad>
          </div>
        </div>
      </Section>

      {/* Saturated Mineral-Teal Showcase Stage (Kerny product-preview framing) */}
      <section className="px-4 pb-16 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-7xl rounded-[32px] sm:rounded-[44px] bg-[#014251] px-4 py-8 sm:px-10 sm:py-14 relative overflow-hidden shadow-[0_24px_70px_-20px_rgba(1,66,81,0.35)]">
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0 opacity-20 [background-image:linear-gradient(to_right,rgba(255,255,255,0.12)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,0.12)_1px,transparent_1px)] [background-size:48px_48px]"
          />
          <div className="relative z-10 mx-auto max-w-5xl">
            <div className="mb-6 flex flex-wrap items-center justify-between gap-3 text-white/90">
              <p className="font-mono text-xs uppercase tracking-widest">Live Verification Workbench</p>
              <div className="flex items-center gap-6 font-mono text-xs text-white/80">
                <span>
                  <AnimatedMetric value={100} suffix="%" className="font-bold text-white" /> traceable
                </span>
                <span>
                  <AnimatedMetric value={0} suffix=" B" className="font-bold text-white" /> model training
                </span>
                <span>
                  &lt; <AnimatedMetric value={450} suffix="ms" className="font-bold text-white" /> SLA
                </span>
              </div>
            </div>
            <HeroParallax>
              <LiveVerificationShowcase />
            </HeroParallax>
          </div>
        </div>
      </section>

      {/* Crisp White Oxnod Capabilities Ticker */}
      <Section variant="default" className="border-y border-[var(--line)] bg-white" innerClassName="py-8">
        <Reveal>
          <p className="mb-5 text-center text-xs font-mono font-semibold uppercase tracking-widest text-[var(--text-dim)]">
            Works with the tools your engineering team runs on
          </p>
          <Marquee durationSeconds={28}>
            {INTEGRATIONS.map((item) => (
              <span
                key={item.label}
                className="flex shrink-0 items-center gap-2.5 rounded-full border border-[var(--line)] bg-[#fafafc] px-4 py-1.5 text-[#52576b]"
              >
                <item.icon className="h-4 w-4 text-[#014251]" strokeWidth={1.85} />
                <span className="whitespace-nowrap text-sm font-medium">{item.label}</span>
              </span>
            ))}
          </Marquee>
        </Reveal>
      </Section>

      {/* Problem Framing with Animated Storytelling Vectors (Kerny problem-section) */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-14">
          <p className="text-xs font-semibold uppercase tracking-widest font-mono text-[#0f766e] mb-3">
            Where &ldquo;basically done&rdquo; breaks down
          </p>
          <KineticHeading
            text="Every status update is a claim."
            accentText="Someone still has to check it."
            className="text-3xl font-semibold tracking-[-0.03em] text-[#111111] sm:text-5xl"
          />
        </Reveal>
        <RevealGroup className="grid gap-6 md:grid-cols-3 mx-auto max-w-6xl">
          {PROBLEMS.map((p) => (
            <RevealItem key={p.title}>
              <MagicCard className="h-full">
                <ProblemGraphic variant={p.variant} />
                <h3 className="text-xl font-semibold text-[#111111] mb-2">{p.title}</h3>
                <p className="text-[var(--text-muted)] leading-relaxed">{p.body}</p>
              </MagicCard>
            </RevealItem>
          ))}
        </RevealGroup>
      </Section>

      {/* High-Contrast Charcoal Sticky-Stacking Feature Showcase (All 6 Products) */}
      <Section variant="dark" allowSticky className="bg-[#181a20] text-white">
        <Reveal className="mx-auto max-w-3xl text-center mb-16">
          <p className="text-xs font-semibold uppercase tracking-widest font-mono text-[#5ed0dc] mb-3">
            Core Capabilities • Six Products
          </p>
          <KineticHeading
            text="All six platform pillars, powered by one"
            accentText="Evidence Ledger."
            accentClassName="text-[#5ed0dc]"
            className="text-3xl font-semibold tracking-[-0.03em] text-white sm:text-5xl"
          />
          <p className="mt-4 text-base sm:text-lg text-[#9aa1b4]">
            Scroll through every product area built on our verification core — 39 capabilities with zero data silos.
          </p>
        </Reveal>

        <StickyShowcaseStack items={FEATURES} />

        <div className="mt-14 flex flex-wrap items-center justify-center gap-4">
          <Link
            href="/features"
            className="group inline-flex items-center gap-2 rounded-full bg-white px-7 py-3 text-sm font-bold text-[#111318] transition-all hover:-translate-y-0.5 hover:bg-[#7ce0eb]"
          >
            <span>Compare all 39 features</span>
            <KineticArrow className="h-4 w-4" />
          </Link>
          <Link
            href="/platform"
            className="inline-flex items-center rounded-full border border-white/20 px-7 py-3 text-sm font-semibold text-white transition-all hover:border-white/40 hover:bg-white/[0.06]"
          >
            View platform architecture
          </Link>
        </div>
      </Section>

      {/* Three Steps Back on Light Paper */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-14">
          <p className="text-xs font-semibold uppercase tracking-widest font-mono text-[#0f766e] mb-3">
            From a git push to a verified score
          </p>
          <KineticHeading
            text="Three steps."
            accentText="Nothing self-reported."
            className="text-3xl font-semibold tracking-[-0.03em] text-[#111111] sm:text-5xl"
          />
        </Reveal>

        <RevealGroup className="grid gap-6 md:grid-cols-3 mx-auto max-w-6xl">
          {STEPS.map((step, i) => (
            <RevealItem key={step.title}>
              <MagicCard className="flex h-full flex-col justify-between overflow-hidden !p-0">
                <div className="border-b border-[var(--line)] bg-[#fafafc]">
                  <GsapParallaxFrame scrubShift={4}>
                    <Image
                      src={step.image}
                      alt={step.alt}
                      width={800}
                      height={560}
                      unoptimized
                      className="h-44 w-full object-cover"
                    />
                  </GsapParallaxFrame>
                </div>
                <div className="flex flex-1 flex-col justify-between p-6">
                  <div>
                    <span className="inline-flex rounded-full border border-[var(--line)] bg-[#fafafc] px-3 py-1 font-mono text-xs font-semibold text-[#014251]">
                      0{i + 1}
                    </span>
                    <h3 className="mt-4 text-3xl font-bold text-[#111111]">{step.metric}</h3>
                    <p className="mt-1 text-xs font-bold uppercase tracking-wider font-mono text-[#0f766e] mb-5">
                      {step.metricLabel}
                    </p>
                  </div>
                  <div>
                    <h4 className="text-lg font-bold text-[#111111]">{step.title}</h4>
                    <p className="mt-2.5 text-sm leading-relaxed text-[var(--text-muted)]">{step.body}</p>
                  </div>
                </div>
              </MagicCard>
            </RevealItem>
          ))}
        </RevealGroup>
      </Section>

      {/* Architectural Visual Proof Band */}
      <VisualShowcaseBand
        eyebrow="Hardware-Grade Architecture"
        title="Inspect every stage,"
        accentText="not just the summary"
        subtitle="VeriSprint treats source verification like precision instrumentation: immutable commit evidence on one side, auditable team velocity, risk radar, and client portals on the other — all backed by a tenant-isolated architecture."
        media={{
          src: "/images/risk-automation-visual.jpg",
          alt: "Concentric matte off-white rings framing a deep mineral-teal optical sensor detecting drift early",
          caption: "Early drift detection & deterministic evidence pipeline",
        }}
        highlights={[
          "Read-only default GitHub scopes",
          "Bring-your-own OpenAI-compatible LLM",
          "Reconciled commit-to-ticket ledger",
          "Signed, revocable client proof links",
        ]}
        cta={{ label: "Explore the full pipeline", href: "/how-it-works" }}
      />

      {/* Integration Flow */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-8">
          <p className="text-xs font-semibold uppercase tracking-widest font-mono text-[#0f766e] mb-3">
            One connection, everywhere it needs to go
          </p>
          <h2 className="text-3xl font-semibold tracking-[-0.03em] text-[#111111] sm:text-5xl">
            From your repo to your whole team&apos;s tools.
          </h2>
        </Reveal>
        <Reveal delay={0.1}>
          <IntegrationBeams />
        </Reveal>
      </Section>

      {/* Differentiation Pillars */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-14">
          <p className="text-xs font-semibold uppercase tracking-widest font-mono text-[#0f766e] mb-3">Why VeriSprint?</p>
          <KineticHeading
            text="Unlike legacy engineering analytics, we verify the"
            accentText="truth."
            className="text-3xl font-semibold tracking-[-0.03em] text-[#111111] sm:text-5xl"
          />
          <p className="mt-5 text-lg text-[var(--text-muted)] leading-relaxed">
            Legacy tools aggregate Git metrics into executive dashboards to track velocity. We inspect every commit and PR to verify whether the work is functionally finished.
          </p>
        </Reveal>

        <RevealGroup className="grid gap-6 md:grid-cols-2 mx-auto max-w-5xl">
          {PILLARS.map((pillar, i) => {
            const accent = cardAccent(i + 2);
            return (
              <RevealItem key={pillar.title}>
                <MagicCard className="flex h-full flex-col">
                  <div className="flex h-full flex-col">
                    <div className={`mb-4 flex h-10 w-10 items-center justify-center rounded-xl ${accent.bg} ${accent.text}`}>
                      <pillar.icon className="h-5 w-5" strokeWidth={2} />
                    </div>
                    <h4 className="text-xl font-bold text-[#111111] mb-2">{pillar.title}</h4>
                    <p className="text-[var(--text-muted)] leading-relaxed flex-1">{pillar.body}</p>
                  </div>
                </MagicCard>
              </RevealItem>
            );
          })}
        </RevealGroup>
      </Section>

      {/* Comparison Matrix */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-4xl text-center mb-14">
          <p className="text-xs font-semibold uppercase tracking-widest font-mono text-[#0f766e] mb-3">Feature Parity</p>
          <h2 className="text-3xl font-semibold tracking-[-0.03em] text-[#111111] sm:text-5xl">
            Everything you need, <br /> none of the fragmentation.
          </h2>
          <p className="mt-5 text-lg text-[var(--text-muted)] leading-relaxed max-w-2xl mx-auto">
            Every headline capability across Jellyfish, LinearB, GitClear, Swarmia, and Allstacks has a real, working
            home here — not a roadmap promise. See <Link href="/features" className="text-[#014251] font-semibold underline">Features</Link>.
          </p>
        </Reveal>

        <Reveal className="mx-auto max-w-6xl overflow-x-auto">
          <table className="w-full text-left border-collapse border border-[var(--line)] rounded-3xl overflow-hidden bg-white shadow-[0_8px_28px_rgba(170,169,193,0.14)]">
            <thead>
              <tr className="bg-[#f4f6fa] border-b border-[var(--line)]">
                <th className="py-4 px-6 font-mono text-sm text-[#52576b] w-1/3">Feature</th>
                <th className="py-4 px-6 font-mono text-sm font-bold text-white bg-[#014251] text-center">VeriSprint</th>
                <th className="py-4 px-4 font-mono text-xs text-[#6f7589] text-center">Jellyfish</th>
                <th className="py-4 px-4 font-mono text-xs text-[#6f7589] text-center">LinearB</th>
                <th className="py-4 px-4 font-mono text-xs text-[#6f7589] text-center">GitClear</th>
                <th className="py-4 px-4 font-mono text-xs text-[#6f7589] text-center">Swarmia</th>
                <th className="py-4 px-4 font-mono text-xs text-[#6f7589] text-center">Allstacks</th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-[var(--line)]">
              {COMPARISON_MATRIX.map((row) => (
                <tr key={row.feature} className="hover:bg-[#fafafc] transition-colors">
                  <td className="py-3.5 px-6 text-sm text-[#111111] font-medium">{row.feature}</td>
                  <td className="py-3.5 px-6 text-center border-x border-[#014251]/15 bg-[#eef5f6]">
                    {row.vs ? <Check className="mx-auto h-4 w-4 text-[#014251]" strokeWidth={2.5} /> : <Minus className="mx-auto h-4 w-4 text-[#6f7589]" />}
                  </td>
                  <td className="py-3.5 px-4 text-center text-[#6f7589]">{row.jelly ? <Check className="mx-auto h-4 w-4 text-emerald-600" /> : <Minus className="mx-auto h-4 w-4 opacity-40" />}</td>
                  <td className="py-3.5 px-4 text-center text-[#6f7589]">{row.linear ? <Check className="mx-auto h-4 w-4 text-emerald-600" /> : <Minus className="mx-auto h-4 w-4 opacity-40" />}</td>
                  <td className="py-3.5 px-4 text-center text-[#6f7589]">{row.gitclear ? <Check className="mx-auto h-4 w-4 text-emerald-600" /> : <Minus className="mx-auto h-4 w-4 opacity-40" />}</td>
                  <td className="py-3.5 px-4 text-center text-[#6f7589]">{row.swarmia ? <Check className="mx-auto h-4 w-4 text-emerald-600" /> : <Minus className="mx-auto h-4 w-4 opacity-40" />}</td>
                  <td className="py-3.5 px-4 text-center text-[#6f7589]">{row.allstacks ? <Check className="mx-auto h-4 w-4 text-emerald-600" /> : <Minus className="mx-auto h-4 w-4 opacity-40" />}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Reveal>
      </Section>

      {/* Personas */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-14">
          <h2 className="text-3xl font-semibold tracking-[-0.03em] text-[#111111] sm:text-5xl">Built for your role</h2>
          <p className="mt-4 text-lg text-[var(--text-muted)]">Verification that serves the whole team, not just the VP of Engineering.</p>
        </Reveal>
        <RevealGroup className="grid gap-6 md:grid-cols-3 lg:grid-cols-6 mx-auto max-w-7xl">
          {PERSONAS.map((p, i) => {
            const accent = cardAccent(i);
            return (
              <RevealItem key={p.role}>
                <Card className={`border-t-2 flex h-full flex-col p-6 ${accent.border}`}>
                  <div className={`mb-3 flex h-10 w-10 items-center justify-center rounded-xl ${accent.bg} ${accent.text}`}>
                    <p.icon className="h-5 w-5" strokeWidth={2} />
                  </div>
                  <h3 className="text-base font-bold text-[#111111] mb-2">{p.role}</h3>
                  <p className="text-xs text-[var(--text-muted)] mb-6 flex-1 leading-relaxed">{p.need}</p>
                  <div className="pt-3 border-t border-[var(--line)] mt-auto">
                    <p className="text-[10px] font-semibold text-[var(--text-dim)] uppercase mb-1">Key Feature</p>
                    <p className="text-xs font-bold text-[#014251]">{p.feature}</p>
                  </div>
                </Card>
              </RevealItem>
            );
          })}
        </RevealGroup>
      </Section>

      {/* Why evidence, not testimonials */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center">
          <p className="text-xs font-semibold uppercase tracking-widest font-mono text-[#0f766e] mb-3">Why no testimonials here</p>
          <h2 className="text-3xl font-semibold tracking-[-0.03em] text-[#111111] sm:text-5xl">
            We ask you to trust the evidence, <br className="hidden sm:block" /> not our word.
          </h2>
          <p className="mt-6 text-lg text-[var(--text-muted)] leading-relaxed">
            VeriSprint is early — a small, independent project, not an established company with a customer roster to
            quote. A product built around &ldquo;verify, don&apos;t just believe the claim&rdquo; would be
            undermining its own point by asking you to take an unverifiable testimonial on faith instead.
          </p>
        </Reveal>
        <Reveal delay={0.15} className="mx-auto mt-12 max-w-4xl">
          <TrustBadgeRow
            items={[
              "Read-only ingestion — write scopes only for optional PR automation; verify in GitHub's own permission screen",
              "Every score links back to its evidence — verify in your own dashboard",
              "2-day free trial, no card required — verify in 5 minutes",
            ]}
          />
        </Reveal>
      </Section>

      {/* FAQ */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-12">
          <p className="text-xs font-semibold uppercase tracking-widest font-mono text-[#0f766e] mb-3">Questions</p>
          <h2 className="text-3xl font-semibold tracking-[-0.03em] text-[#111111] sm:text-5xl">Before you connect a repo</h2>
        </Reveal>
        <Reveal>
          <FAQSection
            items={[
              {
                question: "Can VeriSprint push code, merge PRs, or change repo settings?",
                answer: "Core ingestion only uses Contents (read), Metadata (read), and Pull Requests (read). Optional PR workflow automation requests Pull Requests and Issues write for auto-labeling and doc-review comments only.",
              },
              {
                question: "Will this feel like surveillance to my developers?",
                answer: "It's built specifically to avoid that: every developer sees the exact same Evidence Ledger and dashboard that gets shown about their own work — two-way transparency by default, not a manager-only view. Mismatches are always phrased as questions, never accusations.",
              },
              {
                question: "Does VeriSprint train an AI model on our code?",
                answer: "No. Diffs are sent to the configured LLM provider (Claude API by default) for that one analysis call and are not used to train any model. If your policy doesn't allow sending code to a third-party API at all, point VeriSprint at a self-hosted, OpenAI-compatible model instead — see Security.",
              },
              {
                question: "What happens on the Free trial?",
                answer: "2 days with one connected repo, the full Evidence Ledger and Confidence Score pipeline, claimed-vs-shipped reconciliation, auto-drafted standups, and the Client Proof-of-Work Portal — no credit card to start. See Pricing for what each paid tier adds after the trial ends.",
              },
              {
                question: "How is this different from Jellyfish, LinearB, GitClear, Swarmia, or Allstacks?",
                answer: "Those tools aggregate Git metrics into dashboards that track activity and velocity. VeriSprint inspects diffs to verify whether the work is functionally complete — then reconciles that against what was claimed in a ticket or standup.",
              },
            ]}
          />
        </Reveal>
      </Section>

      {/* Bold Saturated Closing Banner (Kerny closing-section energy) */}
      <section className="px-4 py-16 sm:px-6 lg:px-8">
        <Reveal className="mx-auto max-w-6xl rounded-[36px] sm:rounded-[48px] bg-[#014251] px-6 py-20 sm:px-14 text-center text-white shadow-[0_28px_70px_-20px_rgba(1,66,81,0.4)]">
          <KineticHeading
            text="Ship proof,"
            accentText="not status theater."
            accentClassName="text-[#7ce0eb]"
            className="text-4xl font-semibold tracking-[-0.03em] text-white sm:text-6xl mb-6 leading-tight"
          />
          <p className="text-lg sm:text-xl text-white/80 mb-10 max-w-2xl mx-auto leading-relaxed">
            Ready to see what your team actually shipped? Start your free trial today and get your first Evidence Ledger in minutes.
          </p>
          <Link href={INSTALL_URL} className="group inline-block">
            <ShimmerButton background="#ffffff" shimmerColor="rgba(1, 66, 81, 0.25)" className="text-base sm:text-lg px-10 py-3.5 !text-[#014251] font-bold shadow-lg">
              <span>Start for free</span>
              <KineticArrow className="h-4 w-4" />
            </ShimmerButton>
          </Link>
        </Reveal>
      </section>
    </>
  );
}
