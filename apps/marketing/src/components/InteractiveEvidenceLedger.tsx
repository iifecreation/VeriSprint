"use client";

import { useLayoutEffect, useRef, useState } from "react";
import gsap from "gsap";
import { DrawSVGPlugin } from "gsap/DrawSVGPlugin";
import { FileCode2 } from "lucide-react";
import { GsapScrambleBadge } from "@/components/GsapMotion";
import { ExampleBadge } from "@/components/ui";

type EvidenceItem = {
  kind: string;
  badge: string;
  badgeColor: string;
  file: string;
  title: string;
  desc: string;
  code: string;
};

type LedgerTicket = {
  key: string;
  repo: string;
  prStatus: string;
  prBadgeColor: string;
  title: string;
  score: number;
  summary: string;
  items: EvidenceItem[];
};

const TICKETS: LedgerTicket[] = [
  {
    key: "ENG-409",
    repo: "acme/billing-service",
    prStatus: "PR #312 Merged",
    prBadgeColor: "bg-emerald-50 text-emerald-800 border-emerald-200",
    title: "Implement Stripe Webhook Idempotency & Retries",
    score: 88,
    summary: "Net Confidence Rationale: +88 pts",
    items: [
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
    ],
  },
  {
    key: "ENG-412",
    repo: "acme/auth-gateway",
    prStatus: "PR #318 Marked Done",
    prBadgeColor: "bg-amber-50 text-amber-800 border-amber-200",
    title: "Add OAuth Refresh Token Rotation Middleware",
    score: 54,
    summary: "Net Confidence Rationale: 54 pts (Flag Raised)",
    items: [
      {
        kind: "missing_tests",
        badge: "-26 pts",
        badgeColor: "bg-rose-50 text-rose-800 border-rose-200",
        file: "middleware/oauth_refresh.ts:1-64",
        title: "No Rotation Failure or Replay Tests",
        desc: "Marked Done in Linear, yet diff introduces token rotation branches without test coverage for expired refresh chains.",
        code: "if (token.reused) {\n  // Missing test case verifying family revocation\n  await revokeTokenFamily(token.familyId);\n}",
      },
      {
        kind: "handler_wired",
        badge: "+22 pts",
        badgeColor: "bg-indigo-50 text-indigo-800 border-indigo-200",
        file: "routes/session.ts:39",
        title: "Middleware Mounted on Session Refresh Route",
        desc: "Confirmed middleware executes ahead of session issuance and passes rotated token claims downstream.",
        code: "router.post(\"/oauth/refresh\", rotateRefreshToken, issueAccessJwt);",
      },
      {
        kind: "stubbed_path",
        badge: "-14 pts",
        badgeColor: "bg-amber-50 text-amber-800 border-amber-200",
        file: "middleware/oauth_refresh.ts:51",
        title: "Grace Window Returns Static Placeholder",
        desc: "Clock-skew grace handler logs a placeholder comment instead of checking persisted lease expiry.",
        code: "// FIXME: enforce 15s clock skew lease window once Redis store lands\nreturn next();",
      },
    ],
  },
  {
    key: "ENG-419",
    repo: "acme/core-api",
    prStatus: "PR #324 Merged",
    prBadgeColor: "bg-emerald-50 text-emerald-800 border-emerald-200",
    title: "Enforce Workspace Tenant Scoping on Export Queries",
    score: 96,
    summary: "Net Confidence Rationale: +96 pts",
    items: [
      {
        kind: "integration_tests",
        badge: "+34 pts",
        badgeColor: "bg-emerald-50 text-emerald-800 border-emerald-200",
        file: "tests/export_isolation_test.py:18-92",
        title: "Cross-Tenant Isolation Suite Added",
        desc: "Tests verify Workspace A JWT fails with HTTP 403 when querying Workspace B export IDs.",
        code: "def test_export_blocks_cross_tenant_read(client_a, export_b):\n    res = client_a.get(f\"/api/v1/exports/{export_b.id}\")\n    assert res.status_code == 403",
      },
      {
        kind: "criteria_match",
        badge: "+30 pts",
        badgeColor: "bg-teal-50 text-teal-800 border-teal-200",
        file: "app/routers/exports.py:44",
        title: "100% Acceptance Criteria Match",
        desc: "Every export SQL query binds `workspace_id = current_user.workspace_id` and records an immutable audit event.",
        code: "stmt = select(ExportRow).where(\n    ExportRow.id == export_id,\n    ExportRow.workspace_id == actor.workspace_id,\n)",
      },
      {
        kind: "audit_logged",
        badge: "+18 pts",
        badgeColor: "bg-indigo-50 text-indigo-800 border-indigo-200",
        file: "app/services/audit.py:61",
        title: "CSV Export Logged with Actor Metadata",
        desc: "Before/after state and caller workspace captured on every audit export.",
        code: "await record_audit_event(db, action=\"export.csv\", actor_id=actor.id)",
      },
    ],
  },
];

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function InteractiveEvidenceLedger() {
  const [selectedKey, setSelectedKey] = useState<string>("ENG-409");
  const ringRef = useRef<SVGCircleElement>(null);
  const itemsRef = useRef<HTMLDivElement>(null);

  const ticket = TICKETS.find((t) => t.key === selectedKey) ?? TICKETS[0];

  useLayoutEffect(() => {
    if (prefersReducedMotion()) return;
    gsap.registerPlugin(DrawSVGPlugin);

    const ctx = gsap.context(() => {
      if (ringRef.current) {
        gsap.fromTo(
          ringRef.current,
          { drawSVG: "0%" },
          {
            drawSVG: `0% ${ticket.score}%`,
            duration: 0.78,
            ease: "power3.out",
          }
        );
      }

      if (itemsRef.current) {
        const rows = Array.from(itemsRef.current.children) as HTMLElement[];
        if (rows.length > 0) {
          gsap.fromTo(
            rows,
            { opacity: 0, y: 16 },
            {
              opacity: 1,
              y: 0,
              duration: 0.45,
              stagger: 0.06,
              ease: "power2.out",
              clearProps: "transform",
            }
          );
        }
      }
    });

    return () => ctx.revert();
  }, [ticket.key, ticket.score]);

  const ringStroke = ticket.score >= 85 ? "#014251" : ticket.score >= 70 ? "#0f766e" : "#d97706";

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      {/* Interactive Specimen Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#e7e9f0] bg-white p-3 shadow-xs">
        <span className="px-2 font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
          Inspect Ticket Specimen <ExampleBadge className="ml-2 align-middle" />
        </span>
        <div role="tablist" aria-label="Evidence ledger tickets" className="flex flex-wrap gap-1.5">
          {TICKETS.map((item) => {
            const active = item.key === ticket.key;
            return (
              <button
                key={item.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setSelectedKey(item.key)}
                className={`cursor-pointer rounded-xl px-3.5 py-2 font-mono text-xs font-semibold transition-all ${
                  active
                    ? "bg-[#014251] text-white shadow-xs"
                    : "text-[#52576b] hover:bg-[#f4f5f9] hover:text-[#111111]"
                }`}
              >
                {item.key} · {item.score}/100
              </button>
            );
          })}
        </div>
      </div>

      {/* Main Ledger Card */}
      <div className="obsidian-panel rounded-2xl shadow-xl overflow-hidden">
        <div className="bg-[var(--background)] border-b border-[var(--line)] p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <GsapScrambleBadge
                text={ticket.key}
                className="rounded-md bg-brand/15 px-2.5 py-1 text-xs font-mono font-bold text-brand"
              />
              <span className="text-xs text-[var(--text-dim)] font-mono">repo: {ticket.repo}</span>
              <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${ticket.prBadgeColor}`}>
                {ticket.prStatus}
              </span>
            </div>
            <h3 className="text-xl font-bold text-[var(--foreground)] mt-2">{ticket.title}</h3>
          </div>

          <div className="flex items-center gap-4 bg-[var(--surface)] border border-[var(--line)] rounded-xl px-5 py-3 shrink-0">
            <div className="text-right">
              <span className="block text-[11px] font-mono text-[var(--text-dim)] uppercase">Confidence Score</span>
              <span className="block text-2xl font-bold font-mono text-brand">{ticket.score} / 100</span>
            </div>
            <div className="relative h-[58px] w-[58px] shrink-0">
              <svg viewBox="0 0 36 36" className="h-full w-full -rotate-90" aria-hidden>
                <circle cx="18" cy="18" r="14" fill="none" stroke="#e2e6f0" strokeWidth="3.2" />
                <circle
                  ref={ringRef}
                  cx="18"
                  cy="18"
                  r="14"
                  fill="none"
                  stroke={ringStroke}
                  strokeWidth="3.2"
                  strokeLinecap="round"
                />
              </svg>
              <span className="absolute inset-0 flex items-center justify-center font-mono text-xs font-bold text-[#014251]">
                {ticket.score}%
              </span>
            </div>
          </div>
        </div>

        <div className="p-6 md:p-8 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-[var(--line)]/60">
            <h4 className="text-sm font-mono uppercase tracking-wider text-[var(--text-dim)]">
              Structured Evidence Items ({ticket.items.length} Discovered)
            </h4>
            <span className="text-xs text-[#014251] font-mono font-semibold">{ticket.summary}</span>
          </div>

          <div ref={itemsRef} className="space-y-4">
            {ticket.items.map((item) => (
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
    </div>
  );
}
