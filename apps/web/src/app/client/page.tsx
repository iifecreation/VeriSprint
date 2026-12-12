"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Flag, LogOut } from "lucide-react";
import { api, apiErrorDetail, type MilestoneDetail, type MilestoneSummary } from "@/lib/api";
import { logout } from "@/lib/auth";
import { Card, EmptyState, Input, LoadingState, PageContainer, PageHeader, SecondaryButton } from "@/components/ui";
import { MilestoneStatusBadge, MilestoneSubmissions, MilestoneTimeline, readinessLabel } from "@/components/MilestoneHistory";

const DISPUTABLE = ["submitted", "changes_requested", "accepted", "rejected"];

/**
 * Client area (VS-07): only milestones shared with this client account, with
 * file paths and code references removed. Clients can comment, dispute and
 * ask for a recheck; reviewers decide.
 */
export default function ClientMilestonesPage() {
  const router = useRouter();
  const [list, setList] = useState<MilestoneSummary[] | null>(null);
  const [selected, setSelected] = useState<MilestoneDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [comment, setComment] = useState("");
  const [disputeReason, setDisputeReason] = useState("");
  const [wantRecheck, setWantRecheck] = useState(true);

  const load = useCallback(async () => {
    try {
      setList(await api.clientListMilestones());
    } catch (e) {
      setError(apiErrorDetail(e, "Couldn't load your milestones."));
      setList([]);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(load);
  }, [load]);

  async function open(id: string) {
    setError(null);
    try {
      setSelected(await api.clientGetMilestone(id));
    } catch (e) {
      setSelected(null);
      setError(apiErrorDetail(e, "This milestone isn't available to you."));
      await load();
    }
  }

  async function run(action: () => Promise<MilestoneDetail>, fallback: string, reset: () => void) {
    setBusy(true);
    setError(null);
    try {
      setSelected(await action());
      reset();
      await load();
    } catch (e) {
      setError(apiErrorDetail(e, fallback));
    } finally {
      setBusy(false);
    }
  }

  async function downloadPdf(checkId: string) {
    if (!selected) return;
    try {
      const { blob, filename } = await api.clientDownloadCheckPdf(selected.id, checkId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(apiErrorDetail(e, "Couldn't download the report."));
    }
  }

  const m = selected;
  return (
    <PageContainer className="space-y-5">
      <PageHeader
        eyebrow="Client area"
        title="Your milestones"
        subtitle="Delivery evidence shared with you. File paths and code references are left out."
        icon={<Flag className="h-5 w-5" aria-hidden />}
        actions={
          <SecondaryButton onClick={async () => { await logout(); router.push("/login"); }} className="text-xs">
            <LogOut className="h-3.5 w-3.5" aria-hidden /> Log out
          </SecondaryButton>
        }
      />

      {error && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-900">{error}</p>
      )}

      {list === null ? (
        <LoadingState label="Loading your milestones…" />
      ) : list.length === 0 ? (
        <EmptyState title="Nothing shared with you yet" body="When a team shares a milestone with you, it appears here." />
      ) : (
        <ul className="divide-y divide-[var(--line)] rounded-xl border border-[var(--line)] bg-white" aria-label="Shared milestones">
          {list.map((x) => (
            <li key={x.id}>
              <button type="button" onClick={() => open(x.id)}
                className="flex w-full flex-wrap items-center justify-between gap-2 px-4 py-3 text-left text-sm hover:bg-[#fafbfd]">
                <span>
                  <span className="font-semibold">{x.name}</span>{" "}
                  <span className="text-xs text-[var(--text-muted)]">{x.project_name}</span>
                </span>
                <span className="flex items-center gap-2 text-xs">
                  <span className="text-[var(--text-muted)]">{readinessLabel(x.latest_readiness)}</span>
                  <MilestoneStatusBadge status={x.status} />
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {m && (
        <section aria-label={`Milestone ${m.name}`}>
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold">{m.name}</h2>
              <p className="text-xs text-[var(--text-muted)]">
                {m.project_name}
                {m.due_date ? ` · Due ${m.due_date}` : ""}
                {m.contract_ref ? ` · ${m.contract_ref}` : ""}
              </p>
            </div>
            <MilestoneStatusBadge status={m.status} />
          </div>
          <MilestoneSubmissions milestone={m} onDownloadPdf={downloadPdf} />

          {DISPUTABLE.includes(m.status) && (
            <form className="space-y-2 rounded-xl border border-[var(--line)] p-3.5" onSubmit={(e) => {
              e.preventDefault();
              void run(() => api.clientDisputeMilestone(m.id, { reason: disputeReason.trim(), request_recheck: wantRecheck }),
                "Couldn't record the dispute.", () => setDisputeReason(""));
            }}>
              <p className="text-xs font-semibold">Dispute this result</p>
              <textarea aria-label="Reason for the dispute" rows={2} value={disputeReason} onChange={(e) => setDisputeReason(e.target.value)}
                placeholder="What doesn't match what was agreed? (at least 10 characters)"
                className="w-full rounded-xl border border-[var(--line)] bg-white px-3 py-2 text-xs" />
              <label className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={wantRecheck} onChange={(e) => setWantRecheck(e.target.checked)} />
                Ask for a recheck
              </label>
              <SecondaryButton type="submit" disabled={busy || disputeReason.trim().length < 10} className="text-xs">Dispute</SecondaryButton>
            </form>
          )}

          <div className="space-y-2">
            <p className="text-xs font-semibold">History</p>
            <MilestoneTimeline milestone={m} />
            <form className="flex gap-2" onSubmit={(e) => {
              e.preventDefault();
              void run(() => api.clientCommentOnMilestone(m.id, { body: comment.trim() }), "Couldn't add the comment.", () => setComment(""));
            }}>
              <Input placeholder="Add a comment…" value={comment} onChange={(e) => setComment(e.target.value)} className="flex-1 text-xs" />
              <SecondaryButton type="submit" disabled={busy || !comment.trim()} className="text-xs">Comment</SecondaryButton>
            </form>
          </div>
        </Card>
        </section>
      )}
    </PageContainer>
  );
}
