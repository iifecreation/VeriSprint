"use client";

import { useState } from "react";
import { AlertTriangle, Check, ChevronDown, ChevronUp, FileCode2, GitCommitHorizontal, Pencil, Plus, Sparkles } from "lucide-react";
import { api, type ImpactMapEntry, type Ticket } from "@/lib/api";
import { ConfidenceBadge } from "./ConfidenceBadge";
import { Card, GhostButton, MetricBar, SecondaryButton } from "./ui";

const FLAG_LABEL: Record<Ticket["flags"][number]["flag_type"], string> = {
  claimed_not_shipped: "Claimed, not shipped?",
  shipped_not_claimed: "Shipped, not claimed?",
  low_confidence: "Low confidence",
  ticket_drift: "Scope drift?",
  orphan_commit: "Orphan commit",
  anomaly_activity_drop: "Check-in suggested",
  possible_blocker: "Possible blocker",
};

const STATUS_META: Record<(typeof STATUS_OPTIONS)[number], { dot: string; bg: string; text: string }> = {
  todo: { dot: "bg-slate-400", bg: "border-slate-200 bg-slate-50", text: "text-slate-700" },
  in_progress: { dot: "bg-sky-500", bg: "border-sky-200 bg-sky-50", text: "text-sky-800" },
  in_review: { dot: "bg-amber-500", bg: "border-amber-200 bg-amber-50", text: "text-amber-900" },
  done: { dot: "bg-emerald-500", bg: "border-emerald-200 bg-emerald-50", text: "text-emerald-800" },
};

const STATUS_OPTIONS = ["todo", "in_progress", "in_review", "done"] as const;

export function TicketCard({ ticket, onUpdated }: { ticket: Ticket; onUpdated?: (updated: Ticket) => void }) {
  const [status, setStatus] = useState(ticket.status);
  const [savingStatus, setSavingStatus] = useState(false);
  const [impactMap, setImpactMap] = useState<ImpactMapEntry[] | null>(null);
  const [impactMapOpen, setImpactMapOpen] = useState(false);
  const [driftStatus, setDriftStatus] = useState<"idle" | "checking" | "queued">("idle");
  const [driftError, setDriftError] = useState<string | null>(null);
  const [criteriaOpen, setCriteriaOpen] = useState(false);
  const [criteriaDraft, setCriteriaDraft] = useState(ticket.acceptance_criteria ?? "");
  const [savingCriteria, setSavingCriteria] = useState(false);

  const meta = STATUS_META[(status as keyof typeof STATUS_META) ?? "todo"] ?? STATUS_META.todo;
  const confidenceScore = ticket.confidence?.score ?? null;

  async function handleStatusChange(newStatus: string) {
    setStatus(newStatus);
    setSavingStatus(true);
    try {
      const updated = await api.updateTicket(ticket.id, { status: newStatus });
      onUpdated?.(updated);
    } finally {
      setSavingStatus(false);
    }
  }

  async function toggleImpactMap() {
    if (!impactMapOpen && impactMap === null) {
      setImpactMap(await api.getImpactMap(ticket.id));
    }
    setImpactMapOpen((open) => !open);
  }

  async function handleDetectDrift() {
    setDriftStatus("checking");
    setDriftError(null);
    try {
      await api.detectDrift(ticket.id);
      setDriftStatus("queued");
      setTimeout(() => setDriftStatus("idle"), 3000);
    } catch {
      setDriftError(
        ticket.acceptance_criteria
          ? "Couldn't queue a drift check — try again in a moment."
          : "This ticket has no acceptance criteria yet — add one below, then try again.",
      );
      setDriftStatus("idle");
    }
  }

  async function handleSaveCriteria() {
    setSavingCriteria(true);
    try {
      const updated = await api.updateTicket(ticket.id, { acceptance_criteria: criteriaDraft.trim() || null });
      onUpdated?.(updated);
      setCriteriaOpen(false);
      setDriftError(null);
    } finally {
      setSavingCriteria(false);
    }
  }

  return (
    <Card interactive className="relative overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-md border border-[var(--line)] bg-[#fafbfd] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--foreground)]">
              {ticket.key}
            </span>
            <div className={`relative inline-flex items-center rounded-full border pl-2.5 pr-6 py-0.5 text-xs font-semibold ${meta.bg} ${meta.text}`}>
              <span className={`mr-1.5 h-1.5 w-1.5 rounded-full ${meta.dot}`} aria-hidden />
              <select
                aria-label={`Status for ${ticket.key}`}
                value={status}
                disabled={savingStatus}
                onChange={(e) => handleStatusChange(e.target.value)}
                className="appearance-none bg-transparent pr-1 font-semibold focus:outline-none disabled:opacity-60 cursor-pointer"
              >
                {STATUS_OPTIONS.map((s) => (
                  <option key={s} value={s} className="text-[var(--foreground)] bg-white">
                    {s.replace("_", " ")}
                  </option>
                ))}
              </select>
              <ChevronDown className="pointer-events-none absolute right-2 h-3 w-3 opacity-70" aria-hidden />
            </div>
            {ticket.assignee_github_login && (
              <span className="inline-flex items-center rounded-full border border-[var(--line)] bg-white px-2.5 py-0.5 font-mono text-[11px] font-medium text-[var(--text-muted)]">
                @{ticket.assignee_github_login}
              </span>
            )}
          </div>
          <h3 className="mt-2.5 text-base font-semibold tracking-tight text-[var(--foreground)]">{ticket.title}</h3>
        </div>

        <div className="flex shrink-0 flex-col items-end gap-1.5">
          <ConfidenceBadge score={confidenceScore} />
          {confidenceScore !== null && (
            <div className="w-28">
              <MetricBar
                value={confidenceScore}
                tone={confidenceScore >= 75 ? "success" : confidenceScore >= 50 ? "warning" : "danger"}
              />
            </div>
          )}
        </div>
      </div>

      {ticket.confidence && (
        <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3.5 text-sm text-[var(--text-muted)]">
          <GitCommitHorizontal className="mt-0.5 h-4 w-4 shrink-0 text-[#014251]" aria-hidden />
          <p className="leading-relaxed">
            <span className="font-semibold text-[var(--foreground)]">Evidence Ledger: </span>
            {ticket.confidence.rationale}
          </p>
        </div>
      )}

      {ticket.flags.length > 0 && (
        <ul className="mt-3 space-y-2">
          {ticket.flags.map((flag) => (
            <li
              key={flag.id}
              className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50/90 p-3 text-sm text-amber-950"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden />
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full border border-amber-300/80 bg-amber-100 px-2 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wide text-amber-900">
                  {FLAG_LABEL[flag.flag_type]}
                </span>
                <span>{flag.question}</span>
              </div>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-[var(--line)] pt-3.5">
        <GhostButton onClick={toggleImpactMap}>
          <FileCode2 className="h-3.5 w-3.5 text-[#014251]" aria-hidden />
          <span>{impactMapOpen ? "Hide impact map" : "Impact map"}</span>
          {impactMapOpen ? <ChevronUp className="h-3 w-3" aria-hidden /> : <ChevronDown className="h-3 w-3" aria-hidden />}
        </GhostButton>
        <GhostButton onClick={handleDetectDrift} className={driftStatus !== "idle" ? "opacity-65" : ""}>
          {driftStatus === "queued" ? (
            <Check className="h-3.5 w-3.5 text-emerald-600" aria-hidden />
          ) : (
            <Sparkles className="h-3.5 w-3.5 text-[#014251]" aria-hidden />
          )}
          <span>{driftStatus === "checking" ? "Checking…" : driftStatus === "queued" ? "Queued" : "Re-check drift"}</span>
        </GhostButton>
        <GhostButton onClick={() => setCriteriaOpen((open) => !open)}>
          {ticket.acceptance_criteria ? (
            <Pencil className="h-3.5 w-3.5 text-[var(--text-dim)]" aria-hidden />
          ) : (
            <Plus className="h-3.5 w-3.5 text-[var(--text-dim)]" aria-hidden />
          )}
          <span>{ticket.acceptance_criteria ? "Edit acceptance criteria" : "Add acceptance criteria"}</span>
        </GhostButton>
      </div>

      {driftError && <p className="mt-2.5 text-xs font-medium text-rose-600">{driftError}</p>}

      {impactMapOpen && (
        <div className="mt-3 space-y-1.5 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3">
          <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
            Touched files & commit links
          </p>
          {impactMap && impactMap.length === 0 && (
            <p className="text-xs text-[var(--text-dim)]">No cross-file evidence yet for this ticket.</p>
          )}
          {impactMap?.map((entry) => (
            <div key={entry.file_path} className="flex items-center justify-between gap-3 rounded-lg bg-white px-3 py-1.5 text-xs border border-[var(--line)]">
              <span className="truncate font-mono text-[var(--foreground)]">{entry.file_path}</span>
              <span className="shrink-0 text-[var(--text-dim)]">{entry.evidence_count} item(s) · {entry.kinds.join(", ")}</span>
            </div>
          ))}
        </div>
      )}

      {criteriaOpen ? (
        <div className="mt-3 space-y-2.5 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3">
          <textarea
            className="w-full rounded-xl border border-[var(--line-strong)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--foreground)] focus:border-[var(--accent-neon-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-neon)]/25"
            rows={3}
            value={criteriaDraft}
            onChange={(e) => setCriteriaDraft(e.target.value)}
            placeholder="e.g. Login form validates email format and shows an inline error; a failed login never redirects."
          />
          <div className="flex items-center gap-2">
            <SecondaryButton onClick={handleSaveCriteria} disabled={savingCriteria} className="px-3.5 py-1.5 text-xs">
              {savingCriteria ? "Saving…" : "Save criteria"}
            </SecondaryButton>
            <GhostButton onClick={() => { setCriteriaOpen(false); setCriteriaDraft(ticket.acceptance_criteria ?? ""); }}>
              Cancel
            </GhostButton>
          </div>
        </div>
      ) : (
        ticket.acceptance_criteria && (
          <div className="mt-3 rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3.5 py-2.5 text-xs text-[var(--text-muted)]">
            <span className="font-semibold text-[var(--foreground)]">Acceptance criteria: </span>
            {ticket.acceptance_criteria}
          </div>
        )
      )}
    </Card>
  );
}
