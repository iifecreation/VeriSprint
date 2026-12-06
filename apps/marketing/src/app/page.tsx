import Link from "next/link";
import { Section, Card, SecondaryButton, FAQSection, TrustBadgeRow, KineticArrow } from "@/components/ui";
import { Reveal, RevealGroup, RevealItem, FadeInOnLoad } from "@/components/Reveal";
import { KineticHeading, AnimatedMetric } from "@/components/KineticText";
import { AnimatedProgressBar } from "@/components/AnimatedProgressBar";
import { HeroParallax } from "@/components/HeroParallax";
import { IntegrationBeams } from "@/components/IntegrationBeams";
import { ConstellationHero } from "@/components/ConstellationHero";
import { ShimmerButton } from "@/components/magicui/shimmer-button";
import { DotPattern } from "@/components/magicui/dot-pattern";
import { Marquee } from "@/components/magicui/marquee";
import { MagicCard } from "@/components/magicui/magic-card";
import { BorderBeam } from "@/components/magicui/border-beam";
import { LiveVerificationShowcase } from "@/components/LiveVerificationShowcase";
import { cardAccent } from "@/lib/palette";
import { INSTALL_URL } from "@/lib/config";
import {
  ShieldCheck,
  Radar,
  MessagesSquare,
  TrendingUp,
  HelpCircle,
  ScrollText,
  ShieldAlert,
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

const PROBLEMS = [
  {
    icon: HelpCircle,
    title: "Status is self-reported",
    body: "A standup update or a \"Done\" ticket is a claim, not a fact — and by the time it's wrong, it's expensive to find out.",
  },
  {
    icon: ScrollText,
    title: "Scores are a black box",
    body: "Most engineering-analytics tools show you a number with no way to check it. If you can't see the evidence, you're back to trusting a claim.",
  },
  {
    icon: ShieldAlert,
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
  },
  {
    title: "Every commit becomes evidence",
    body: "Each diff is checked for tests added, TODOs, dead code, and call-graph context — logged as a structured, inspectable Evidence Item, not a one-line summary.",
    metric: "Cited",
    metricLabel: "Every judgment, traceable",
  },
  {
    title: "A real Confidence Score",
    body: "Tickets get a 0–100 score computed deterministically from their own Evidence Ledger, with the plain-English rationale always visible next to the number.",
    metric: "0–100",
    metricLabel: "Formula-backed & auditable",
  },
];

const FEATURES = [
  {
    icon: ShieldCheck,
    title: "Confidence Score",
    body: "A transparent 0–100 score per ticket computed from that ticket's own Evidence Ledger — with the evidence and formula breakdown always one click away.",
    mock: { label: "ENG-409", value: "90 / 100", note: "tests added, call-graph wired, SHA-256 hashed", progress: 90 },
    href: undefined,
  },
  {
    icon: Radar,
    title: "Claimed vs. Shipped",
    body: "Flags mismatches as questions, never accusations — 'ENG-123 is marked Done — I don't see tests added yet, did those land under a different commit?'",
    mock: { label: "ENG-123", value: "Flagged", note: "tests missing — landed under a different commit?", progress: 42 },
    href: "/features/claimed-vs-shipped",
  },
  {
    icon: MessagesSquare,
    title: "AI Repo Chat",
    body: "Ask your codebase a plain question — 'did we ship the checkout redesign this week?' — answered with pgvector semantic retrieval and real diff citations.",
    mock: { label: "Query", value: "6 commits", note: "PR #412 merged Thu · 3 file citations", progress: 100 },
    href: undefined,
  },
  {
    icon: TrendingUp,
    title: "Confidence-Weighted Burndown",
    body: "A sprint burndown built from real Confidence Score history instead of self-reported percentages — a materially more honest read on sprint reality.",
    mock: { label: "Sprint 12", value: "68% verified", note: "confidence-weighted, not self-reported", progress: 68 },
    href: undefined,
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
      {/* Hero Section */}
      <Section
        variant="default"
        className="border-b border-[var(--line)] relative overflow-hidden"
        innerClassName="pt-14 pb-20 sm:pt-20 sm:pb-24"
        background={
          <>
            <ConstellationHero />
            <DotPattern className="opacity-25 text-[var(--accent-neon)]" />
          </>
        }
      >
        <div className="mx-auto max-w-4xl text-center relative z-20">
          <FadeInOnLoad delay={0.04}>
            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-[var(--accent-neon)]/30 bg-[var(--accent-neon)]/10 px-4 py-1.5 font-mono text-xs font-semibold text-[var(--accent-text-safe)] shadow-[0_0_24px_rgba(79,184,196,0.16)]">
              <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
              <span>EVIDENCE-BACKED ENGINEERING INTELLIGENCE</span>
            </div>
          </FadeInOnLoad>
          <KineticHeading
            as="h1"
            immediate
            delay={0.08}
            text="What your team actually shipped —"
            accentText="and proof it happened."
            className="text-5xl font-extrabold tracking-tight text-[#eef5f5] sm:text-7xl !leading-[1.08]"
          />
          <FadeInOnLoad delay={0.18}>
            <p className="mx-auto mt-8 max-w-2xl text-lg sm:text-xl text-[var(--text-muted)] leading-relaxed">
              VeriSprint reads every commit and pull request in depth and turns raw code activity into a verified,
              plain-language account of what was really built — reconciled against what was claimed in standups,
              tickets, and status updates.
            </p>
          </FadeInOnLoad>
          <FadeInOnLoad delay={0.24}>
            <div className="mt-10 flex flex-col items-center justify-center gap-4 sm:flex-row relative z-20">
              <Link href={INSTALL_URL} className="group w-full sm:w-auto">
                <ShimmerButton
                  background="linear-gradient(135deg, #6ad0db, #2f8b95)"
                  className="w-full text-base sm:text-lg text-[#04201f] font-bold shadow-[0_0_50px_rgba(79,184,196,0.35)]"
                >
                  <span>Connect a repo, free</span>
                  <KineticArrow className="h-4 w-4" />
                </ShimmerButton>
              </Link>
              <SecondaryButton href="/how-it-works" className="w-full sm:w-auto text-base sm:text-lg px-9 py-3.5">
                See how it works
              </SecondaryButton>
            </div>
            <p className="mt-5 text-sm text-[var(--text-dim)]">
              2-day free trial • No credit card • First Evidence Ledger the same day you connect
            </p>
            <div className="mx-auto mt-10 grid max-w-2xl grid-cols-3 gap-3 sm:gap-4">
              <div className="obsidian-panel rounded-2xl px-4 py-3 text-center">
                <p className="font-mono text-xl font-extrabold text-[var(--foreground)] sm:text-2xl">
                  <AnimatedMetric value={100} suffix="%" />
                </p>
                <p className="mt-0.5 text-[11px] font-medium text-[var(--text-dim)]">Traceable to diffs</p>
              </div>
              <div className="obsidian-panel rounded-2xl px-4 py-3 text-center">
                <p className="font-mono text-xl font-extrabold text-[var(--accent-text-safe)] sm:text-2xl">
                  <AnimatedMetric value={0} suffix=" B" />
                </p>
                <p className="mt-0.5 text-[11px] font-medium text-[var(--text-dim)]">Used to train models</p>
              </div>
              <div className="obsidian-panel rounded-2xl px-4 py-3 text-center">
                <p className="font-mono text-xl font-extrabold text-[var(--foreground)] sm:text-2xl">
                  &lt; <AnimatedMetric value={450} suffix="ms" />
                </p>
                <p className="mt-0.5 text-[11px] font-medium text-[var(--text-dim)]">Webhook verification</p>
              </div>
            </div>
          </FadeInOnLoad>
        </div>

        {/* Interactive Live Verification Workbench */}
        <HeroParallax className="mx-auto mt-16 max-w-5xl relative z-10">
          <LiveVerificationShowcase />
        </HeroParallax>
      </Section>

      {/* Works-with marquee */}
      <Section variant="default" className="border-b border-[var(--line)] bg-[#080f12] py-10" innerClassName="py-10">
        <Reveal>
          <p className="mb-6 text-center text-xs font-mono font-semibold uppercase tracking-wider text-[var(--text-dim)]">
            Works with the tools your engineering team runs on
          </p>
          <Marquee durationSeconds={26}>
            {INTEGRATIONS.map((item) => (
              <span key={item.label} className="flex shrink-0 items-center gap-2.5 rounded-full border border-white/[0.08] bg-white/[0.03] px-4 py-1.5 text-[var(--text-muted)]">
                <item.icon className="h-4 w-4 text-[var(--accent-text-safe)]" strokeWidth={1.85} />
                <span className="whitespace-nowrap text-sm font-medium">{item.label}</span>
              </span>
            ))}
          </Marquee>
        </Reveal>
      </Section>

      {/* Problem framing */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-14">
          <p className="text-sm font-semibold uppercase tracking-wider font-mono text-[var(--accent-text-safe)] mb-3">
            Where &ldquo;basically done&rdquo; breaks down
          </p>
          <KineticHeading
            text="Every status update is a claim."
            accentText="Someone still has to check it."
            className="text-4xl font-bold tracking-tight text-[var(--foreground)] sm:text-5xl"
          />
        </Reveal>
        <RevealGroup className="grid gap-6 md:grid-cols-3 mx-auto max-w-6xl">
          {PROBLEMS.map((p, i) => {
            const accent = cardAccent(i);
            return (
              <RevealItem key={p.title}>
                <MagicCard className="h-full">
                  <div className={`mb-4 flex h-11 w-11 items-center justify-center rounded-xl ${accent.bg} ${accent.text}`}>
                    <p.icon className="h-5 w-5" strokeWidth={2} />
                  </div>
                  <h3 className="text-xl font-bold text-[var(--foreground)] mb-2">{p.title}</h3>
                  <p className="text-[var(--text-muted)] leading-relaxed">{p.body}</p>
                </MagicCard>
              </RevealItem>
            );
          })}
        </RevealGroup>
      </Section>

      {/* Integration flow */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-8">
          <p className="text-sm font-semibold uppercase tracking-wider font-mono text-[var(--accent-text-safe)] mb-3">
            One connection, everywhere it needs to go
          </p>
          <h2 className="text-4xl font-bold tracking-tight text-[var(--foreground)] sm:text-5xl">
            From your repo to your whole team&apos;s tools.
          </h2>
        </Reveal>
        <Reveal delay={0.1}>
          <IntegrationBeams />
        </Reveal>
      </Section>

      {/* Sticky Narrative + 3 Steps (Oxnod/Kerny editorial scroll cadence) */}
      <Section variant="sky" className="border-b border-[var(--line)] overflow-x-clip">
        <div className="mx-auto grid max-w-6xl gap-12 lg:grid-cols-12 lg:items-start">
          <div className="lg:col-span-5 lg:sticky lg:top-28">
            <Reveal>
              <p className="text-sm font-semibold uppercase tracking-wider font-mono text-[var(--accent-text-safe)] mb-3">
                From a git push to a verified score
              </p>
              <KineticHeading
                text="Three steps."
                accentText="Nothing self-reported."
                className="text-4xl font-bold tracking-tight text-[var(--foreground)] sm:text-5xl !leading-[1.1]"
              />
              <p className="mt-5 text-base leading-relaxed text-[var(--text-muted)]">
                Zero manual sprint spreadsheets or developer time-tracking forms. Push code like you always do — the
                Evidence Ledger reconciles delivery automatically.
              </p>
              <div className="mt-8">
                <SecondaryButton href="/how-it-works" className="px-6 py-3 text-sm">
                  Explore full pipeline
                  <KineticArrow className="h-3.5 w-3.5" />
                </SecondaryButton>
              </div>
            </Reveal>
          </div>

          <RevealGroup className="grid gap-6 lg:col-span-7">
            {STEPS.map((step, i) => (
              <RevealItem key={step.title}>
                <MagicCard className="relative overflow-hidden">
                  {i === 2 && <BorderBeam size={240} duration={10} />}
                  <div className="flex flex-col justify-between gap-6 sm:flex-row sm:items-start">
                    <div className="sm:max-w-[200px] shrink-0">
                      <span className="inline-flex rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[var(--text-dim)]">
                        Step 0{i + 1}
                      </span>
                      <h3 className="mt-3 text-3xl font-extrabold text-[var(--foreground)]">{step.metric}</h3>
                      <p className="mt-1 text-xs font-bold uppercase tracking-wider font-mono text-[var(--accent-text-safe)]">
                        {step.metricLabel}
                      </p>
                    </div>
                    <div className="flex-1 border-t border-[var(--line)] pt-4 sm:border-l sm:border-t-0 sm:pl-6 sm:pt-0">
                      <h4 className="text-xl font-bold text-[var(--foreground)]">{step.title}</h4>
                      <p className="mt-2.5 text-sm leading-relaxed text-[var(--text-muted)]">{step.body}</p>
                    </div>
                  </div>
                </MagicCard>
              </RevealItem>
            ))}
          </RevealGroup>
        </div>
      </Section>

      {/* Interactive Features Bento */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-16">
          <p className="text-sm font-semibold uppercase tracking-wider font-mono text-[var(--accent-text-safe)] mb-3">
            Core Capabilities
          </p>
          <KineticHeading
            text="Where human insight meets"
            accentText="verifiable telemetry"
            className="text-4xl font-bold tracking-tight text-[var(--foreground)] sm:text-5xl"
          />
        </Reveal>

        <RevealGroup className="grid gap-8 md:grid-cols-2 mx-auto max-w-6xl">
          {FEATURES.map((f, i) => {
            const accent = cardAccent(i);
            return (
              <RevealItem key={f.title}>
                <MagicCard className="p-0 flex h-full flex-col">
                  <div className="p-8 pb-0">
                    <div className={`mb-4 flex h-11 w-11 items-center justify-center rounded-xl ${accent.bg} ${accent.text}`}>
                      <f.icon className="h-5 w-5" strokeWidth={2} />
                    </div>
                    <h3 className="text-2xl font-bold text-[var(--foreground)] mb-3">{f.title}</h3>
                    <p className="text-[var(--text-muted)] leading-relaxed">{f.body}</p>
                    {f.href && (
                      <Link href={f.href} className="mt-3 inline-block text-sm font-semibold text-[var(--accent-text-safe)] hover:underline">
                        Learn more →
                      </Link>
                    )}
                  </div>
                  <div className="mt-8 flex-1 px-6 pt-4 pb-0 relative overflow-hidden flex items-end justify-center min-h-[195px]">
                    <div className="w-full rounded-t-2xl border border-b-0 border-white/15 bg-[#060b0d]/95 p-5 font-mono text-xs shadow-2xl transition-transform duration-300 group-hover:-translate-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="text-[var(--text-dim)] uppercase tracking-wider">{f.mock.label}</span>
                        <span className={`rounded-full px-2.5 py-0.5 font-bold ${accent.bg} ${accent.text}`}>{f.mock.value}</span>
                      </div>
                      <AnimatedProgressBar progress={f.mock.progress} />
                      <div className="mt-3 flex items-start gap-2 text-[var(--text-muted)]">
                        <Check className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${accent.text}`} />
                        <span>{f.mock.note}</span>
                      </div>
                    </div>
                  </div>
                </MagicCard>
              </RevealItem>
            );
          })}
        </RevealGroup>
      </Section>

      {/* Differentiation Pillars */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-16">
          <p className="text-sm font-semibold uppercase tracking-wider font-mono text-[var(--accent-text-safe)] mb-3">Why VeriSprint?</p>
          <h2 className="text-4xl font-bold tracking-tight text-[var(--foreground)] sm:text-5xl">
            Unlike legacy engineering intelligence tools, we verify the <span className="text-brand">truth</span>.
          </h2>
          <p className="mt-6 text-lg text-[var(--text-muted)] leading-relaxed">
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
                    <h4 className="text-xl font-bold text-[var(--foreground)] mb-2">{pillar.title}</h4>
                    <p className="text-[var(--text-muted)] leading-relaxed flex-1">{pillar.body}</p>
                  </div>
                </MagicCard>
              </RevealItem>
            );
          })}
        </RevealGroup>
      </Section>

      {/* Comparison Matrix */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-4xl text-center mb-16">
          <p className="text-sm font-semibold uppercase tracking-wider font-mono text-[var(--accent-text-safe)] mb-3">Feature Parity</p>
          <h2 className="text-4xl font-bold tracking-tight text-[var(--foreground)] sm:text-5xl">
            Everything you need, <br /> none of the fragmentation.
          </h2>
          <p className="mt-6 text-lg text-[var(--text-muted)] leading-relaxed max-w-2xl mx-auto">
            Every headline capability across Jellyfish, LinearB, GitClear, Swarmia, and Allstacks has a real, working
            home here — not a roadmap promise. See <Link href="/features" className="text-[var(--accent-text-safe)] underline">Features</Link>.
          </p>
        </Reveal>

        <Reveal className="mx-auto max-w-6xl overflow-x-auto">
          <table className="w-full text-left border-collapse border border-[var(--line)] rounded-2xl overflow-hidden shadow-[0_0_50px_rgba(79,184,196,0.12)]">
            <thead>
              <tr className="bg-[#0a1316] border-b border-[var(--line)]">
                <th className="py-4 px-6 font-mono text-sm text-[var(--text-muted)] w-1/3">Feature</th>
                <th className="py-4 px-6 font-mono text-sm text-[var(--accent-text-safe)] border-x border-[var(--accent-neon)]/30 bg-[var(--accent-neon)]/10 text-center">VeriSprint</th>
                <th className="py-4 px-4 font-mono text-xs text-[var(--text-dim)] text-center">Jellyfish</th>
                <th className="py-4 px-4 font-mono text-xs text-[var(--text-dim)] text-center">LinearB</th>
                <th className="py-4 px-4 font-mono text-xs text-[var(--text-dim)] text-center">GitClear</th>
                <th className="py-4 px-4 font-mono text-xs text-[var(--text-dim)] text-center">Swarmia</th>
                <th className="py-4 px-4 font-mono text-xs text-[var(--text-dim)] text-center">Allstacks</th>
              </tr>
            </thead>
            <tbody className="bg-[var(--surface)] divide-y divide-[var(--line)]">
              {COMPARISON_MATRIX.map((row) => (
                <tr key={row.feature} className="hover:bg-white/[0.03] transition-colors">
                  <td className="py-3.5 px-6 text-sm text-[var(--text-muted)]">{row.feature}</td>
                  <td className="py-3.5 px-6 text-center border-x border-[var(--accent-neon)]/30 bg-[var(--accent-neon)]/[0.07] text-[var(--foreground)]">
                    {row.vs ? <Check className="mx-auto h-4 w-4 text-[var(--accent-text-safe)]" /> : <Minus className="mx-auto h-4 w-4 text-[var(--text-dim)]" />}
                  </td>
                  <td className="py-3.5 px-4 text-center text-[var(--text-dim)]">{row.jelly ? <Check className="mx-auto h-4 w-4 text-emerald-400" /> : <Minus className="mx-auto h-4 w-4 opacity-40" />}</td>
                  <td className="py-3.5 px-4 text-center text-[var(--text-dim)]">{row.linear ? <Check className="mx-auto h-4 w-4 text-emerald-400" /> : <Minus className="mx-auto h-4 w-4 opacity-40" />}</td>
                  <td className="py-3.5 px-4 text-center text-[var(--text-dim)]">{row.gitclear ? <Check className="mx-auto h-4 w-4 text-emerald-400" /> : <Minus className="mx-auto h-4 w-4 opacity-40" />}</td>
                  <td className="py-3.5 px-4 text-center text-[var(--text-dim)]">{row.swarmia ? <Check className="mx-auto h-4 w-4 text-emerald-400" /> : <Minus className="mx-auto h-4 w-4 opacity-40" />}</td>
                  <td className="py-3.5 px-4 text-center text-[var(--text-dim)]">{row.allstacks ? <Check className="mx-auto h-4 w-4 text-emerald-400" /> : <Minus className="mx-auto h-4 w-4 opacity-40" />}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Reveal>
      </Section>

      {/* Personas */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-16">
          <h2 className="text-4xl font-bold tracking-tight text-[var(--foreground)] sm:text-5xl">Built for your role</h2>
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
                  <h3 className="text-base font-bold text-[var(--foreground)] mb-2">{p.role}</h3>
                  <p className="text-xs text-[var(--text-muted)] mb-6 flex-1 leading-relaxed">{p.need}</p>
                  <div className="pt-3 border-t border-[var(--line)] mt-auto">
                    <p className="text-[10px] font-semibold text-[var(--text-dim)] uppercase mb-1">Key Feature</p>
                    <p className={`text-xs font-bold ${accent.text}`}>{p.feature}</p>
                  </div>
                </Card>
              </RevealItem>
            );
          })}
        </RevealGroup>
      </Section>

      {/* Why evidence, not testimonials */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center">
          <p className="text-sm font-semibold uppercase tracking-wider font-mono text-[var(--accent-text-safe)] mb-3">Why no testimonials here</p>
          <h2 className="text-4xl font-bold tracking-tight text-[var(--foreground)] sm:text-5xl">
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
      <Section variant="sky" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-12">
          <p className="text-sm font-semibold uppercase tracking-wider font-mono text-[var(--accent-text-safe)] mb-3">Questions</p>
          <h2 className="text-4xl font-bold tracking-tight text-[var(--foreground)] sm:text-5xl">Before you connect a repo</h2>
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

      {/* Bottom CTA */}
      <Section variant="dark" className="py-24 border-t border-[var(--line)]">
        <Reveal className="mx-auto max-w-4xl text-center">
          <div className="obsidian-panel relative overflow-hidden rounded-3xl px-6 py-16 sm:px-12 shadow-[0_0_80px_-20px_rgba(79,184,196,0.28)]">
            <BorderBeam size={280} duration={12} />
            <KineticHeading
              text="Ship proof,"
              accentText="not status theater."
              className="text-4xl font-extrabold text-[var(--foreground)] sm:text-6xl mb-6 leading-tight"
            />
            <p className="text-xl text-[var(--text-muted)] mb-10 max-w-2xl mx-auto leading-relaxed">
              Ready to see what your team actually shipped? Start your free trial today and get your first Evidence Ledger in minutes.
            </p>
            <Link href={INSTALL_URL} className="group inline-block">
              <ShimmerButton
                background="linear-gradient(135deg, #6ad0db, #2f8b95)"
                className="text-lg px-10 py-3.5 text-[#04201f] font-bold shadow-[0_0_50px_rgba(79,184,196,0.35)]"
              >
                <span>Start for free</span>
                <KineticArrow className="h-4 w-4" />
              </ShimmerButton>
            </Link>
          </div>
        </Reveal>
      </Section>
    </>
  );
}
