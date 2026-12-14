"use client";

import { useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AlertTriangle, CheckCircle2, ShieldAlert, ShieldCheck } from "lucide-react";
import { DsBadge, DsCard, Heading, MetricValue, ProgressBar, SectionTitle } from "./primitives";
import { BrowserFrame } from "./overlays";

const COVERAGE_SERIES = [
  { sprint: "Wk 1", claimed: 82, verified: 51 },
  { sprint: "Wk 2", claimed: 88, verified: 64 },
  { sprint: "Wk 3", claimed: 91, verified: 72 },
  { sprint: "Wk 4", claimed: 94, verified: 84 },
  { sprint: "Wk 5", claimed: 96, verified: 89 },
  { sprint: "Wk 6", claimed: 98, verified: 93 },
];

const WORKFLOW_STEPS = [
  "1. PRD, spec, or Jira/Linear tickets uploaded",
  "2. Editable requirements extracted (REQ-1..N)",
  "3. Repository commits & unified diffs indexed",
  "4. 12-dimension static code & secret scan",
  "5. Opt-in sandboxed staging HTTP probes",
  "6. Continuous regression diff on every push",
  "7. Human milestone sign-off & Client Portal PDF",
];

const AVAILABILITY_ITEMS: { name: string; status: "available" | "beta" | "planned"; note: string }[] = [
  { name: "Requirement-to-Implementation Verification", status: "available", note: "PRD/spec extraction + Jira/Linear import" },
  { name: "12-Dimension Static Application Auditor", status: "available", note: "Secrets, stubs, mocks, dead UI, SQL & env checks" },
  { name: "Opt-in Sandboxed Staging Runtime Probes", status: "available", note: "SSRF-blocked GET-only probes + HTML link/form scan" },
  { name: "MCP & GitHub Action Agent Verification Loop", status: "available", note: "submit_claim, get_verification, list_gaps, CLI" },
  { name: "Contractor Milestone Sign-Off & Client PDF", status: "available", note: "White-label portal + immutable audit trail" },
  { name: "Playwright Full Authenticated User-Flow Runner", status: "beta", note: "Isolated staging browser walkthroughs" },
  { name: "Multi-Workspace Procurement Compliance Packs", status: "planned", note: "Quarterly vendor assurance exports" },
];

const INTEGRATIONS = [
  { name: "GitHub", detail: "App webhooks & PR diffs" },
  { name: "Jira", detail: "Requirement & ticket sync" },
  { name: "Linear", detail: "Cycle & issue import" },
  { name: "Slack", detail: "Regression & digest alerts" },
  { name: "MCP", detail: "Claude Code, Cursor, Codex" },
  { name: "Stripe & Paystack", detail: "Workspace billing" },
  { name: "OIDC & SCIM", detail: "Enterprise SSO provisioning" },
  { name: "Webhooks", detail: "SSRF-validated JSON events" },
];

export function AssuranceOverviewPreview() {
  return (
    <BrowserFrame url="app.verisprint.dev/assurance">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <DsBadge tone="brand">Assurance Overview</DsBadge>
          <Heading as="h3" scale="card" className="mt-2">
            Claimed vs. Independently Verified Coverage
          </Heading>
        </div>
        <div className="flex gap-5">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-dim)]">Verified</p>
            <p className="text-xl">
              <MetricValue value="93%" className="text-emerald-700" />
            </p>
          </div>
          <div>
            <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-dim)]">Open Gaps</p>
            <p className="text-xl">
              <MetricValue value="4" className="text-amber-700" />
            </p>
          </div>
        </div>
      </div>

      <div className="mt-5 h-52 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={COVERAGE_SERIES} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e7e9f0" />
            <XAxis dataKey="sprint" tick={{ fontSize: 11, fill: "#6f7589" }} />
            <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#6f7589" }} unit="%" />
            <Tooltip />
            <Area type="monotone" dataKey="claimed" name="Claimed Complete" stroke="#94a3b8" fill="#f1f5f9" strokeWidth={2} />
            <Area type="monotone" dataKey="verified" name="Verified by Evidence" stroke="#014251" fill="#d9f0f3" strokeWidth={2.5} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3 font-mono text-[11px] text-[var(--text-dim)]">
        Illustrative product preview using sample data — authenticated dashboards always query real repository records.
      </p>
    </BrowserFrame>
  );
}

export function VerificationWorkflow() {
  const [active, setActive] = useState(3);
  return (
    <DsCard showcase>
      <DsBadge tone="brand">7-Stage Verification Pipeline</DsBadge>
      <Heading as="h3" scale="card" className="mt-2">
        From Claim to Auditable Readiness Verdict
      </Heading>
      <ol className="mt-5 space-y-2">
        {WORKFLOW_STEPS.map((step, idx) => (
          <li key={step}>
            <button
              type="button"
              onClick={() => setActive(idx)}
              className={`flex w-full items-center justify-between rounded-xl border px-3.5 py-2.5 text-left text-xs font-medium transition-colors cursor-pointer ${
                active === idx
                  ? "border-[#014251] bg-[#eef7f8] text-[#014251] font-semibold"
                  : "border-[var(--line)] bg-white text-[var(--text-muted)] hover:border-[#cde0e4]"
              }`}
            >
              <span>{step}</span>
              <CheckCircle2 className={`h-4 w-4 shrink-0 ${active >= idx ? "text-emerald-600" : "text-slate-300"}`} aria-hidden />
            </button>
          </li>
        ))}
      </ol>
    </DsCard>
  );
}

export function AssuranceRiskPreview() {
  return (
    <DsCard showcase className="space-y-3">
      <DsBadge tone="danger">Application Risk &amp; Anomaly Detection</DsBadge>
      <Heading as="h3" scale="card">
        Catches What Coding Agents Overlook
      </Heading>
      <div className="space-y-2.5 pt-2">
        <div className="flex items-start justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50/70 p-3.5">
          <div className="flex items-start gap-2.5">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" aria-hidden />
            <div>
              <p className="text-xs font-semibold text-rose-950">Unauthenticated JSON leak on /api/admin</p>
              <p className="mt-0.5 text-[11px] text-rose-900/80">Runtime staging probe received HTTP 200 without credentials.</p>
            </div>
          </div>
          <DsBadge tone="danger">Critical</DsBadge>
        </div>

        <div className="flex items-start justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50/70 p-3.5">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden />
            <div>
              <p className="text-xs font-semibold text-amber-950">Unimplemented stub in app/billing/refunds.py</p>
              <p className="mt-0.5 text-[11px] text-amber-900/80">Static diff scan detected `raise NotImplementedError` in production code.</p>
            </div>
          </div>
          <DsBadge tone="warning">High</DsBadge>
        </div>

        <div className="flex items-start justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/70 p-3.5">
          <div className="flex items-start gap-2.5">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" aria-hidden />
            <div>
              <p className="text-xs font-semibold text-emerald-950">Workspace tenant isolation verified</p>
              <p className="mt-0.5 text-[11px] text-emerald-900/80">Cross-workspace isolation tests and RBAC guards passed.</p>
            </div>
          </div>
          <DsBadge tone="success">Verified</DsBadge>
        </div>
      </div>
      <p className="font-mono text-[11px] text-[var(--text-dim)]">Illustrative findings preview.</p>
    </DsCard>
  );
}

export function ClaimComparisonPreview() {
  return (
    <DsCard showcase className="space-y-4">
      <DsBadge tone="brand">Contractor Milestone Evidence</DsBadge>
      <Heading as="h3" scale="card">
        Milestone 2 ($1,500 of $5,000 Contract)
      </Heading>
      <div className="space-y-3">
        <ProgressBar value={100} label="User registration & RBAC (Verified)" />
        <ProgressBar value={55} label="Stripe checkout & webhooks (Partial — missing refund tests)" />
        <ProgressBar value={0} label="Automated refund webhooks (Missing)" />
      </div>
      <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-raised)] p-3.5 text-xs text-[var(--text-muted)]">
        <strong className="text-[var(--foreground)]">Human Review Required:</strong> VeriSprint provides independent
        implementation evidence to support milestone sign-off — it never auto-authorizes payment.
      </div>
    </DsCard>
  );
}

export function IntegrationLogoGrid() {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {INTEGRATIONS.map((item) => (
        <DsCard key={item.name} className="p-4">
          <p className="font-heading text-sm font-bold text-[var(--foreground)]">{item.name}</p>
          <p className="mt-1 text-xs text-[var(--text-muted)]">{item.detail}</p>
        </DsCard>
      ))}
    </div>
  );
}

export function ProductAvailabilityMatrix() {
  return (
    <DsCard className="overflow-hidden p-0">
      <div className="border-b border-[var(--line)] px-5 py-3.5">
        <SectionTitle
          title="Platform Availability"
          description="Transparent distinction between capabilities shipping today, in beta, and planned."
        />
      </div>
      <div className="divide-y divide-[var(--line)]">
        {AVAILABILITY_ITEMS.map((item) => (
          <div key={item.name} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 text-xs">
            <div>
              <p className="font-semibold text-[var(--foreground)]">{item.name}</p>
              <p className="mt-0.5 text-[var(--text-muted)]">{item.note}</p>
            </div>
            <DsBadge tone={item.status === "available" ? "success" : item.status === "beta" ? "warning" : "default"}>
              {item.status === "available" ? "Available" : item.status === "beta" ? "Beta" : "Planned"}
            </DsBadge>
          </div>
        ))}
      </div>
    </DsCard>
  );
}
