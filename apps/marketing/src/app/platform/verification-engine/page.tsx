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
  History,
  FileCode2,
  Check,
  AlertTriangle,
} from "lucide-react";

export const metadata: Metadata = {
  title: "The Verification Engine — VeriSprint Platform",
  description:
    "Turn raw git commits into a defensible, evidence-backed account of what is actually built. 0–100 Confidence Scores with transparent rationale and inspectable Evidence Ledgers.",
};

const EVIDENCE_ITEMS = [
  {
    kind: "test_added",
    badge: "+28 pts",
    badgeColor: "bg-emerald-50 text-emerald-800 border-emerald-200",
    file: "webhook_handler_test.go:42-118",
    title: "Unit & Idempotency Tests Added",
    desc: "4 new test cases covering replay attack prevention, exponential backoff, and duplicate webhook header handling.",
    code: "func TestHandleWebhook_DuplicateIdempotencyKey(t *testing.T) {\n  // Verifies duplicate payload returns HTTP 200 without DB double-write\n  resp := server.PostWebhook(duplicateEventPayload)\n  assert.Equal(t, http.StatusOK, resp.Code)\n}",
  },
  {
    kind: "call_graph_verified",
    badge: "+24 pts",
    badgeColor: "bg-indigo-50 text-indigo-800 border-indigo-200",
    file: "internal/billing/dispatcher.go:88",
    title: "Call-Graph Integration Confirmed",
    desc: "Analysis confirmed that WebhookProcessor.DispatchEvent() calls RecordEventIdempotency() in persistent Postgres store.",
    code: "err := s.db.WithTransaction(ctx, func(tx *sql.Tx) error {\n  return tx.RecordEventIdempotency(event.ID, event.Timestamp)\n})",
  },
  {
    kind: "no_dead_code",
    badge: "+18 pts",
    badgeColor: "bg-teal-50 text-teal-800 border-teal-200",
    file: "internal/billing/models.go:12-40",
    title: "Clean Structural Health (No Dead Code)",
    desc: "Analysis with full file context confirmed all declared struct fields, channels, and error branches are active and consumed.",
    code: "type WebhookEvent struct {\n  ID        string    `json:\"id\"`\n  Attempts  int       `json:\"attempts\"`\n  // Zero orphaned attributes detected\n}",
  },
  {
    kind: "open_todo",
    badge: "-6 pts",
    badgeColor: "bg-amber-50 text-amber-800 border-amber-200",
    file: "internal/billing/dispatcher.go:142",
    title: "Open TODO in Error Fallback Path",
    desc: "Unresolved TODO marker found in the Redis queue fallback handler, reducing confidence score slightly.",
    code: "// TODO(marcus): add distributed lock fallback if Redis replica lags\nlog.Warn(\"Proceeding with primary DB lock\")",
  },
];

const FORMULA_PILLARS = [
  {
    title: "Test Coverage & Resilience",
    weight: "Evidence signal",
    desc: "Assesses tests added against missing test cases across new execution branches. Tests touching error handling and boundary conditions raise confidence.",
  },
  {
    title: "Integration & Call Graph",
    weight: "Evidence signal",
    desc: "The model reads the diff with full file context to assess whether newly written functions are actually invoked by their callers, flagging isolated 'orphan' code that never executes.",
  },
  {
    title: "Code Health & Debt Penalties",
    weight: "Evidence signal",
    desc: "Evaluates dead code, unreachable branches, and unresolved TODO markers left in new files. Keeps confidence grounded in operational readiness.",
  },
  {
    title: "Acceptance Criteria Alignment",
    weight: "Evidence signal",
    desc: "Compares file changes, endpoint signatures, and database schemas with the ticket's stated acceptance criteria to ensure the PR delivered what was requested.",
  },
];

export default function VerificationEnginePage() {
  const product = getProduct("verification-engine")!;

  return (
    <>
      <PlatformSubNav />

      <EditorialPageHero
        eyebrow="Product 1 of 6 — The Core Foundation"
        title="The Verification"
        accentText="Engine"
        subtitle="The judgment layer every other product is built on — turns raw git commits into a defensible, evidence-backed account of what is actually done."
        media={{
          src: "/images/hero-evidence-sculpture.jpg",
          alt: "Frosted glass prisms framing the mineral-teal Verification Engine core",
          caption: "Evidence Ledger Architecture",
        }}
        stat={{
          eyebrow: "Confidence Score Metric",
          value: "0–100",
          note: "Every ticket gets an LLM-judged score grounded in its real Evidence Ledger, with the rationale always visible next to the number.",
        }}
        primaryCta={{ label: "Verify Your First Ticket", href: INSTALL_URL }}
        secondaryCta={{ label: "Inspect Live Ledger ↓", href: "#interactive-ledger" }}
      />

      {/* Interactive Evidence Ledger Inspection */}
      <Section variant="sky" id="interactive-ledger" className="border-b border-[var(--line)]">
        <SectionHeader
          eyebrow="Inspectable Ground Truth"
          title="Inside the Evidence Ledger"
          subtitle="Click through a real ticket's Evidence Ledger. Every judgment is linked to a file, line range, and cited rationale. No black-box estimations."
        />

        <div className="mx-auto max-w-5xl obsidian-panel rounded-2xl shadow-xl overflow-hidden">
          {/* Ticket Header Bar */}
          <div className="bg-[var(--background)] border-b border-[var(--line)] p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-3">
                <span className="rounded-md bg-brand/15 px-2.5 py-1 text-xs font-mono font-bold text-brand">
                  ENG-409
                </span>
                <span className="text-xs text-[var(--text-dim)] font-mono">repo: acme/billing-service</span>
                <span className="rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 text-[11px] font-semibold">
                  PR #312 Merged
                </span>
              </div>
              <h3 className="text-xl font-bold text-[var(--foreground)] mt-2">
                Implement Stripe Webhook Idempotency & Retries
              </h3>
            </div>

            <div className="flex items-center gap-4 bg-[var(--surface)] border border-[var(--line)] rounded-xl px-5 py-3 shrink-0">
              <div className="text-right">
                <span className="block text-[11px] font-mono text-[var(--text-dim)] uppercase">Confidence Score</span>
                <span className="block text-2xl font-bold font-mono text-brand">88 / 100</span>
              </div>
              <div className="h-10 w-10 rounded-full bg-brand/20 flex items-center justify-center text-[#014251] font-bold text-sm">
                88%
              </div>
            </div>
          </div>

          {/* Evidence Items Breakdown */}
          <div className="p-6 md:p-8 space-y-6">
            <div className="flex items-center justify-between pb-2 border-b border-[var(--line)]/60">
              <h4 className="text-sm font-mono uppercase tracking-wider text-[var(--text-dim)]">
                Structured Evidence Items (4 Discovered)
              </h4>
              <span className="text-xs text-[#014251] font-mono font-semibold">Net Confidence Rationale: +88 pts</span>
            </div>

            <div className="space-y-4">
              {EVIDENCE_ITEMS.map((item) => (
                <div
                  key={item.file}
                  className="rounded-xl border border-[var(--line)] bg-[var(--background)]/60 p-5 hover:border-brand/40 transition-all"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-2">
                    <div className="flex items-center gap-2.5">
                      <FileCode2 className="h-4 w-4 text-[#014251] shrink-0" />
                      <span className="text-sm font-bold text-[var(--foreground)]">{item.title}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono text-[var(--text-dim)]">{item.file}</span>
                      <span className={`text-xs font-mono font-bold border rounded-md px-2 py-0.5 ${item.badgeColor}`}>
                        {item.badge}
                      </span>
                    </div>
                  </div>
                  <p className="text-xs text-[var(--text-muted)] leading-relaxed mb-3">{item.desc}</p>
                  <pre className="rounded-lg bg-[#fafafc] p-3 font-mono text-xs text-[var(--foreground)]/80 overflow-x-auto border border-[var(--line)]/50">
                    <code>{item.code}</code>
                  </pre>
                </div>
              ))}
            </div>
          </div>
        </div>
      </Section>

      {/* The Confidence Formula */}
      <Section variant="default" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-16">
          <p className="text-xs font-mono font-bold uppercase tracking-wider text-[#014251] mb-3">Transparent Rationale</p>
          <h2 className="text-3xl font-bold text-[var(--foreground)] tracking-tight sm:text-4xl">
            How the Confidence Score Is Judged
          </h2>
          <p className="mt-4 text-base text-[var(--text-muted)] leading-relaxed">
            Other tools display an arbitrary &ldquo;health score&rdquo; and refuse to explain it. Every VeriSprint score is judged against the stored evidence below it, and the plain-English reasoning behind each judgment is always visible next to the number.
          </p>
        </Reveal>

        <div className="mx-auto max-w-5xl grid gap-6 sm:grid-cols-2">
          {FORMULA_PILLARS.map((col, idx) => (
            <Reveal key={col.title} delay={0.05 * idx}>
              <div className="h-full obsidian-panel rounded-2xl p-7 flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-xs font-mono uppercase tracking-wider text-[#014251] font-bold">Pillar 0{idx + 1}</span>
                    <span className="rounded-full bg-[#eef5f6] border border-[#cde0e4] px-2.5 py-0.5 text-xs font-mono font-bold text-brand">
                      {col.weight}
                    </span>
                  </div>
                  <h3 className="text-xl font-bold text-[var(--foreground)]">{col.title}</h3>
                  <p className="mt-3 text-sm text-[var(--text-muted)] leading-relaxed">{col.desc}</p>
                </div>
              </div>
            </Reveal>
          ))}
        </div>

        {/* Honest Disclosure Callout */}
        <div className="mx-auto max-w-5xl mt-12">
          <div className="rounded-2xl border border-[var(--line)] bg-brand/5 p-6 md:p-8 flex items-start gap-4">
            <div className="h-10 w-10 rounded-xl bg-brand/20 text-[#014251] flex items-center justify-center shrink-0 mt-1">
              <Check className="h-5 w-5" strokeWidth={2.5} />
            </div>
            <div>
              <h4 className="text-base font-bold text-[var(--foreground)]">Our Honest Stance on &ldquo;Durable Change&rdquo; Scoring</h4>
              <p className="mt-2 text-sm text-[var(--text-muted)] leading-relaxed">
                Many legacy tools claim to calculate &ldquo;durable change&rdquo; by tracking whether lines of code survive in git blame over 2 years. We don&apos;t make that claim: line-survival across history is a flawed signal (simple renames or lint formatters wipe it out), and it perversely penalizes engineers who refactor dead code. VeriSprint has its model evaluate structural tests, call-graph integration, and debt markers in the real diff today — with every judgment stored as evidence.
              </p>
            </div>
          </div>
        </div>
      </Section>

      {/* Claimed vs Shipped & Accuracy */}
      <Section variant="sky" className="border-b border-[var(--line)]">
        <Reveal className="mx-auto max-w-3xl text-center mb-16">
          <p className="text-xs font-mono font-bold uppercase tracking-wider text-[#014251] mb-3">Say vs. Show</p>
          <h2 className="text-3xl font-bold text-[var(--foreground)] tracking-tight sm:text-4xl">
            Claimed vs. Shipped Reconciliation
          </h2>
          <p className="mt-4 text-base text-[var(--text-muted)] leading-relaxed">
            When a ticket is marked Done in Jira or Linear but the git commits don&apos;t back it up, VeriSprint raises a constructive question, never an accusation.
          </p>
        </Reveal>

        <div className="mx-auto max-w-5xl grid gap-8 md:grid-cols-2">
          {/* Mismatch Flag Example */}
          <div className="obsidian-panel rounded-2xl p-7">
            <div className="flex items-center gap-2 text-amber-700 mb-4">
              <AlertTriangle className="h-5 w-5" />
              <span className="text-xs font-mono font-bold uppercase tracking-wider">Constructive Mismatch Flag</span>
            </div>
            <h3 className="text-lg font-bold text-[var(--foreground)]">Two-Way Standup Reconciliation</h3>
            <p className="mt-2 text-sm text-[var(--text-muted)] leading-relaxed">
              Developers see the exact same question PMs see:
            </p>

            <div className="mt-5 rounded-xl border border-amber-500/20 bg-amber-500/5 p-4 text-xs font-mono text-[var(--foreground)] space-y-2">
              <p className="text-amber-800 font-bold">Question raised in #team-core standup:</p>
              <p className="text-[var(--text-muted)] leading-relaxed">
                &ldquo;ENG-123 is marked Done by @alex — but I don&apos;t see test assertions in commit a8f41e. Did those tests land under a separate pull request?&rdquo;
              </p>
              <div className="pt-2 flex gap-2">
                <span className="rounded bg-[#fafafc] px-2 py-1 text-[11px] text-[#014251] border border-[var(--line)]">
                  1-Click Answer: &ldquo;Yes, landed in PR #314&rdquo;
                </span>
              </div>
            </div>
          </div>

          {/* Historical Accuracy */}
          <div className="obsidian-panel rounded-2xl p-7">
            <div className="flex items-center gap-2 text-[#014251] mb-4">
              <History className="h-5 w-5" />
              <span className="text-xs font-mono font-bold uppercase tracking-wider">Reliability Tracking</span>
            </div>
            <h3 className="text-lg font-bold text-[var(--foreground)]">Historical Accuracy Over Time</h3>
            <p className="mt-2 text-sm text-[var(--text-muted)] leading-relaxed">
              Per squad, per month: how often claimed progress held up against verified evidence.
            </p>

            <div className="mt-5 space-y-3">
              <div className="flex items-center justify-between text-xs font-mono">
                <span className="text-[var(--text-muted)]">Payments Squad (Rolling 90d)</span>
                <span className="text-[#014251] font-bold">94.2% verified</span>
              </div>
              <div className="h-2 w-full rounded-full bg-[var(--background)] overflow-hidden">
                <div className="h-full bg-brand rounded-full" style={{ width: "94.2%" }} />
              </div>

              <div className="flex items-center justify-between text-xs font-mono pt-2">
                <span className="text-[var(--text-muted)]">Platform Squad (Rolling 90d)</span>
                <span className="text-emerald-700 font-bold">98.1% verified</span>
              </div>
              <div className="h-2 w-full rounded-full bg-[var(--background)] overflow-hidden">
                <div className="h-full bg-emerald-400 rounded-full" style={{ width: "98.1%" }} />
              </div>
            </div>
          </div>
        </div>
      </Section>

      <FeatureGridSection
        title="Everything in The Verification Engine"
        features={product.features}
        variant="default"
        columns={3}
      />

      <FAQBand
        title="About The Verification Engine"
        variant="sky"
        items={[
          {
            question: "Is this engine on by default for every repo?",
            answer:
              "Yes. The Verification Engine is the foundational layer of VeriSprint. When you install the GitHub App, every connected repo gets automated Evidence Ledgers, Confidence Scoring, and Claimed vs. Shipped reconciliation immediately on the Free tier.",
          },
          {
            question: "Which languages and file types does the analysis work on?",
            answer:
              "Analysis runs on the real diff with full file context, so it works on any language in your repo — TypeScript, Python, Go, Rust, and beyond — as well as docs and config file changes. No language-specific setup or parser configuration is required.",
          },
          {
            question: "Can an engineer contest a confidence score?",
            answer:
              "Yes. In the standup digest or dashboard, an engineer can click 'Link Additional Evidence' to associate a separate test PR, an external CI run link, or an architectural RFC, instantly recalculating the score.",
          },
          {
            question: "Does analysis require write access to our GitHub repositories?",
            answer:
              "No. Evidence collection and analysis operate entirely on read permissions (Contents, Metadata, Pull requests). The App manifest also includes Pull requests and Issues write scopes, but those are used solely by the optional PR workflow automation (auto-labeling, documentation review comments) — never for analysis, and the engine cannot push code, modify branches, or delete files.",
          },
        ]}
      />

      <PlatformPagination currentSlug="verification-engine" />

      <ClosingCTABanner
        title="See the Evidence Ledger on"
        accentText="Your Own Commits"
        subtitle="Connect a repo — the Free trial runs 2 days and requires no credit card."
        primaryCta={{ label: "Connect a GitHub Repo", href: INSTALL_URL }}
        secondaryCta={{ label: "Read Verification Docs", href: "/docs" }}
      />
    </>
  );
}
