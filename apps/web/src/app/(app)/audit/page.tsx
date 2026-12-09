"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, Download, Layers, Search, ShieldCheck, Users } from "lucide-react";
import { api, type AuditLogEntry } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { TicketListSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import { Badge, Card, ConnectRepoPrompt, EmptyState, ErrorState, Input, PageContainer, PageHeader, SecondaryButton, StatCard } from "@/components/ui";

/** Compliance & Audit Trail mode (spec Section 5.12) — every state change, timestamped and exportable. */
export default function AuditPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [entries, setEntries] = useState<AuditLogEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [entityFilter, setEntityFilter] = useState<string>("all");
  const [query, setQuery] = useState("");

  const loadAudit = useCallback(() => {
    if (!repoId) return;
    setLoading(true);
    setError(null);
    api
      .listAuditLog(repoId)
      .then(setEntries)
      .catch(() => setError("Couldn't load the compliance audit log from the API."))
      .finally(() => setLoading(false));
  }, [repoId]);

  useEffect(() => {
    if (!repoId) return;
    queueMicrotask(() => {
      loadAudit();
    });
  }, [repoId, loadAudit]);

  const entityTypes = useMemo(() => {
    const types = Array.from(new Set(entries.map((e) => e.entity_type))).sort();
    return ["all", ...types];
  }, [entries]);

  const filteredEntries = useMemo(() => {
    const q = query.trim().toLowerCase();
    return entries.filter((e) => {
      if (entityFilter !== "all" && e.entity_type !== entityFilter) return false;
      if (!q) return true;
      return (
        e.action.toLowerCase().includes(q) ||
        e.actor.toLowerCase().includes(q) ||
        e.entity_type.toLowerCase().includes(q) ||
        e.entity_id.toLowerCase().includes(q)
      );
    });
  }, [entries, entityFilter, query]);

  const distinctActors = useMemo(() => new Set(entries.map((e) => e.actor)).size, [entries]);

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Compliance Trail"
        icon={<ShieldCheck className="h-5 w-5" aria-hidden />}
        title="Audit Log"
        subtitle="Append-only ledger of workspace, ticket, and verification events — exportable as CSV for compliance reviews."
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <RepoPicker selectedRepoId={repoId} onChange={setRepoId} />
            {repoId && (
              <SecondaryButton href={api.auditExportUrl(repoId)} className="px-4 py-2 text-xs">
                <Download className="h-3.5 w-3.5" aria-hidden />
                Export CSV
              </SecondaryButton>
            )}
          </div>
        }
      />

      <div className="mt-8 space-y-2.5">
        {!repoId && !loading && !error && <ConnectRepoPrompt context="the repository compliance audit trail" />}
        {loading && <TicketListSkeleton count={4} />}
        {!loading && error && (
          <ErrorState title="Couldn't load audit log" message={error} onRetry={loadAudit} />
        )}
        {!loading && !error && entries.length === 0 && repoId && (
          <EmptyState
            icon={<ShieldCheck className="h-5 w-5" aria-hidden />}
            title="No audit entries for this repo yet"
            body="Events appear here automatically as tickets, reviews, and settings change."
          />
        )}
        {!loading && !error && entries.length > 0 && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <StatCard
                label="Events recorded"
                value={entries.length}
                icon={<Activity className="h-4 w-4" aria-hidden />}
                hint="Append-only repository audit entries"
              />
              <StatCard
                label="Distinct actors"
                value={distinctActors}
                icon={<Users className="h-4 w-4" aria-hidden />}
                hint="Users & integrations logged"
              />
              <StatCard
                label="Entity types"
                value={Math.max(0, entityTypes.length - 1)}
                icon={<Layers className="h-4 w-4" aria-hidden />}
                hint="Tracked resource categories"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="inline-flex flex-wrap items-center gap-1 rounded-full border border-[var(--line)] bg-white p-1 shadow-2xs">
                {entityTypes.map((type) => (
                  <button
                    key={type}
                    type="button"
                    onClick={() => setEntityFilter(type)}
                    className={`rounded-full px-3 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                      entityFilter === type
                        ? "bg-[#014251] text-white"
                        : "text-[var(--text-muted)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)]"
                    }`}
                  >
                    {type === "all" ? `All (${entries.length})` : type}
                  </button>
                ))}
              </div>
              <div className="relative min-w-[240px] flex-1 sm:max-w-xs">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-dim)]" aria-hidden />
                <Input
                  type="search"
                  aria-label="Filter audit events"
                  placeholder="Filter by action, actor, or entity ID…"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  className="w-full pl-8 text-xs"
                />
              </div>
            </div>

            {filteredEntries.length === 0 ? (
              <EmptyState
                icon={<Search className="h-5 w-5" aria-hidden />}
                title="No matching audit entries"
                body="Clear the search filter or switch back to All entity types."
              />
            ) : (
              <StaggerGroup className="space-y-2.5">
                {filteredEntries.map((e) => (
                  <StaggerItem key={e.id}>
                    <Card interactive className="py-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2.5">
                          <Badge tone="brand">{e.entity_type}</Badge>
                          <span className="font-semibold text-[var(--foreground)]">{e.action}</span>
                        </div>
                        <span className="font-mono text-xs text-[var(--text-dim)]">
                          {new Date(e.created_at).toLocaleString()}
                        </span>
                      </div>
                      <p className="mt-1.5 font-mono text-xs text-[var(--text-dim)]">
                        actor: {e.actor} · entity: {e.entity_id.slice(0, 8)}
                      </p>
                    </Card>
                  </StaggerItem>
                ))}
              </StaggerGroup>
            )}
          </div>
        )}
      </div>
    </PageContainer>
  );
}
