"use client";

import { useCallback, useEffect, useState } from "react";
import { Download, ShieldCheck } from "lucide-react";
import { api, type AuditLogEntry } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { TicketListSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import { Badge, Card, ConnectRepoPrompt, EmptyState, ErrorState, PageContainer, PageHeader, SecondaryButton } from "@/components/ui";

/** Compliance & Audit Trail mode (spec Section 5.12) — every state change, timestamped and exportable. */
export default function AuditPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [entries, setEntries] = useState<AuditLogEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
          <StaggerGroup className="space-y-2.5">
            {entries.map((e) => (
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
    </PageContainer>
  );
}
