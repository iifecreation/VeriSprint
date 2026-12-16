/**
 * Honest capability registry reflecting verified runtime status in this repository.
 * Never mark a capability `available` without verified backend/integration evidence.
 */

export type CapabilityStatus =
  | "available"
  | "pilot"
  | "planned"
  | "temporarily_unavailable"
  | "retired";

export interface CapabilityEntry {
  id: string;
  label: string;
  status: CapabilityStatus;
  summary: string;
  evidence: string;
}

export const CAPABILITY_REGISTRY: Record<string, CapabilityEntry> = {
  contact_form: {
    id: "contact_form",
    label: "Lead & contact intake",
    status: "available",
    summary: "Persists submissions to PostgreSQL via POST /contact with rate limiting.",
    evidence: "apps/api/app/routers/contact.py + pytest suite",
  },
  status_monitor: {
    id: "status_monitor",
    label: "Live readiness probe",
    status: "available",
    summary: "Reads GET /health/ready and reports Unknown when unreachable.",
    evidence: "apps/api/app/main.py::health_ready",
  },
  auth_handoff: {
    id: "auth_handoff",
    label: "Workspace sign-in",
    status: "available",
    summary: "Hands off to existing apps/web /login route.",
    evidence: "apps/web/src/app/login",
  },
  verification_engine_v2: {
    id: "verification_engine_v2",
    label: "Hybrid verification engine",
    status: "pilot",
    summary: "Deterministic diff analysis + optional bounded AI judge; advisory until independent human blind holdout passes.",
    evidence: "docs/transformation/adr/0007-hybrid-verification-engine.md",
  },
  github_app: {
    id: "github_app",
    label: "GitHub repository integration",
    status: "pilot",
    summary: "App credentials verified; checks: write permission and staging webhook URL pending.",
    evidence: "Read-only GitHub App verification 2026-12-15",
  },
  runtime_auditor: {
    id: "runtime_auditor",
    label: "Isolated runtime auditor",
    status: "planned",
    summary: "Awaiting isolated staging runner infrastructure.",
    evidence: "docs/transformation/release-candidate.md",
  },
  billing_checkout: {
    id: "billing_checkout",
    label: "Self-serve checkout",
    status: "temporarily_unavailable",
    summary: "Stripe checkout intentionally on hold; quote-only workflow active.",
    evidence: "apps/api/tests/test_missing_credentials.py",
  },
  jira_sync: {
    id: "jira_sync",
    label: "Jira requirement sync",
    status: "planned",
    summary: "Client implemented; live workspace credentials unverified.",
    evidence: "apps/api/app/integrations/jira_client.py",
  },
  linear_sync: {
    id: "linear_sync",
    label: "Linear issue sync",
    status: "planned",
    summary: "Client implemented; live workspace credentials unverified.",
    evidence: "apps/api/app/integrations/linear_client.py",
  },
  agent_mcp: {
    id: "agent_mcp",
    label: "MCP & CLI verification",
    status: "pilot",
    summary: "Scoped MCP tools implemented; advisory mode only until benchmark passes.",
    evidence: "apps/api/app/mcp_server.py",
  },
};

export function getCapabilityBadge(status: CapabilityStatus): {
  label: string;
  tone: "verified" | "warning" | "neutral";
} {
  switch (status) {
    case "available":
      return { label: "Available", tone: "verified" };
    case "pilot":
      return { label: "Pilot / Advisory", tone: "warning" };
    case "temporarily_unavailable":
      return { label: "Quote only", tone: "warning" };
    case "planned":
    case "retired":
    default:
      return { label: "Planned", tone: "neutral" };
  }
}
