"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { api, type AdminErrorEvent, type AdminWebhookEvent } from "@/lib/api";
import { AdminPageHeader, ServerConnectionAlert } from "@/components/AdminShell";
import { EmptyState, ListSkeleton, StatGridSkeleton } from "@/components/Skeletons";
import { Card, Badge, Input, GhostButton, StatCard, Select } from "@/components/ui";
import {
  AlertTriangle,
  ShieldAlert,
  CheckCircle2,
  Search,
  Terminal,
  Clock,
  ChevronDown,
  ChevronUp,
  RefreshCw,
} from "lucide-react";

export default function ErrorsObservabilityPage() {
  const [errors, setErrors] = useState<AdminErrorEvent[]>([]);
  const [webhooks, setWebhooks] = useState<AdminWebhookEvent[]>([]);
  const [replayingId, setReplayingId] = useState<string | null>(null);
  const [includeResolved, setIncludeResolved] = useState(false);
  const [severityFilter, setSeverityFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([api.adminListErrors(includeResolved), api.adminListWebhooks().catch(() => [])])
      .then(([errList, webhookList]) => {
        setErrors(errList);
        setWebhooks(webhookList);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load error events from server");
      })
      .finally(() => setLoading(false));
  }, [includeResolved]);

  async function replayWebhook(id: string) {
    setReplayingId(id);
    setActionError(null);
    try {
      await api.adminReplayWebhook(id);
      load();
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Webhook replay failed");
    } finally {
      setReplayingId(null);
    }
  }

  useEffect(() => {
    queueMicrotask(() => load());
  }, [load]);

  async function resolveError(id: string) {
    setActionError(null);
    try {
      await api.adminResolveError(id);
      load();
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to resolve error event");
    }
  }

  const filteredErrors = errors.filter((e) => {
    if (severityFilter !== "all" && e.severity !== severityFilter) return false;
    if (search && !e.message.toLowerCase().includes(search.toLowerCase()) && !e.source.toLowerCase().includes(search.toLowerCase())) {
      return false;
    }
    return true;
  });

  const criticalCount = errors.filter((e) => e.severity === "critical" && !e.resolved_at).length;
  const errorCount = errors.filter((e) => e.severity === "error" && !e.resolved_at).length;
  const resolvedCount = errors.filter((e) => e.resolved_at !== null).length;

  return (
    <div className="space-y-8">
      <AdminPageHeader
        title="Errors & Observability"
        description="System telemetry, worker exceptions, and webhook failures across all cluster nodes."
        actions={
          <div className="flex items-center gap-3">
            <button
              onClick={() => setIncludeResolved(!includeResolved)}
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold border transition-all ${
                includeResolved
                  ? "border-[var(--accent-neon)]/50 bg-[var(--accent-neon)]/15 text-[var(--accent-neon)]"
                  : "border-[var(--line)] bg-[var(--surface)] text-[var(--text-muted)] hover:text-[var(--foreground)]"
              }`}
            >
              {includeResolved ? "Showing All (Inc. Resolved)" : "Showing Unresolved Only"}
            </button>
            <button
              onClick={load}
              disabled={loading}
              className="p-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] text-xs text-[var(--text-muted)] hover:text-[var(--foreground)] transition-colors"
              title="Refresh error events"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin text-brand" : ""}`} />
            </button>
          </div>
        }
      />

      {error && <ServerConnectionAlert error={error} onRetry={load} />}
      {actionError && <ServerConnectionAlert error={actionError} />}

      {/* KPI Stats */}
      {loading && errors.length === 0 ? (
        <StatGridSkeleton count={4} />
      ) : (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 animate-fade-in-up">
          <StatCard label="Total In Scope" value={errors.length} icon={<AlertTriangle className="h-4 w-4" />} />
          <StatCard label="Critical Severity" value={criticalCount} accent={criticalCount > 0} icon={<ShieldAlert className="h-4 w-4" />} />
          <StatCard label="Standard Errors" value={errorCount} icon={<Clock className="h-4 w-4" />} />
          <StatCard label="Resolved Exceptions" value={resolvedCount} icon={<CheckCircle2 className="h-4 w-4" />} />
        </div>
      )}

      {/* Search and Filters */}
      <Card>
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-4">
          <div className="relative flex-1 max-w-md">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-[var(--text-dim)]" />
            <Input
              type="text"
              placeholder="Search exceptions by source or message…"
              className="w-full pl-10"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <div className="flex items-center gap-3">
            <Select
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className="text-xs"
            >
              <option value="all">All Severities</option>
              <option value="critical">Critical Only</option>
              <option value="error">Error Only</option>
              <option value="warning">Warning Only</option>
            </Select>
          </div>
        </div>
      </Card>

      {/* Error Feed */}
      <div className="space-y-4">
        {loading ? (
          <ListSkeleton count={4} />
        ) : filteredErrors.length === 0 ? (
          <EmptyState
            title="No Matching Error Incidents"
            body={
              includeResolved
                ? "No errors recorded in the system database."
                : "All known exceptions have been marked as resolved."
            }
            icon={<CheckCircle2 className="h-5 w-5 text-emerald-600" />}
          />
        ) : (
          filteredErrors.map((err, idx) => {
            const isExpanded = expandedId === err.id;
            return (
              <Card
                key={err.id}
                className={`animate-fade-in-up p-5 transition-all ${
                  err.resolved_at
                    ? "opacity-60 bg-[#f4f5f9]"
                    : err.severity === "critical"
                    ? "border-rose-200 bg-rose-50/70"
                    : ""
                }`}
                style={{ animationDelay: `${Math.min(idx, 8) * 35}ms` }}
              >
                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 mb-2">
                      <Badge
                        variant={
                          err.severity === "critical"
                            ? "danger"
                            : err.severity === "error"
                            ? "warning"
                            : "default"
                        }
                      >
                        {err.severity.toUpperCase()}
                      </Badge>
                      <span className="font-mono text-xs font-bold text-brand">{err.source}</span>
                      {err.workspace_id && (
                        <Link
                          href={`/workspaces/${err.workspace_id}`}
                          className="font-mono text-[11px] text-[var(--text-dim)] hover:underline"
                        >
                          ws:{err.workspace_id.slice(0, 8)}…
                        </Link>
                      )}
                      <span className="font-mono text-[11px] text-[var(--text-dim)]">
                        {new Date(err.created_at).toLocaleString([], { dateStyle: "short", timeStyle: "medium" })}
                      </span>
                      {err.resolved_at && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-mono text-emerald-700">
                          <CheckCircle2 className="h-3 w-3" />
                          <span>Resolved</span>
                        </span>
                      )}
                    </div>

                    <p className="font-mono text-xs text-[var(--foreground)] leading-relaxed whitespace-pre-wrap break-all">
                      {err.message}
                    </p>

                    {err.stack_ref && (
                      <div className="mt-3">
                        <button
                          onClick={() => setExpandedId(isExpanded ? null : err.id)}
                          className="inline-flex items-center gap-1.5 text-xs font-mono text-[var(--accent-neon)] hover:underline"
                        >
                          <Terminal className="h-3.5 w-3.5" />
                          <span>Stack Trace Reference</span>
                          {isExpanded ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                        </button>

                        {isExpanded && (
                          <div className="mt-2 rounded-xl border border-[var(--line)] bg-[var(--background)] p-4 font-mono text-[11px] text-[var(--text-muted)] overflow-x-auto whitespace-pre">
                            {err.stack_ref}
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  {!err.resolved_at && (
                    <button
                      onClick={() => resolveError(err.id)}
                      className="shrink-0 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100 transition-all"
                    >
                      Mark Resolved
                    </button>
                  )}
                </div>
              </Card>
            );
          })
        )}
      </div>

      {/* Billing Webhook Inbox & Replay */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-bold text-sm text-[var(--foreground)]">Webhook Inbox &amp; Replay</h2>
            <p className="text-xs text-[var(--text-dim)]">
              Idempotent webhook deliveries received across billing providers. Failed Stripe/Paystack deliveries can be replayed here.
            </p>
          </div>
          <Badge variant={webhooks.some((w) => w.status === "failed") ? "danger" : "success"}>
            {webhooks.filter((w) => w.status === "failed").length} FAILED
          </Badge>
        </div>

        {webhooks.length === 0 ? (
          <p className="text-xs text-[var(--text-dim)] py-4">No webhook events recorded yet.</p>
        ) : (
          <div className="divide-y divide-[var(--line)]">
            {webhooks.slice(0, 25).map((w) => (
              <div key={w.id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={w.status === "processed" ? "success" : w.status === "failed" ? "danger" : "warning"}>
                      {w.status.toUpperCase()}
                    </Badge>
                    <span className="font-mono font-bold text-brand uppercase">{w.provider}</span>
                    <span className="font-mono text-[var(--foreground)]">{w.event_type}</span>
                    <span className="font-mono text-[var(--text-dim)]">attempts:{w.attempts}</span>
                  </div>
                  {w.last_error && <p className="font-mono text-[11px] text-rose-700 break-all">{w.last_error}</p>}
                </div>
                {(w.provider === "stripe" || w.provider === "paystack") && (
                  <GhostButton
                    onClick={() => replayWebhook(w.id)}
                    disabled={replayingId === w.id}
                    className="shrink-0 text-xs py-1.5 px-3"
                  >
                    {replayingId === w.id ? "Replaying…" : "Replay"}
                  </GhostButton>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
