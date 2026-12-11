"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowRight, Building2, CheckCircle2, CreditCard, DollarSign, RefreshCw, Search, ShieldAlert, Timer } from "lucide-react";
import { api, type AdminWorkspaceSubscription } from "@/lib/api";
import { AdminPageHeader, ServerConnectionAlert } from "@/components/AdminShell";
import { EmptyState, ListSkeleton, StatGridSkeleton } from "@/components/Skeletons";
import { Badge, Card, Input, PrimaryButton, Select, StatCard } from "@/components/ui";
import { BillingReconciliationCard } from "@/components/BillingReconciliationCard";

const STATUS_BADGE: Record<string, "success" | "accent" | "warning" | "danger" | "default"> = {
  active: "success",
  trialing: "accent",
  past_due: "warning",
  canceled: "danger",
};

export default function AdminSubscriptionsPage() {
  const [rows, setRows] = useState<AdminWorkspaceSubscription[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api
      .adminListSubscriptions(statusFilter || undefined, search.trim() || undefined)
      .then(setRows)
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load tenant subscriptions");
      })
      .finally(() => setLoading(false));
  }, [statusFilter, search]);

  useEffect(() => {
    queueMicrotask(load);
  }, [load]);

  const counts = useMemo(() => {
    let active = 0;
    let trialing = 0;
    let pastDueOrCanceled = 0;
    let totalMrr = 0;
    for (const r of rows) {
      if (r.status === "active") active += 1;
      else if (r.status === "trialing") trialing += 1;
      else pastDueOrCanceled += 1;
      totalMrr += r.mrr;
    }
    return { total: rows.length, active, trialing, pastDueOrCanceled, totalMrr };
  }, [rows]);

  return (
    <div className="space-y-8">
      <AdminPageHeader
        title="Subscriptions & Billing"
        description="Cross-tenant workspace subscriptions, plan tiers, active access entitlements, trials, and gateway status."
        actions={
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={load}
              disabled={loading}
              className="p-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] text-xs text-[var(--text-muted)] hover:text-[var(--foreground)] transition-colors cursor-pointer"
              title="Refresh subscriptions"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin text-brand" : ""}`} />
            </button>
            <Link href="/revenue">
              <PrimaryButton className="text-xs py-2 px-3.5">
                Revenue Summary →
              </PrimaryButton>
            </Link>
          </div>
        }
      />

      {error && <ServerConnectionAlert error={error} onRetry={load} />}

      {loading && rows.length === 0 ? (
        <StatGridSkeleton count={4} />
      ) : (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 animate-fade-in-up">
          <StatCard label="Subscriptions" value={counts.total} accent icon={<CreditCard className="h-4 w-4" />} />
          <StatCard label="Paid Active" value={counts.active} icon={<CheckCircle2 className="h-4 w-4" />} />
          <StatCard label="Trialing" value={counts.trialing} icon={<Timer className="h-4 w-4" />} />
          <StatCard
            label="Filtered MRR"
            value={`$${counts.totalMrr.toLocaleString()}`}
            sublabel={counts.pastDueOrCanceled > 0 ? `${counts.pastDueOrCanceled} past due / canceled` : "Healthy renewals"}
            icon={counts.pastDueOrCanceled > 0 ? <ShieldAlert className="h-4 w-4" /> : <DollarSign className="h-4 w-4" />}
          />
        </div>
      )}

      <BillingReconciliationCard />

      <Card className="p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative min-w-[240px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-dim)]" />
            <Input
              aria-label="Search workspace subscriptions"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter by workspace name or GitHub login…"
              className="pl-9"
            />
          </div>
          <Select
            aria-label="Filter by subscription status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="trialing">Trialing</option>
            <option value="past_due">Past due</option>
            <option value="canceled">Canceled</option>
          </Select>
        </div>
      </Card>

      <Card className="overflow-hidden p-0">
        {loading && rows.length === 0 ? (
          <div className="p-6">
            <ListSkeleton count={5} />
          </div>
        ) : rows.length === 0 ? (
          <div className="p-8">
            <EmptyState
              title="No matching subscriptions"
              body="Workspaces appear here once a subscription record has been created for the tenant."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[var(--line)] bg-[#fafbfd] font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                  <th className="px-5 py-3.5">Workspace</th>
                  <th className="px-5 py-3.5">Plan</th>
                  <th className="px-5 py-3.5">Status</th>
                  <th className="px-5 py-3.5">Access</th>
                  <th className="px-5 py-3.5">MRR</th>
                  <th className="px-5 py-3.5">Provider</th>
                  <th className="px-5 py-3.5">Trial Ends / Renewed</th>
                  <th className="px-5 py-3.5 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--line)]">
                {rows.map((r) => (
                  <tr key={r.id} className="transition-colors hover:bg-[#fafbfd]">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-2.5">
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[var(--line)] bg-[#f2f4f8] text-[#014251]">
                          <Building2 className="h-4 w-4" />
                        </span>
                        <div>
                          <p className="font-semibold text-[var(--foreground)]">{r.workspace_name}</p>
                          <p className="font-mono text-xs text-[var(--text-dim)]">@{r.account_login}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <Badge variant="accent" size="sm">
                        {r.plan_tier.toUpperCase()}
                      </Badge>
                    </td>
                    <td className="px-5 py-3.5">
                      <Badge variant={STATUS_BADGE[r.status] ?? "default"} size="sm">
                        {r.status}
                      </Badge>
                    </td>
                    <td className="px-5 py-3.5">
                      <Badge variant={r.has_active_access ? "success" : "danger"} size="sm">
                        {r.has_active_access ? "Active" : "Paused"}
                      </Badge>
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs font-bold tabular-nums text-[var(--foreground)]">
                      ${r.mrr.toLocaleString()}/mo
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs uppercase text-[var(--text-muted)]">
                      {r.payment_provider ?? "—"}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs text-[var(--text-dim)]">
                      {r.renewed_at
                        ? `Renewed ${new Date(r.renewed_at).toLocaleDateString()}`
                        : r.trial_ends_at
                          ? `Trial ${new Date(r.trial_ends_at).toLocaleDateString()}`
                          : "—"}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <Link
                        href={`/workspaces/${r.workspace_id}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-[var(--line)] bg-white px-2.5 py-1 text-xs font-semibold text-[#014251] hover:border-[#cde0e4] hover:bg-[#eef5f6]"
                      >
                        <span>Manage</span>
                        <ArrowRight className="h-3 w-3" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
