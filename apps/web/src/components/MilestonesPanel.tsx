"use client";

import { useCallback, useEffect, useState } from "react";
import { Flag } from "lucide-react";
import { api, apiErrorDetail, type MilestoneDetail, type MilestoneSummary } from "@/lib/api";
import { canRecordMilestoneDecision, isWorkspaceAdminRole } from "@/lib/auth";
import { Card, Input, PrimaryButton, SecondaryButton, Select } from "@/components/ui";
import { MilestoneStatusBadge, MilestoneSubmissions, MilestoneTimeline, readinessLabel } from "./MilestoneHistory";

const SUBMITTABLE = ["open", "changes_requested", "disputed", "rejected"];
const DISPUTABLE = ["submitted", "changes_requested", "accepted", "rejected"];
const BLOCKING = ["not_ready", "not_audited"];
const MIN_OVERRIDE_REASON = 20;

const textareaCls =
  "w-full rounded-xl border border-[var(--line)] bg-white px-3 py-2 text-xs text-[var(--foreground)] focus:border-[#014251] focus:outline-none";

/**
 * Milestones on one assurance project (VS-07): scope, delivery submissions
 * checked into report versions, reviewer decisions with reasons, disputes,
 * rechecks and client sharing. The API enforces every role rule shown here.
 */
export function MilestonesPanel({ projectId, role }: { projectId: string; role: string | null | undefined }) {
  const readOnly = role === "viewer" || !role;
  const mayCreate = isWorkspaceAdminRole(role) || role === "manager" || role === "reviewer";
  const mayDecide = canRecordMilestoneDecision(role);
  const mayShare = isWorkspaceAdminRole(role);

  const [list, setList] = useState<MilestoneSummary[]>([]);
  const [selected, setSelected] = useState<MilestoneDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [name, setName] = useState("");
  const [due, setDue] = useState("");
  const [contract, setContract] = useState("");
  const [ref, setRef] = useState("");
  const [notes, setNotes] = useState("");
  const [decision, setDecision] = useState<"accepted" | "rejected" | "changes_requested">("changes_requested");
  const [reason, setReason] = useState("");
  const [override, setOverride] = useState(false);
  const [recheckReason, setRecheckReason] = useState("");
  const [disputeReason, setDisputeReason] = useState("");
  const [wantRecheck, setWantRecheck] = useState(true);
  const [comment, setComment] = useState("");
  const [clientEmail, setClientEmail] = useState("");
  const [clientDays, setClientDays] = useState("");

  const loadList = useCallback(async () => {
    try {
      setList(await api.listMilestones(projectId));
    } catch (e) {
      setError(apiErrorDetail(e, "Couldn't load milestones."));
    }
  }, [projectId]);

  useEffect(() => {
    // Deferred so switching projects doesn't set state synchronously in the effect.
    queueMicrotask(() => {
      setSelected(null);
      void loadList();
    });
  }, [loadList]);

  async function run(action: () => Promise<MilestoneDetail>, fallback: string, reset?: () => void) {
    setBusy(true);
    setError(null);
    try {
      const d = await action();
      setSelected(d);
      reset?.();
      await loadList();
    } catch (e) {
      setError(apiErrorDetail(e, fallback));
    } finally {
      setBusy(false);
    }
  }

  async function open(id: string) {
    setError(null);
    try {
      setSelected(await api.getMilestone(id));
    } catch (e) {
      setError(apiErrorDetail(e, "Couldn't load the milestone."));
    }
  }

  const m = selected;
  const latestCheck = m?.submissions[0]?.checks[0];
  const blocked = decision === "accepted" && latestCheck != null && BLOCKING.includes(latestCheck.readiness);

  return (
    <Card className="space-y-4">
      <div className="flex items-center gap-2">
        <Flag className="h-4 w-4 text-[#014251]" aria-hidden />
        <h2 className="text-sm font-semibold text-[var(--foreground)]">Milestones</h2>
      </div>
      <p className="text-xs text-[var(--text-muted)]">
        Agree a milestone, submit a delivery by commit, and record a reviewer&apos;s decision with a reason. VeriSprint
        records decisions; it doesn&apos;t approve payment.
      </p>

      {error && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-900">
          {error}
        </p>
      )}

      {list.length === 0 ? (
        <p className="text-xs text-[var(--text-muted)]">No milestones on this project yet.</p>
      ) : (
        <ul className="divide-y divide-[var(--line)] rounded-xl border border-[var(--line)]" aria-label="Milestones">
          {list.map((x) => (
            <li key={x.id}>
              <button
                type="button"
                onClick={() => open(x.id)}
                aria-current={m?.id === x.id}
                className={`flex w-full flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 text-left text-xs hover:bg-[#fafbfd] ${m?.id === x.id ? "bg-[#f2f9fb]" : ""}`}
              >
                <span className="font-semibold text-[var(--foreground)]">{x.name}</span>
                <span className="flex items-center gap-2">
                  {x.open_recheck_request && <span className="text-amber-700">Recheck requested</span>}
                  <span className="text-[var(--text-muted)]">{readinessLabel(x.latest_readiness)}</span>
                  <MilestoneStatusBadge status={x.status} />
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {mayCreate && (
        <form
          className="grid gap-2.5 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3.5 sm:grid-cols-[1.4fr_0.8fr_1fr_auto]"
          onSubmit={(e) => {
            e.preventDefault();
            void run(
              () => api.createMilestone(projectId, { name: name.trim(), due_date: due || null, contract_ref: contract.trim() || null }),
              "Couldn't create the milestone.",
              () => { setName(""); setDue(""); setContract(""); },
            );
          }}
        >
          <Input placeholder="Milestone name…" value={name} onChange={(e) => setName(e.target.value)} className="bg-white text-xs" />
          <Input type="date" aria-label="Due date" value={due} onChange={(e) => setDue(e.target.value)} className="bg-white text-xs" />
          <Input placeholder="Contract reference (optional)" value={contract} onChange={(e) => setContract(e.target.value)} className="bg-white text-xs" />
          <SecondaryButton type="submit" disabled={busy || name.trim().length < 2} className="px-4 py-2 text-xs">
            Create milestone
          </SecondaryButton>
        </form>
      )}

      {m && (
        <div className="space-y-4 border-t border-[var(--line)] pt-4" aria-label={`Milestone ${m.name}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[var(--foreground)]">{m.name}</h3>
              <p className="text-[11px] text-[var(--text-muted)]">
                {m.due_date ? `Due ${m.due_date}` : "No due date"}
                {m.contract_ref ? ` · ${m.contract_ref}` : ""}
                {m.baseline_version ? ` · Requirements baseline v${m.baseline_version}` : ""}
              </p>
            </div>
            <MilestoneStatusBadge status={m.status} />
          </div>

          <MilestoneSubmissions milestone={m} />

          {!readOnly && SUBMITTABLE.includes(m.status) && (
            <form
              className="space-y-2 rounded-xl border border-[var(--line)] p-3.5"
              onSubmit={(e) => {
                e.preventDefault();
                void run(() => api.submitMilestoneDelivery(m.id, { delivery_ref: ref.trim(), notes: notes.trim() }),
                  "Couldn't submit the delivery.", () => { setRef(""); setNotes(""); });
              }}
            >
              <p className="text-xs font-semibold">Submit delivery</p>
              <Input placeholder="Commit SHA (at least 7 characters)" value={ref} onChange={(e) => setRef(e.target.value)} className="font-mono text-xs" />
              <textarea aria-label="Delivery notes" placeholder="Notes for the reviewer (optional)" value={notes}
                onChange={(e) => setNotes(e.target.value)} rows={2} className={textareaCls} />
              <PrimaryButton type="submit" disabled={busy || ref.trim().length < 7} className="h-9 text-xs">
                {busy ? "Submitting and checking…" : "Submit and check"}
              </PrimaryButton>
            </form>
          )}

          {mayDecide && m.status === "submitted" && latestCheck && (
            <form
              className="space-y-2 rounded-xl border border-[var(--line)] p-3.5"
              onSubmit={(e) => {
                e.preventDefault();
                void run(() => api.decideMilestone(m.id, { decision, reason: reason.trim(), override_blockers: blocked && override }),
                  "Couldn't record the decision.", () => { setReason(""); setOverride(false); });
              }}
            >
              <p className="text-xs font-semibold">Decision on submission {m.submissions[0].version}</p>
              <Select aria-label="Decision" value={decision} onChange={(e) => setDecision(e.target.value as typeof decision)} className="text-xs">
                <option value="changes_requested">Request changes</option>
                <option value="accepted">Accept</option>
                <option value="rejected">Reject</option>
              </Select>
              <textarea aria-label="Reason for the decision" placeholder="Reason (required, at least 10 characters)" value={reason}
                onChange={(e) => setReason(e.target.value)} rows={2} className={textareaCls} />
              {blocked && (
                <label className="flex items-start gap-2 text-xs text-amber-900">
                  <input type="checkbox" checked={override} onChange={(e) => setOverride(e.target.checked)} className="mt-0.5" />
                  The latest check is {readinessLabel(latestCheck.readiness)}. Accept anyway and keep my reason
                  (at least {MIN_OVERRIDE_REASON} characters) on record.
                </label>
              )}
              <PrimaryButton type="submit" disabled={busy || reason.trim().length < 10 || (blocked && !override)} className="h-9 text-xs">
                Record decision
              </PrimaryButton>
            </form>
          )}

          {mayDecide && m.submissions.length > 0 && (
            <form
              className="flex flex-wrap items-center gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                void run(() => api.recheckMilestone(m.id, { reason: recheckReason.trim() }), "Couldn't run the recheck.",
                  () => setRecheckReason(""));
              }}
            >
              <Input placeholder={m.open_recheck_request ? "Recheck requested: reason for running it…" : "Reason for a recheck…"}
                value={recheckReason} onChange={(e) => setRecheckReason(e.target.value)} className="min-w-[16rem] flex-1 text-xs" />
              <SecondaryButton type="submit" disabled={busy || recheckReason.trim().length < 10} className="px-4 py-2 text-xs">
                Run recheck
              </SecondaryButton>
            </form>
          )}

          {!readOnly && DISPUTABLE.includes(m.status) && (
            <form
              className="space-y-2 rounded-xl border border-[var(--line)] p-3.5"
              onSubmit={(e) => {
                e.preventDefault();
                void run(() => api.disputeMilestone(m.id, { reason: disputeReason.trim(), request_recheck: wantRecheck }),
                  "Couldn't record the dispute.", () => setDisputeReason(""));
              }}
            >
              <p className="text-xs font-semibold">Dispute</p>
              <textarea aria-label="Reason for the dispute" placeholder="What's wrong with the result or decision? (at least 10 characters)"
                value={disputeReason} onChange={(e) => setDisputeReason(e.target.value)} rows={2} className={textareaCls} />
              <label className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={wantRecheck} onChange={(e) => setWantRecheck(e.target.checked)} />
                Ask a reviewer to recheck
              </label>
              <SecondaryButton type="submit" disabled={busy || disputeReason.trim().length < 10} className="px-4 py-2 text-xs">
                Dispute
              </SecondaryButton>
            </form>
          )}

          {mayShare && (
            <div className="space-y-2 rounded-xl border border-[var(--line)] p-3.5">
              <p className="text-xs font-semibold">Client access</p>
              <p className="text-[11px] text-[var(--text-muted)]">
                Clients see this milestone only, with file paths and code references removed. Invite them with the Client
                role in Settings first.
              </p>
              {m.client_access.length > 0 && (
                <ul className="space-y-1">
                  {m.client_access.map((g) => (
                    <li key={g.id} className="flex items-center justify-between gap-2 text-xs">
                      <span>
                        {g.email}{" "}
                        <span className="text-[var(--text-muted)]">
                          {g.active ? (g.expires_at ? `until ${new Date(g.expires_at).toLocaleDateString()}` : "active") :
                            g.revoked_at ? "revoked" : "expired"}
                        </span>
                      </span>
                      {g.active && (
                        <button type="button" disabled={busy}
                          onClick={() => run(() => api.revokeMilestoneClient(m.id, g.id), "Couldn't revoke access.")}
                          className="font-semibold text-rose-700 hover:underline">
                          Revoke
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              <form
                className="flex flex-wrap gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  void run(() => api.grantMilestoneClient(m.id, { email: clientEmail.trim(), expires_in_days: clientDays ? Number(clientDays) : null }),
                    "Couldn't share the milestone.", () => { setClientEmail(""); setClientDays(""); });
                }}
              >
                <Input type="email" placeholder="client@company.com" value={clientEmail} onChange={(e) => setClientEmail(e.target.value)} className="min-w-[14rem] flex-1 text-xs" />
                <Input type="number" min={1} max={365} aria-label="Access expires after days" placeholder="Days (optional)" value={clientDays}
                  onChange={(e) => setClientDays(e.target.value)} className="w-36 text-xs" />
                <SecondaryButton type="submit" disabled={busy || !clientEmail.includes("@")} className="px-4 py-2 text-xs">
                  Share
                </SecondaryButton>
              </form>
            </div>
          )}

          <div className="space-y-2">
            <p className="text-xs font-semibold">History</p>
            <MilestoneTimeline milestone={m} />
            {!readOnly && (
              <form className="flex gap-2" onSubmit={(e) => {
                e.preventDefault();
                void run(() => api.commentOnMilestone(m.id, { body: comment.trim() }), "Couldn't add the comment.", () => setComment(""));
              }}>
                <Input placeholder="Add a comment…" value={comment} onChange={(e) => setComment(e.target.value)} className="flex-1 text-xs" />
                <SecondaryButton type="submit" disabled={busy || !comment.trim()} className="px-4 py-2 text-xs">Comment</SecondaryButton>
              </form>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
