"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, Scale } from "lucide-react";
import { api, type BillingReconciliation } from "@/lib/api";
import { Badge, Card } from "@/components/ui";

const KIND_LABEL: Record<string, string> = {
  paid_without_subscription: "Paid tier without a live subscription",
  tier_mismatch: "Plan tier mismatch",
  access_suspended: "Access suspended after failed payment",
  past_due_without_grace: "Past due without a grace deadline",
  unprocessed_webhook: "Payment webhook not processed",
  provider_status_differs: "Provider disagrees",
  provider_read_failed: "Provider read failed",
};

const PROVIDER_NOTE: Record<BillingReconciliation["provider_check"], string> = {
  done: "Compared with Stripe.",
  partial: "Compared with Stripe for the first 200 subscriptions only.",
  not_configured: "Not compared with Stripe: STRIPE_SECRET_KEY isn't configured. Local checks only.",
};

/** Read-only billing reconciliation (Phase 6). Lists where billing state
 * disagrees; it changes nothing, so each item is fixed deliberately. */
export function BillingReconciliationCard() {
  const [report, setReport] = useState<BillingReconciliation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api
      .adminBillingReconciliation()
      .then(setReport)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Couldn't run reconciliation."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    queueMicrotask(load);
  }, [load]);

  return (
    <Card className="p-5 space-y-3">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Scale className="h-4 w-4 text-brand" aria-hidden />
          <h2 className="text-sm font-semibold">Billing reconciliation</h2>
        </div>
        <button
          type="button"
          onClick={load}
          disabled={loading}
          aria-label="Run reconciliation again"
          className="p-2 rounded-xl border border-[var(--line)] text-xs text-[var(--text-muted)] hover:text-[var(--foreground)]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden />
        </button>
      </div>
      {error && <p role="alert" className="text-xs text-red-700">{error}</p>}
      {report && (
        <>
          <p className="text-xs text-[var(--text-muted)]">
            {report.workspaces_checked} workspaces checked {new Date(report.checked_at).toLocaleString()}.{" "}
            <span className={report.provider_check === "done" ? "" : "font-semibold text-amber-700"}>
              {PROVIDER_NOTE[report.provider_check]}
            </span>
          </p>
          {report.items.length === 0 ? (
            <p className="text-xs">No mismatches found.</p>
          ) : (
            <ul aria-label="Billing mismatches" className="divide-y divide-[var(--line)] rounded-xl border border-[var(--line)]">
              {report.items.map((item, i) => (
                <li key={`${item.kind}-${item.workspace_id}-${i}`} className="px-3.5 py-2.5 text-xs space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={item.kind.startsWith("provider") || item.kind === "unprocessed_webhook" ? "danger" : "warning"}>
                      {KIND_LABEL[item.kind] ?? item.kind}
                    </Badge>
                    {item.workspace_id && (
                      <Link className="font-semibold underline" href={`/workspaces/${item.workspace_id}`}>
                        {item.workspace_name ?? "Workspace"}
                      </Link>
                    )}
                  </div>
                  <p className="text-[var(--text-muted)]">{item.detail}</p>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </Card>
  );
}
