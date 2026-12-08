import type { Metadata } from "next";
import Link from "next/link";
import { Section } from "@/components/ui";
import { EditorialPageHero, SectionHeader, FAQBand } from "@/components/PageBlocks";
import { PipelineTimeline } from "@/components/PipelineTimeline";
import { GsapCascadeGrid, GsapScrambleBadge, GsapTelemetrySignal } from "@/components/GsapMotion";
import { cardAccent } from "@/lib/palette";
import { INSTALL_URL } from "@/lib/config";
import { Reveal } from "@/components/Reveal";
import { ContactForm } from "@/components/ContactForm";
import {
  GitCommit,
  FileCode2,
  Gauge,
  Radar,
  Landmark,
  Building2,
  Code2,
  Info,
} from "lucide-react";

export const metadata: Metadata = {
  title: "Demo — VeriSprint",
  description: "See exactly what VeriSprint shows you after a commit lands — an illustrative, step-by-step walkthrough — or book 20 minutes with the team to run it against your own repo.",
};

// Four stages of the real pipeline (see /how-it-works for the full version)
// walked through with a static, clearly-labeled mock — the honest
// alternative to a live sandbox we don't have the infrastructure to offer
// safely yet. Every number and file path here is illustrative, not pulled
// from a real workspace.
const WALKTHROUGH = [
  {
    icon: GitCommit,
    step: "1",
    title: "A commit lands on main",
    body: "The GitHub App's webhook fires the instant a push or PR event happens — no polling, no delay waiting for a scheduled sync.",
    mock: {
      label: "webhook received",
      lines: ["event: push", "repo: acme/billing-service", "commit: c3f9a1b · 4 files changed"],
    },
  },
  {
    icon: FileCode2,
    step: "2",
    title: "Each diff becomes structured evidence",
    body: "Tests added, TODOs, dead code, call-graph context — every finding lands as its own Evidence Item, tied to a file and a ticket key, not folded into a one-line summary.",
    mock: {
      label: "Evidence Item",
      lines: ["kind: test_added", "file: webhook_handler.go:88-104", "ticket: ENG-409 · +14 pts"],
    },
  },
  {
    icon: Gauge,
    step: "3",
    title: "The ticket gets a Confidence Score",
    body: "0–100, computed from that ticket's own Evidence Ledger — and the plain-English rationale sits right next to the number, every time, not behind a click you might skip.",
    mock: {
      label: "ENG-409",
      lines: ["score: 78 / 100", "rationale: tests added,", "  1 branch still uncovered"],
    },
  },
  {
    icon: Radar,
    step: "4",
    title: "Claimed vs. shipped is reconciled",
    body: "If ENG-409 gets marked Done in Jira before the uncovered branch is addressed, VeriSprint raises it as a specific question in standup — not a silent score penalty.",
    mock: {
      label: "Reconciliation Flag",
      lines: ["type: claimed_not_shipped", 'question: "error branch still', '  uncovered — landing separately?"'],
    },
  },
] as const;

const SEATS = [
  {
    icon: Landmark,
    role: "A founder, before an investor update",
    body: "Instead of pinging engineering for a status summary, pull a plain-English update generated from the same Evidence Ledger everyone else sees — cited, not guessed at.",
  },
  {
    icon: Building2,
    role: "An agency, billing a client",
    body: "Send a branded, read-only Client Portal link. The client sees verified delivery against the invoice — no codebase access, no shared login, revocable any time.",
  },
  {
    icon: Code2,
    role: "A developer, at standup",
    body: "Your update is auto-drafted from your own real commits before the meeting starts. You edit it if something's off — you're not typing it from memory under time pressure.",
  },
] as const;

export default function DemoPage() {
  return (
    <>
      <EditorialPageHero
        eyebrow="Interactive Walkthrough"
        title="See it before you"
        accentText="connect a repo."
        subtitle="A step-by-step walkthrough of exactly what VeriSprint shows you after a commit lands — plus a real way to book 20 minutes and run it against your own code."
        primaryCta={{ label: "Skip the demo, connect a repo", href: INSTALL_URL }}
        secondaryCta={{ label: "Book a live walkthrough", href: "#book-a-walkthrough" }}
        media={{
          src: "/images/hero-evidence-sculpture.jpg",
          alt: "Frosted-glass prisms and mineral-teal core sculpture illustrating real diff evidence",
          caption: "Static Walkthrough + Live 20-Min Session",
        }}
        stat={{
          eyebrow: "20-Min Session",
          value: "Real Repo Output",
          note: "Zero slide decks — connect a disposable or real repo and inspect live evidence.",
        }}
      />

      {/* Illustrative walkthrough — honestly labeled, since this is the one
          page on the site built specifically to show "what you'd see." */}
      <Section variant="default">
        <SectionHeader
          eyebrow="What actually happens after a push"
          title="From commit to a number"
          accentText="you can check"
        />
        <Reveal className="mx-auto mb-14 flex max-w-xl items-start gap-2.5 rounded-xl border border-[#e7e9f0] bg-[#ffffff] px-4 py-3 text-left shadow-xs">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-[var(--text-dim)]" />
          <p className="text-xs text-[var(--text-dim)] leading-relaxed">
            Illustrative example, not a live connected repo — file names, scores, and tickets below are stand-ins for the real
            data your own Evidence Ledger would produce. See <Link href="/how-it-works" className="underline hover:text-[var(--foreground)]">How it works</Link> for the full pipeline.
          </p>
        </Reveal>

        <div className="mx-auto max-w-5xl mb-12">
          <GsapTelemetrySignal
            title="Live Pipeline Sequence"
            caption="Static Illustrative Walkthrough"
            stages={WALKTHROUGH.map((w) => ({
              code: `STEP ${w.step}`,
              label: w.title,
              detail: w.mock.label,
            }))}
          />
        </div>

        <div className="mx-auto max-w-4xl">
          <PipelineTimeline
            steps={WALKTHROUGH.map((w, i) => {
              const accent = cardAccent(i);
              return {
                title: (
                  <span className="inline-flex items-center gap-3">
                    <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${accent.bg} ${accent.text}`}>
                      <w.icon className="h-4.5 w-4.5" strokeWidth={2} />
                    </span>
                    <span>
                      <GsapScrambleBadge text={`Step ${w.step}`} className="mr-2 font-mono text-xs uppercase tracking-wider text-[var(--text-dim)]" />
                      {w.title}
                    </span>
                  </span>
                ),
                body: (
                  <div className="mt-3 flex flex-col gap-4 sm:flex-row sm:items-center">
                    <p className="flex-1 text-sm leading-relaxed text-[var(--text-muted)]">{w.body}</p>
                    <div className="w-full shrink-0 rounded-xl border border-[var(--line)] bg-[var(--background)] p-4 font-mono text-xs text-[var(--text-muted)] sm:w-72">
                      <p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-[var(--text-dim)]">{w.mock.label}</p>
                      {w.mock.lines.map((line, li) => (
                        <div key={li}>{line}</div>
                      ))}
                    </div>
                  </div>
                ),
              };
            })}
          />
        </div>
      </Section>

      {/* Per-seat view — same honesty discipline as the walkthrough above. */}
      <Section variant="sky" className="border-y border-[var(--line)]">
        <SectionHeader
          eyebrow="Same evidence, different seat"
          title="What this looks like"
          accentText="for you specifically"
        />
        <GsapCascadeGrid className="mx-auto grid max-w-5xl gap-6 md:grid-cols-3">
          {SEATS.map((s, i) => {
            const accent = cardAccent(i);
            return (
              <div key={s.role} className="studio-card h-full rounded-2xl p-7 transition-all hover:-translate-y-0.5 hover:border-[#cfd4e2]">
                <div className={`mb-4 flex h-10 w-10 items-center justify-center rounded-xl ${accent.bg} ${accent.text}`}>
                  <s.icon className="h-5 w-5" strokeWidth={2} />
                </div>
                <h3 className="text-base font-bold text-[var(--foreground)] mb-2">{s.role}</h3>
                <p className="text-sm leading-relaxed text-[var(--text-muted)]">{s.body}</p>
              </div>
            );
          })}
        </GsapCascadeGrid>
      </Section>

      <FAQBand
        eyebrow="Before you book"
        title="Questions about the demo"
        items={[
          {
            question: "Is this page connected to a real repo?",
            answer: "No — the walkthrough above is a static, clearly-labeled illustration of the real pipeline, not a live sandbox. The fastest way to see your own real Evidence Ledger is to connect a repo directly on the Free tier, which takes less time than a call.",
          },
          {
            question: "What happens on a live walkthrough call?",
            answer: "Someone from the team connects a repo you choose (yours, or a disposable public one if you'd rather not share access on a first call) and walks through the Evidence Ledger, Confidence Score, and claimed-vs-shipped reconciliation on real output — 20 minutes, no slide deck.",
          },
          {
            question: "Do I need to talk to anyone to just try it myself?",
            answer: "No. Connect a repo and the first Evidence Ledger starts appearing on your next push — the Free trial runs 2 days with no credit card required. The walkthrough call exists for teams who'd rather see it guided first.",
          },
        ]}
      />

      {/* Real, backend-connected lead form — not a mailto link. */}
      <Section variant="sky" id="book-a-walkthrough" className="border-t border-[var(--line)]">
        <Reveal className="mx-auto max-w-lg">
          <SectionHeader
            eyebrow="20-Minute Walkthrough"
            title="Book a live"
            accentText="walkthrough"
            subtitle="Tell us a bit about what you'd want to see and we'll reply to set up 20 minutes — usually within a day."
          />
          <div className="studio-card rounded-2xl p-6 md:p-8 shadow-sm">
            <ContactForm defaultReason="demo_request" />
          </div>
        </Reveal>
      </Section>
    </>
  );
}
