import type { Metadata } from "next";
import Link from "next/link";
import { Section, PageHeader, FAQSection, SecondaryButton, KineticArrow } from "@/components/ui";
import { MagicCard } from "@/components/magicui/magic-card";
import { DotPattern } from "@/components/magicui/dot-pattern";
import { HeroBackground } from "@/components/HeroBackground";
import { ShimmerButton } from "@/components/magicui/shimmer-button";
import { Reveal, RevealGroup, RevealItem } from "@/components/Reveal";
import { INSTALL_URL } from "@/lib/config";
import {
  MessageCircleQuestion,
  Scale,
  Eye,
  GitCompare,
  FileQuestion,
  Split,
  Clock,
} from "lucide-react";

export const metadata: Metadata = {
  title: "Claimed vs. Shipped — VeriSprint",
  description: "When a ticket is marked Done but the Evidence Ledger doesn't back that up, VeriSprint raises a specific question in standup — never a silent penalty or an accusation.",
};

// Four ways a ticket actually drifts from "Done" in practice — each one a
// real reconciliation path VeriSprint checks for, not a single generic
// "mismatch" bucket.
const MISMATCH_TYPES = [
  {
    icon: FileQuestion,
    title: "Marked Done, evidence missing",
    body: "The ticket moved to Done in Jira or Linear, but no commit referencing it has landed with the expected signal — no tests added, no matching file touched.",
  },
  {
    icon: Split,
    title: "Acceptance criteria changed mid-work",
    body: "The ticket's stated scope shifted after work started. VeriSprint diffs the criteria itself, so a quietly-expanded ticket doesn't get scored against a definition of done nobody updated.",
  },
  {
    icon: GitCompare,
    title: "Shipped under a different ticket",
    body: "The actual commits landed, but tagged against a different key — a common, benign mistake. The flag asks the question; it doesn't assume the work didn't happen.",
  },
  {
    icon: Clock,
    title: "Partial evidence, not zero",
    body: "Some evidence exists — tests were added, but a stated acceptance-criteria item (e.g. an error-handling branch) still shows no coverage. Flagged with the specific gap named, not a blanket 'incomplete.'",
  },
] as const;

export default function ClaimedVsShippedPage() {
  return (
    <>
      {/* Hero */}
      <Section
        variant="default"
        className="bg-[var(--background)] pb-20 border-b border-[var(--line)] relative overflow-hidden"
        background={
          <>
            <HeroBackground />
            <DotPattern className="opacity-35" />
          </>
        }
      >
        <div className="mx-auto max-w-4xl text-center relative z-20">
          <p className="inline-flex items-center rounded-full bg-brand/15 px-4 py-1.5 text-xs font-mono font-bold uppercase tracking-wider text-[var(--accent-neon)] ring-1 ring-[var(--accent-neon)]/30 mb-6">
            Flagship Feature — Built on the Verification Engine
          </p>
          <PageHeader
            title="Claimed vs. Shipped"
            subtitle="When a ticket says Done and the Evidence Ledger disagrees, VeriSprint raises a specific, answerable question — never a silent score penalty, never an accusation."
          />

          <div className="obsidian-panel mx-auto mt-8 max-w-md rounded-2xl p-6 text-center">
            <span className="text-xs font-mono uppercase tracking-wider text-[var(--text-dim)]">Every flag, phrased as</span>
            <p className="text-3xl font-bold font-mono text-[var(--accent-text-safe)] mt-2">a question</p>
            <p className="mt-2 text-sm text-[var(--text-dim)] leading-snug">
              Never a downgrade the developer finds out about later, and never shown to a PM without the same context the developer sees.
            </p>
          </div>

          <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
            <Link href={INSTALL_URL} className="group">
              <ShimmerButton className="text-base px-8 py-3">
                <span>Connect a repo, free</span>
                <KineticArrow />
              </ShimmerButton>
            </Link>
            <SecondaryButton href="#example">See a real flag ↓</SecondaryButton>
          </div>
        </div>
      </Section>

      {/* A real example */}
      <Section variant="sky" id="example" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-16">
          <p className="text-xs font-mono font-bold uppercase tracking-wider text-brand mb-3">Not a hypothetical</p>
          <h2 className="text-3xl font-bold text-[var(--foreground)] tracking-tight sm:text-4xl">What a flag actually looks like</h2>
          <p className="mt-4 text-base text-[var(--text-muted)] leading-relaxed">
            Same wording a developer and a PM both see — there is no separate, softer version shown to either side.
          </p>
        </Reveal>

        <div className="obsidian-panel mx-auto max-w-3xl rounded-2xl overflow-hidden">
          <div className="bg-[var(--background)] border-b border-[var(--line)] p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <span className="rounded-md bg-brand/15 px-2.5 py-1 text-xs font-mono font-bold text-brand">ENG-123</span>
              <span className="rounded-full bg-amber-50 text-amber-800 border border-amber-200 px-2.5 py-0.5 text-[11px] font-semibold">
                Marked Done in Linear
              </span>
            </div>
            <span className="text-xs text-[var(--text-dim)] font-mono">repo: acme/billing-service</span>
          </div>
          <div className="p-6 md:p-8 space-y-5">
            <div className="flex items-start gap-3">
              <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-amber-50 border border-amber-200 text-amber-700">
                <MessageCircleQuestion className="h-4 w-4" strokeWidth={2} />
              </div>
              <div>
                <p className="text-xs font-mono font-bold uppercase tracking-wider text-[var(--text-dim)] mb-1">Posted to #team-core standup</p>
                <p className="text-sm text-[var(--foreground)] leading-relaxed">
                  &ldquo;ENG-123 is marked Done — I don&apos;t see tests added for the refund-retry path in the linked commits.
                  Did those land under a separate PR, or still open?&rdquo;
                </p>
              </div>
            </div>
            <div className="rounded-xl border border-[var(--line)] bg-[var(--background)] p-4 font-mono text-xs text-[var(--text-muted)] space-y-1.5">
              <p className="text-[var(--text-dim)] uppercase tracking-wider text-[10px] font-bold mb-2">Evidence checked</p>
              <p>commit 8a3f41e — refund handler updated, no test file touched</p>
              <p>acceptance criteria — &ldquo;retries covered by test&rdquo; (from ticket description)</p>
              <p className="text-amber-800 font-semibold">gap — no matching test file in diff</p>
            </div>
            <div className="flex items-center gap-2">
              <span className="rounded bg-[var(--surface)] px-3 py-1.5 text-xs text-brand border border-[var(--line)] font-semibold">
                One-click answer: &ldquo;Yes — landed in PR #314&rdquo;
              </span>
              <span className="rounded bg-[var(--surface)] px-3 py-1.5 text-xs text-[var(--text-muted)] border border-[var(--line)]">
                or: &ldquo;Good catch, reopening&rdquo;
              </span>
            </div>
          </div>
        </div>
      </Section>

      {/* Mismatch types */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-16">
          <p className="text-xs font-mono font-bold uppercase tracking-wider text-brand mb-3">Four shapes, not one bucket</p>
          <h2 className="text-3xl font-bold text-[var(--foreground)] tracking-tight sm:text-4xl">What actually triggers a flag</h2>
          <p className="mt-4 text-base text-[var(--text-muted)] leading-relaxed">
            &ldquo;Mismatch&rdquo; isn&apos;t one generic check — it&apos;s whichever of these four actually happened, named specifically in the flag itself.
          </p>
        </Reveal>
        <RevealGroup className="mx-auto grid max-w-5xl gap-6 sm:grid-cols-2">
          {MISMATCH_TYPES.map((m) => (
            <RevealItem key={m.title}>
              <MagicCard className="h-full">
                <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-lg bg-[var(--accent-neon)]/15 text-[var(--accent-text-safe)]">
                  <m.icon className="h-5 w-5" strokeWidth={2} />
                </div>
                <h3 className="text-lg font-bold text-[var(--foreground)] mb-2">{m.title}</h3>
                <p className="text-sm leading-relaxed text-[var(--text-muted)]">{m.body}</p>
              </MagicCard>
            </RevealItem>
          ))}
        </RevealGroup>
      </Section>

      {/* What this isn't — honest disclosure, matching the site's existing
          anti-fabrication / anti-surveillance stance. */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-12">
          <p className="text-xs font-mono font-bold uppercase tracking-wider text-brand mb-3">What this isn&apos;t</p>
          <h2 className="text-3xl font-bold text-[var(--foreground)] tracking-tight sm:text-4xl">Not a performance tool</h2>
        </Reveal>
        <div className="mx-auto max-w-4xl grid gap-6 sm:grid-cols-2">
          <div className="obsidian-panel rounded-2xl p-7">
            <div className="mb-3 flex items-center gap-2 text-[var(--accent-text-safe)]">
              <Eye className="h-5 w-5" strokeWidth={2} />
              <span className="text-xs font-mono font-bold uppercase tracking-wider">Two-way, by default</span>
            </div>
            <p className="text-sm leading-relaxed text-[var(--text-muted)]">
              A developer sees the exact same flag, with the exact same evidence, that a PM sees — nothing is shown to a manager
              that the person whose ticket it is can&apos;t also see, and nothing is held back until a 1:1.
            </p>
          </div>
          <div className="obsidian-panel rounded-2xl p-7">
            <div className="mb-3 flex items-center gap-2 text-[var(--accent-text-safe)]">
              <Scale className="h-5 w-5" strokeWidth={2} />
              <span className="text-xs font-mono font-bold uppercase tracking-wider">No hidden scoring penalty</span>
            </div>
            <p className="text-sm leading-relaxed text-[var(--text-muted)]">
              A flag doesn&apos;t quietly dock a Confidence Score behind the scenes — the score already reflects the evidence
              directly. The flag is a separate, visible question raised in context, not an invisible deduction.
            </p>
          </div>
        </div>
      </Section>

      {/* FAQ */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-12">
          <p className="text-xs font-mono font-bold uppercase tracking-wider text-brand mb-3">Common questions</p>
          <h2 className="text-3xl font-bold text-[var(--foreground)] tracking-tight sm:text-4xl">About reconciliation</h2>
        </Reveal>
        <Reveal>
          <FAQSection
            items={[
              {
                question: "Can a developer dismiss a flag themselves?",
                answer: "Yes — a one-click \"link additional evidence\" response (a separate PR, an external CI run, an RFC) resolves it immediately and recalculates the score. Nobody has to wait on a manager to clear it.",
              },
              {
                question: "Does a flag ever go to a manager before the developer sees it?",
                answer: "No. It posts to the same standup channel everyone's already in, at the same time, visible to everyone — there's no private escalation path that happens first.",
              },
              {
                question: "What if the acceptance criteria were genuinely ambiguous?",
                answer: "The flag names the specific gap it found (e.g. \"no test file touched\"), so the response is usually just clarifying the criteria in the thread — most flags resolve in one reply, not a dispute.",
              },
              {
                question: "Does this replace a PM reviewing the actual PR?",
                answer: "No — it surfaces what's worth a human's attention instead of requiring someone to check every ticket manually. A PM still makes the judgment call; VeriSprint just stops the obvious mismatches from going unnoticed.",
              },
            ]}
          />
        </Reveal>
      </Section>

      {/* CTA */}
      <Section variant="default">
        <Reveal className="mx-auto max-w-2xl text-center">
          <h2 className="text-3xl font-bold text-[var(--foreground)] tracking-tight">See your own claimed-vs-shipped gap</h2>
          <p className="mt-4 text-[var(--text-muted)] text-lg">
            Connect a repo — reconciliation runs on every ticket from the first push, no setup beyond that.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-4">
            <Link href={INSTALL_URL} className="group">
              <ShimmerButton className="text-lg px-8 py-2.5">
                <span>Connect a GitHub Repo</span>
                <KineticArrow />
              </ShimmerButton>
            </Link>
            <Link href="/features" className="text-sm font-semibold text-[var(--text-muted)] hover:text-[var(--foreground)] transition-colors">
              ← Back to all features
            </Link>
          </div>
        </Reveal>
      </Section>
    </>
  );
}
