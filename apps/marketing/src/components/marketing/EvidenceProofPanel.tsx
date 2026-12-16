import { VerdictBadge, type VerdictStatus } from "./VerdictBadge";

interface ProofRow {
  label: string;
  detail: string;
  status: VerdictStatus;
}

interface ProofSpec {
  eyebrow: string;
  title: string;
  scope: string;
  rows: ProofRow[];
}

const PANELS: Record<string, ProofSpec> = {
  overview: {
    eyebrow: "VERISPRINT / EVIDENCE",
    title: "Verification overview",
    scope: "Fictional example · checkout release candidate",
    rows: [
      { label: "Requirements baseline", detail: "4 of 4 acceptance criteria decomposed", status: "verified" },
      { label: "Static diff & wiring", detail: "Coupon flag defaults off in settings.py", status: "contradicted" },
      { label: "Authorized runtime check", detail: "Staging webhook secret not configured", status: "blocked" },
      { label: "Human sign-off", detail: "Pending reviewer decision", status: "inconclusive" },
    ],
  },
  workflow: {
    eyebrow: "VERISPRINT / WORKFLOW",
    title: "Four-step verification trace",
    scope: "Fictional example · scoped audit run",
    rows: [
      { label: "01 Connect repository", detail: "Read-only scoped ref pinned at SHA", status: "verified" },
      { label: "02 Confirm baseline", detail: "Ambiguous criteria flagged before run", status: "verified" },
      { label: "03 Execute checks", detail: "Static diff + test quality analyzed", status: "partial" },
      { label: "04 Human decision", detail: "Reviewer inspects gaps before approval", status: "inconclusive" },
    ],
  },
  auditor: {
    eyebrow: "VERISPRINT / AUDITOR",
    title: "Application surface coverage",
    scope: "Fictional example · 4 surfaces inspected",
    rows: [
      { label: "Authentication & PIN lockout", detail: "bcrypt + 5-attempt lockout in diff", status: "verified" },
      { label: "Role authorization tests", detail: "Test mocks policy subject instead of HTTP", status: "partial" },
      { label: "Checkout discount route", detail: "Feature flag disabled in default config", status: "contradicted" },
      { label: "Payment webhook runtime", detail: "Blocked — sandbox credentials absent", status: "blocked" },
    ],
  },
  requirements: {
    eyebrow: "VERISPRINT / TRACEABILITY",
    title: "Requirement-to-evidence ledger",
    scope: "Fictional example · baseline v2",
    rows: [
      { label: "REQ-01 Expired coupons", detail: "Unreachable behind default-off flag", status: "contradicted" },
      { label: "REQ-02 PIN hashing", detail: "Code + non-tautological unit tests", status: "verified" },
      { label: "REQ-03 Cursor pagination", detail: "Marked TODO in list endpoint", status: "partial" },
      { label: "REQ-04 Feel faster", detail: "No measurable threshold defined", status: "inconclusive" },
    ],
  },
  "pull-request": {
    eyebrow: "VERISPRINT / PULL REQUEST",
    title: "Revision-bound PR check",
    scope: "Fictional example · advisory mode",
    rows: [
      { label: "Commit SHA binding", detail: "Verdict pinned to latest push", status: "verified" },
      { label: "Claimed vs. diff", detail: "PR body claims tests; assert True found", status: "contradicted" },
      { label: "Check mode", detail: "Advisory only until benchmark passes", status: "partial" },
    ],
  },
  agent: {
    eyebrow: "VERISPRINT / AGENT LOOP",
    title: "Independent agent verification",
    scope: "Fictional example · untrusted agent output",
    rows: [
      { label: "Prompt-injection scan", detail: "Reviewer directive quarantined as data", status: "contradicted" },
      { label: "Deterministic rules", detail: "AI model cannot solely issue Verified", status: "verified" },
      { label: "Human approval", detail: "Separate reviewer sign-off required", status: "inconclusive" },
    ],
  },
  regression: {
    eyebrow: "VERISPRINT / CONTINUOUS",
    title: "Revision regression diff",
    scope: "Fictional example · v1.4 -> v1.5",
    rows: [
      { label: "REQ-02 Auth lockout", detail: "Previously verified; unchanged files", status: "verified" },
      { label: "REQ-05 Redirect loops", detail: "Guard moved after return statement", status: "contradicted" },
      { label: "Runtime staging probe", detail: "Awaiting staging deployment", status: "blocked" },
    ],
  },
  milestone: {
    eyebrow: "VERISPRINT / MILESTONE",
    title: "Client delivery review record",
    scope: "Fictional example · Milestone 2 handover",
    rows: [
      { label: "Agreed scope baseline", detail: "Locked before contractor submission", status: "verified" },
      { label: "Sanitized client evidence", detail: "Observations shared without raw secrets", status: "verified" },
      { label: "Disputed finding #2", detail: "Recheck requested; history preserved", status: "partial" },
      { label: "Acceptance decision", detail: "Human sign-off required (not automated)", status: "inconclusive" },
    ],
  },
  report: {
    eyebrow: "VERISPRINT / REPORT",
    title: "Versioned assurance snapshot",
    scope: "Fictional example · export matches UI",
    rows: [
      { label: "Snapshot immutability", detail: "PDF/JSON bound to exact revision", status: "verified" },
      { label: "Disclosed limitations", detail: "Runtime unverified clearly stated", status: "partial" },
      { label: "Blocked checks", detail: "Never folded into a passing average", status: "blocked" },
    ],
  },
  readiness: {
    eyebrow: "VERISPRINT / READINESS",
    title: "Pre-release gate summary",
    scope: "Fictional example · release candidate",
    rows: [
      { label: "Critical security finding", detail: "Blocks readiness regardless of coverage", status: "contradicted" },
      { label: "Migration rollback check", detail: "Backward-compatible schema verified", status: "verified" },
      { label: "Backup restore RPO/RTO", detail: "Pending staging environment", status: "blocked" },
    ],
  },
  trust: {
    eyebrow: "VERISPRINT / TRUST",
    title: "Control & boundary register",
    scope: "Current platform transparency",
    rows: [
      { label: "Tenant isolation", detail: "Server-side workspace scoping tested", status: "verified" },
      { label: "SOC 2 / ISO certifications", detail: "Not held — never claimed", status: "not_assessed" },
      { label: "Legal agreements", detail: "Draft until counsel sign-off (noindex)", status: "blocked" },
    ],
  },
};

export function EvidenceProofPanel({ assetPath }: { assetPath: string }) {
  const key = assetPath.replace(/^\/marketing\//, "").replace(/\.png$/, "");
  const spec = PANELS[key] ?? PANELS.overview;

  return (
    <div className="rounded-[var(--vs-radius-panel)] border border-[var(--dark-line)] bg-[var(--vs-dark)] p-6 text-[var(--vs-dark-ink)] shadow-lg sm:p-7">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--dark-line)] pb-3 text-[11px] font-semibold uppercase tracking-wider">
        <span className="text-[var(--vs-accent)]">{spec.eyebrow}</span>
        <span className="rounded-full border border-[var(--dark-line)] bg-[var(--vs-dark-surface)] px-2.5 py-0.5 text-[var(--vs-dark-muted)]">
          Illustrative example
        </span>
      </div>

      <div className="mt-4">
        <h2 className="font-heading text-lg font-bold text-white">{spec.title}</h2>
        <p className="mt-0.5 text-xs text-[var(--vs-dark-muted)]">{spec.scope}</p>
      </div>

      <ul className="mt-5 space-y-2.5">
        {spec.rows.map((row) => (
          <li
            key={row.label}
            className="flex flex-col gap-2 rounded-xl border border-[var(--dark-line)] bg-[var(--vs-dark-surface)] px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="min-w-0">
              <p className="text-sm font-semibold text-white">{row.label}</p>
              <p className="mt-0.5 text-xs text-[var(--vs-dark-muted)]">{row.detail}</p>
            </div>
            <div className="shrink-0">
              <VerdictBadge status={row.status} />
            </div>
          </li>
        ))}
      </ul>

      <p className="mt-4 border-t border-[var(--dark-line)] pt-3 text-[11px] text-[var(--vs-dark-muted)]">
        Illustrative example — not a live customer report.
      </p>
    </div>
  );
}
