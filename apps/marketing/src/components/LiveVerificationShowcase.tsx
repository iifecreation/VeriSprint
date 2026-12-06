"use client";

import { useState } from "react";
import { motion, useReducedMotion } from "framer-motion";
import {
  AlertTriangle,
  CheckCircle2,
  FileCode2,
  GitCommit,
  Lock,
  MessagesSquare,
  Radar,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

type ShowcaseTabId = "ledger" | "reconcile" | "chat" | "portal";

const TABS: { id: ShowcaseTabId; label: string; icon: typeof ShieldCheck }[] = [
  { id: "ledger", label: "Evidence Ledger", icon: ShieldCheck },
  { id: "reconcile", label: "Claimed vs. Shipped", icon: Radar },
  { id: "chat", label: "AI Repo Chat", icon: MessagesSquare },
  { id: "portal", label: "Client Portal", icon: Lock },
];

export function LiveVerificationShowcase() {
  const [activeTab, setActiveTab] = useState<ShowcaseTabId>("ledger");
  const prefersReduced = useReducedMotion();

  return (
    <div className="rounded-2xl border border-white/15 bg-[#091215]/95 shadow-[0_30px_90px_-20px_rgba(0,0,0,0.9),0_0_60px_-15px_rgba(79,184,196,0.28)] overflow-hidden backdrop-blur-xl">
      {/* Window Chrome + Interactive Mode Switcher */}
      <div className="flex flex-col gap-3 border-b border-[var(--line)] bg-[#060b0d]/90 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <div className="flex gap-1.5" aria-hidden>
            <span className="h-2.5 w-2.5 rounded-full bg-rose-500/80" />
            <span className="h-2.5 w-2.5 rounded-full bg-amber-400/80" />
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/80" />
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-md border border-white/10 bg-white/[0.04] px-2 py-0.5 font-mono text-[11px] text-[var(--text-muted)]">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
            verisprint-engine ~ main
          </span>
        </div>

        <div
          role="tablist"
          aria-label="Engine preview modes"
          className="flex items-center gap-1 overflow-x-auto rounded-xl border border-white/10 bg-[#0c1518] p-1 no-scrollbar"
        >
          {TABS.map((tab) => {
            const Icon = tab.icon;
            const selected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setActiveTab(tab.id)}
                className={`relative flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                  selected ? "text-[#04201f]" : "text-[var(--text-muted)] hover:text-[var(--foreground)]"
                }`}
              >
                {selected && (
                  <motion.span
                    layoutId={prefersReduced ? undefined : "showcase-active-tab"}
                    transition={{ type: "spring", stiffness: 400, damping: 32 }}
                    className="absolute inset-0 rounded-lg bg-brand shadow-[0_0_16px_rgba(79,184,196,0.4)]"
                  />
                )}
                <Icon className="relative z-10 h-3.5 w-3.5" strokeWidth={2.2} aria-hidden />
                <span className="relative z-10">{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Main Split Workbench */}
      <div className="grid min-h-[370px] md:grid-cols-12">
        {/* Left Sidebar: Live Ingestion Queue */}
        <div className="hidden border-r border-[var(--line)] bg-[#070e11]/80 p-4 font-mono text-xs md:col-span-4 md:block">
          <p className="mb-3 text-[10px] font-bold uppercase tracking-wider text-[var(--text-dim)]">
            Verified Activity Stream
          </p>
          <div className="space-y-2.5">
            {[
              { key: "ENG-409", msg: "PR #1042 merged", score: "90/100", tone: "text-emerald-300 bg-emerald-500/15 border-emerald-500/30" },
              { key: "ENG-123", msg: "Ticket marked Done", score: "Flagged", tone: "text-amber-300 bg-amber-500/15 border-amber-500/30" },
              { key: "SEC-88", msg: "Push c3f9a1b analyzed", score: "94/100", tone: "text-teal-300 bg-teal-500/15 border-teal-500/30" },
            ].map((row) => (
              <div
                key={row.key}
                className="rounded-xl border border-white/[0.07] bg-white/[0.025] p-3 transition-colors hover:border-[var(--accent-neon)]/30"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-[var(--foreground)]">{row.key}</span>
                  <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${row.tone}`}>
                    {row.score}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-[var(--text-dim)]">{row.msg}</p>
              </div>
            ))}
          </div>

          <div className="mt-5 rounded-xl border border-[var(--accent-neon)]/20 bg-[var(--accent-neon)]/5 p-3">
            <p className="text-[10px] font-bold uppercase tracking-wider text-[var(--accent-text-safe)]">
              Tamper-evident storage
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-[var(--text-muted)]">
              Every Evidence Item carries a SHA-256 content digest and append-only DB enforcement.
            </p>
          </div>
        </div>

        {/* Right Interactive Inspector */}
        <div className="p-6 md:col-span-8">
          {activeTab === "ledger" && (
            <motion.div
              key="ledger"
              initial={prefersReduced ? { opacity: 1 } : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.22 }}
              className="space-y-5"
            >
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--line)] pb-4">
                  <div>
                    <div className="flex items-center gap-2 font-mono text-xs text-[var(--accent-text-safe)]">
                      <GitCommit className="h-4 w-4" />
                      <span>PR #1042 • commit c3f9a1b → ENG-409</span>
                    </div>
                    <h3 className="mt-1 text-base font-bold text-[var(--foreground)]">
                      Idempotent webhook replay &amp; retry backoff
                    </h3>
                  </div>
                  <div className="text-right">
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/35 bg-emerald-500/15 px-3 py-1 font-mono text-xs font-bold text-emerald-300">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Confidence: 90 / 100
                    </span>
                  </div>
                </div>

                {/* Deterministic score bar */}
                <div className="space-y-2 rounded-xl border border-white/10 bg-[#060b0d]/80 p-4 font-mono text-xs">
                  <div className="flex items-center justify-between text-[var(--text-muted)]">
                    <span>Deterministic formula breakdown</span>
                    <span className="text-[var(--accent-text-safe)]">+50 shipped • +25 tests • +15 call graph</span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-white/10">
                    <motion.div
                      initial={{ width: prefersReduced ? "90%" : "0%" }}
                      animate={{ width: "90%" }}
                      transition={{ duration: 0.7, ease: "easeOut" }}
                      className="h-full rounded-full bg-gradient-to-r from-[#4fb8c4] to-[#34d399]"
                    />
                  </div>
                </div>

                {/* Evidence Items */}
                <div className="grid gap-2.5 font-mono text-xs">
                  {[
                    {
                      tag: "summary",
                      file: "app/routers/billing.py",
                      text: "Persists failed provider deliveries to webhook_events before returning HTTP 500.",
                    },
                    {
                      tag: "test_added",
                      file: "tests/test_security_hardening.py",
                      text: "Asserts duplicate delivery suppression and operator replay transition to processed.",
                    },
                    {
                      tag: "call_graph",
                      file: "app/routers/admin.py",
                      text: "Connects POST /admin/webhooks/{id}/replay to dispatch_stripe_event.",
                    },
                  ].map((item) => (
                    <div
                      key={item.tag}
                      className="flex items-start gap-3 rounded-xl border border-white/[0.08] bg-white/[0.03] p-3"
                    >
                      <span className="shrink-0 rounded-md bg-[var(--accent-neon)]/15 px-2 py-0.5 text-[10px] font-bold uppercase text-[var(--accent-text-safe)]">
                        {item.tag}
                      </span>
                      <div className="min-w-0">
                        <span className="flex items-center gap-1.5 text-[11px] text-[var(--text-dim)]">
                          <FileCode2 className="h-3 w-3 shrink-0" />
                          {item.file}
                        </span>
                        <p className="mt-1 text-[var(--foreground)]">{item.text}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </motion.div>
            )}

            {activeTab === "reconcile" && (
              <motion.div
                key="reconcile"
                initial={prefersReduced ? { opacity: 1 } : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={prefersReduced ? { opacity: 0 } : { opacity: 0, y: -6 }}
                transition={{ duration: 0.2 }}
                className="space-y-5"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--line)] pb-4">
                  <div className="flex items-center gap-2.5">
                    <span className="rounded-md bg-[var(--accent-neon)]/15 px-2.5 py-1 font-mono text-xs font-bold text-[var(--accent-text-safe)]">
                      ENG-123
                    </span>
                    <span className="rounded-full border border-amber-500/35 bg-amber-500/15 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-amber-300">
                      Claimed Done in Linear
                    </span>
                  </div>
                  <span className="font-mono text-xs text-[var(--text-dim)]">Flag type: claimed_not_shipped</span>
                </div>

                <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4">
                  <div className="flex items-start gap-3">
                    <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-300" />
                    <div>
                      <p className="font-mono text-[11px] font-bold uppercase tracking-wider text-amber-300">
                        Shared Question • Two-Way Visibility
                      </p>
                      <p className="mt-1.5 text-sm leading-relaxed text-[var(--foreground)]">
                        &ldquo;ENG-123 is marked Done, and <code className="font-mono text-amber-200">refund_handler.py</code> was edited —
                        but no test file was modified in linked commits. Did the tests land under another PR?&rdquo;
                      </p>
                    </div>
                  </div>
                </div>

                <div className="grid gap-3 font-mono text-xs sm:grid-cols-2">
                  <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
                    <p className="text-[10px] uppercase tracking-wider text-[var(--text-dim)]">Acceptance Criteria</p>
                    <p className="mt-1.5 text-[var(--text-muted)]">Retry loop must include idempotency integration tests.</p>
                  </div>
                  <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
                    <p className="text-[10px] uppercase tracking-wider text-[var(--text-dim)]">Observed Diff Evidence</p>
                    <p className="mt-1.5 text-amber-300">0 test_added items • 1 unresolved test_missing signal</p>
                  </div>
                </div>
              </motion.div>
            )}

            {activeTab === "chat" && (
              <motion.div
                key="chat"
                initial={prefersReduced ? { opacity: 1 } : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={prefersReduced ? { opacity: 0 } : { opacity: 0, y: -6 }}
                transition={{ duration: 0.2 }}
                className="space-y-4"
              >
                <div className="rounded-xl border border-white/10 bg-[#060b0d]/85 p-3.5 font-mono text-xs text-[var(--foreground)]">
                  <span className="text-[var(--accent-text-safe)]">you &gt; </span>
                  Did we ship cross-tenant evidence isolation and SSO issuer binding this sprint?
                </div>

                <div className="rounded-xl border border-[var(--accent-neon)]/25 bg-[var(--accent-neon)]/[0.06] p-4 space-y-3">
                  <div className="flex items-center gap-2 font-mono text-[11px] font-bold uppercase tracking-wider text-[var(--accent-text-safe)]">
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>pgvector + FTS Evidence Answer</span>
                  </div>
                  <p className="text-sm leading-relaxed text-[var(--foreground)]">
                    Yes — commit <code className="font-mono text-[var(--accent-text-safe)]">8e4d12f</code> added composite{" "}
                    <code className="font-mono text-[var(--accent-text-safe)]">(sso_provider, sso_subject)</code> uniqueness on users and scoped all evidence queries through repo/commit ownership.
                  </p>
                  <div className="flex flex-wrap gap-2 pt-1 font-mono text-[11px]">
                    {[
                      "app/db/evidence_queries.py",
                      "app/db/models.py#uq_users_sso_provider_subject",
                      "tests/test_tenant_isolation.py",
                    ].map((citation) => (
                      <span
                        key={citation}
                        className="rounded-md border border-white/10 bg-[#060b0d]/80 px-2.5 py-1 text-[var(--text-muted)]"
                      >
                        {citation}
                      </span>
                    ))}
                  </div>
                </div>
              </motion.div>
            )}

            {activeTab === "portal" && (
              <motion.div
                key="portal"
                initial={prefersReduced ? { opacity: 1 } : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={prefersReduced ? { opacity: 0 } : { opacity: 0, y: -6 }}
                transition={{ duration: 0.2 }}
                className="space-y-4"
              >
                <div className="flex items-center justify-between border-b border-[var(--line)] pb-4">
                  <div>
                    <p className="font-mono text-[10px] font-bold uppercase tracking-wider text-[var(--accent-text-safe)]">
                      Public Tokenized Portal • Read-Only
                    </p>
                    <h3 className="mt-1 text-base font-bold text-[var(--foreground)]">
                      Milestone Delivery Proof — Acme Billing Portal
                    </h3>
                  </div>
                  <span className="rounded-full border border-emerald-500/35 bg-emerald-500/15 px-3 py-1 font-mono text-xs font-semibold text-emerald-300">
                    Zero source code exposed
                  </span>
                </div>

                <div className="space-y-2.5">
                  {[
                    { title: "Single-use refresh session rotation & HttpOnly cookies", conf: "96% verified", status: "Delivered" },
                    { title: "Automated workspace retention & GDPR erasure endpoint", conf: "92% verified", status: "Delivered" },
                    { title: "Jira & Linear bidirectional ticket status sync", conf: "88% verified", status: "Delivered" },
                  ].map((milestone) => (
                    <div
                      key={milestone.title}
                      className="flex flex-col justify-between gap-2 rounded-xl border border-white/10 bg-white/[0.03] p-3.5 sm:flex-row sm:items-center"
                    >
                      <div className="flex items-center gap-2.5">
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                        <span className="text-sm font-medium text-[var(--foreground)]">{milestone.title}</span>
                      </div>
                      <span className="shrink-0 font-mono text-xs text-[var(--accent-text-safe)]">{milestone.conf}</span>
                    </div>
                  ))}
                </div>
              </motion.div>
            )}
          </div>
      </div>
    </div>
  );
}
