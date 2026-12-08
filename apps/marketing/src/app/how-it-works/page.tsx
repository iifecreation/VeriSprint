import type { Metadata } from "next";
import { Section } from "@/components/ui";
import { EditorialPageHero, SectionHeader, FAQBand, ClosingCTABanner } from "@/components/PageBlocks";
import { GsapTelemetrySignal } from "@/components/GsapMotion";
import { INSTALL_URL } from "@/lib/config";
import { Reveal } from "@/components/Reveal";
import { PipelineTimeline } from "@/components/PipelineTimeline";

export const metadata: Metadata = {
  title: "How it works — VeriSprint",
  description: "The full pipeline from a git push to a defensible Confidence Score — GitHub App scopes, ingestion, LLM analysis, the Evidence Ledger, and reconciliation, step by step.",
};

const PIPELINE = [
  {
    title: "1. Install the GitHub App",
    body: "Ingestion runs on read-only scopes: Contents, Metadata, and Pull requests read. The App also carries Pull requests and Issues write scopes for its optional PR workflow automation (auto-labeling and documentation review comments) — those can't push code or change repo settings, and analysis itself never needs write access.",
  },
  {
    title: "2. Push and pull-request events are ingested",
    body: "Webhooks enqueue a background job the moment code lands — VeriSprint acknowledges GitHub fast (under GitHub's own webhook timeout) and does the real work asynchronously, so a slow analysis never blocks or delays your push.",
  },
  {
    title: "3. Analyzed by the LLM orchestration layer",
    body: "To control cost and latency, a cheap classification pass runs first to categorize a commit's scope. Only commits tied to an active ticket get the expensive, full-repository-context deep-dive — a selective pipeline instead of running maximum analysis on every single commit regardless of relevance.",
  },
  {
    title: "4. Evidence Items are extracted",
    body: "Tests added or missing, TODOs, dead code, call-graph changes, self-disclosed AI authorship — each one structured, tied to a specific file, and stored against the ticket key found in the commit message or PR description.",
  },
  {
    title: "5. Confidence Scores are computed",
    body: "Every ticket's full Evidence Ledger is aggregated into a 0–100 score with a plain-English rationale — the score and the reasoning behind it are always shown together, never the number alone.",
  },
  {
    title: "6. Claimed vs. shipped is reconciled",
    body: "A ticket marked Done with a low score, or acceptance criteria that quietly changed after work started, becomes a flag — phrased as a specific question for the standup, never a silent penalty or an accusation.",
  },
  {
    title: "7. Standups, reports, and digests draft themselves",
    body: "Built from the same evidence a person actually reviews and posts — the auto-draft replaces the work of remembering and typing, not the human's judgment about whether it reads right.",
  },
];

export default function HowItWorksPage() {
  return (
    <>
      <EditorialPageHero
        eyebrow="Evidence Pipeline"
        title="From a git push to a defensible"
        accentText="Confidence Score."
        subtitle="No step in this pipeline invents data. A failure at any stage surfaces honestly — as a missing score or a visible error — instead of producing a plausible-looking fallback."
        primaryCta={{ label: "Connect a GitHub repo", href: INSTALL_URL }}
        secondaryCta={{ label: "Read the docs", href: "/docs" }}
        media={{
          src: "/images/pipeline-architecture.jpg",
          alt: "Sequential studio pipeline blocks moving from raw code through an optical teal lens into verified ledger tiles",
          caption: "Git Push → Evidence Pipeline",
        }}
        stat={{
          eyebrow: "7 Pipeline Stages",
          value: "0 Guessed Scores",
          note: "Read-only webhook ingestion, staged LLM analysis, and deterministic ledger persistence.",
        }}
      />

      <Section>
        <div className="mx-auto max-w-5xl mb-14">
          <GsapTelemetrySignal
            title="Staged Verification Circuit"
            caption="Scroll-linked signal propagation"
            stages={[
              { code: "01 WEBHOOK", label: "Sub-second Enqueue", detail: "Read-only GitHub webhook received and queued asynchronously." },
              { code: "02 GATE", label: "Scope Filter", detail: "Fast classification pass routes ticket-linked diffs to deep analysis." },
              { code: "03 PASS", label: "Deep Diff Context", detail: "LLM inspects full surrounding file context, tests, and call graph." },
              { code: "04 LEDGER", label: "Deterministic Score", detail: "Cited Evidence Items aggregate into a 0–100 Confidence Score." },
            ]}
          />
        </div>
        <div className="mx-auto max-w-3xl">
          <PipelineTimeline steps={PIPELINE.map((s) => ({ title: s.title, body: s.body }))} />
        </div>
      </Section>

      {/* Proof of mechanism — a real example, not decoration. Shows the
          actual shape of an Evidence Item and how it rolls up into a score,
          the single highest-leverage visual for an evidence-first pitch. */}
      <Section variant="sky" className="border-y border-[var(--line)]">
        <SectionHeader
          eyebrow="A real example"
          title="One ticket, from"
          accentText="commit to score"
          subtitle="Not a mockup of made-up numbers — this is the actual shape of the data at each stage."
        />
        <Reveal className="mx-auto max-w-3xl">
          <div className="rounded-3xl border border-[#e7e9f0] bg-[#181a20] shadow-[0_24px_60px_-16px_rgba(17,24,39,0.2)] overflow-hidden font-mono text-sm">
            <div className="bg-[#111318] border-b border-white/10 text-[#b5bccd] px-5 py-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-rose-400" />
                <span className="h-2.5 w-2.5 rounded-full bg-amber-400" />
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
                <span className="ml-2 text-xs text-[#9ca3b5]">git push → webhook → ingestion queue</span>
              </div>
              <span className="text-[11px] text-[#7ce0eb]">ENG-409</span>
            </div>
            <div className="border-b border-white/10 px-5 py-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#7ce0eb] mb-2">Evidence Item #1</p>
              <p className="text-[#d4d8e4]">kind: test_added · file: api_handler.go:88–104 · ticket: ENG-409</p>
            </div>
            <div className="border-b border-white/10 px-5 py-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-amber-300 mb-2">Evidence Item #2</p>
              <p className="text-[#d4d8e4]">kind: todo_unresolved · file: api_handler.go:142 · ticket: ENG-409</p>
            </div>
            <div className="px-5 py-4 bg-[#014251]/60">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#7ce0eb] mb-2">Confidence Score → ENG-409</p>
              <p className="text-white font-semibold">78 / 100 — &ldquo;Tests added for the new endpoint, but a TODO on the error-handling branch is still open.&rdquo;</p>
            </div>
          </div>
        </Reveal>
      </Section>

      <FAQBand
        eyebrow="Questions about the pipeline"
        title="How it actually runs"
        items={[
          {
            question: "How long after I push does a score update?",
            answer: "Ingestion is triggered by the webhook the moment GitHub delivers it — typically seconds. The full LLM analysis pass for a ticket-linked commit usually completes within a couple of minutes, depending on diff size and current queue depth.",
          },
          {
            question: "What happens if the LLM call fails?",
            answer: "The job is retried through the queue's normal retry policy; if it keeps failing, the failure is logged as a visible error rather than silently skipped, and never falls back to a guessed or placeholder score.",
          },
          {
            question: "Can I run this against a self-hosted LLM instead of the Claude API?",
            answer: "Yes — set LLM_PROVIDER to point at any OpenAI-compatible server (vLLM, Ollama, LM Studio, and similar) and every step in this pipeline runs unchanged against your own infrastructure instead. See Security for why that option exists.",
          },
        ]}
      />

      <ClosingCTABanner
        title="See it on your"
        accentText="own repo"
        subtitle="Connect a repo and the first evidence starts appearing on the next push."
        primaryCta={{ label: "Connect a GitHub repo", href: INSTALL_URL }}
        secondaryCta={{ label: "See walkthrough", href: "/demo" }}
      />
    </>
  );
}
