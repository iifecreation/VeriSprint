"use client";

import type { MilestoneDetail, MilestoneStatus } from "@/lib/api";
import { Badge } from "@/components/ui";

const STATUS: Record<MilestoneStatus, { label: string; tone: "default" | "warning" | "success" | "danger" | "brand" }> = {
  open: { label: "Open", tone: "default" },
  submitted: { label: "Waiting for decision", tone: "brand" },
  changes_requested: { label: "Changes requested", tone: "warning" },
  accepted: { label: "Accepted", tone: "success" },
  rejected: { label: "Rejected", tone: "danger" },
  disputed: { label: "Disputed", tone: "warning" },
};

const READINESS: Record<string, string> = {
  ready_verified: "Ready (verified)",
  ready_static_only: "Ready (static evidence only)",
  needs_review: "Needs review",
  not_ready: "Not Ready",
  not_audited: "Not Audited",
};

const EVENT_LABEL: Record<string, string> = {
  created: "Milestone created",
  submitted: "Delivery submitted",
  checked: "Verification check",
  decision: "Decision",
  comment: "Comment",
  dispute: "Dispute",
  recheck_requested: "Recheck requested",
  client_access_granted: "Shared with client",
  client_access_revoked: "Client access revoked",
};

const DECISION_LABEL: Record<string, string> = {
  accepted: "Accepted",
  rejected: "Rejected",
  changes_requested: "Changes requested",
};

export function MilestoneStatusBadge({ status }: { status: MilestoneStatus }) {
  const s = STATUS[status] ?? { label: status, tone: "default" as const };
  return <Badge tone={s.tone}>{s.label}</Badge>;
}

export function readinessLabel(readiness: string | null | undefined): string {
  if (!readiness) return "Not checked";
  return READINESS[readiness] ?? readiness;
}

function when(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** Submissions, newest first, each with every check attempt (earlier attempts are never changed). */
export function MilestoneSubmissions({
  milestone,
  onDownloadPdf,
}: {
  milestone: MilestoneDetail;
  onDownloadPdf?: (checkId: string) => void;
}) {
  if (milestone.submissions.length === 0) {
    return <p className="text-xs text-[var(--text-muted)]">Nothing has been submitted yet.</p>;
  }
  return (
    <ol className="space-y-3" aria-label="Submissions">
      {milestone.submissions.map((s) => (
        <li key={s.id} className="rounded-xl border border-[var(--line)] bg-white p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-[var(--foreground)]">Submission {s.version}</span>
            <span className="font-mono text-[var(--text-muted)]" title={s.delivery_ref}>
              {s.delivery_ref.slice(0, 12)}
            </span>
          </div>
          <p className="mt-1 text-[11px] text-[var(--text-muted)]">
            {s.submitted_by ? `${s.submitted_by} · ` : ""}
            {when(s.created_at)}
          </p>
          {s.notes && <p className="mt-1.5 text-xs text-[var(--foreground)]">{s.notes}</p>}
          <ul className="mt-2.5 space-y-1.5">
            {s.checks.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[#fafbfd] px-2.5 py-2 text-xs">
                <span>
                  Check {c.attempt}: <strong>{readinessLabel(c.readiness)}</strong>
                  {c.coverage_percent != null && ` · ${Math.round(c.coverage_percent)}% coverage`} · report v{c.report_version}
                  {c.reason && <span className="text-[var(--text-muted)]"> · {c.reason}</span>}
                </span>
                {onDownloadPdf && (
                  <button
                    type="button"
                    onClick={() => onDownloadPdf(c.id)}
                    className="font-semibold text-[#014251] underline-offset-2 hover:underline"
                  >
                    Download PDF
                  </button>
                )}
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ol>
  );
}

/** The append-only history: every submission, check, decision, comment and dispute. */
export function MilestoneTimeline({ milestone }: { milestone: MilestoneDetail }) {
  return (
    <ol className="space-y-2.5" aria-label="Milestone history">
      {milestone.events.map((e) => (
        <li key={e.id} className="border-l-2 border-[var(--line-strong)] pl-3 text-xs">
          <p className="font-semibold text-[var(--foreground)]">
            {EVENT_LABEL[e.kind] ?? e.kind}
            {e.decision && `: ${DECISION_LABEL[e.decision] ?? e.decision}`}
          </p>
          {e.body && <p className="mt-0.5 whitespace-pre-wrap text-[var(--foreground)]">{e.body}</p>}
          <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
            {e.actor_label} ({e.actor_role.replace("_", " ")}) · {when(e.created_at)}
          </p>
        </li>
      ))}
    </ol>
  );
}
