"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type AuditLogEntry } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { TicketListSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import { Card, EmptyState, ErrorState, PageHeader, SecondaryButton } from "@/components/ui";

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
    <div className="mx-auto max-w-4xl px-6 py-10">
      <PageHeader
        title="Audit Log"
        subtitle="Every meaningful state change, append-only and exportable — for regulated-industry compliance."
        actions={
          <div className="flex items-center gap-2">
            <RepoPicker selectedRepoId={repoId} onChange={setRepoId} />
            {repoId && <SecondaryButton href={api.auditExportUrl(repoId)}>Export CSV</SecondaryButton>}
          </div>
        }
      />

      <div className="mt-8 space-y-2">
        {loading && <TicketListSkeleton count={4} />}
        {!loading && error && (
          <ErrorState title="Couldn't load audit log" message={error} onRetry={loadAudit} />
        )}
        {!loading && !error && entries.length === 0 && repoId && (
          <EmptyState title="No audit entries for this repo yet" />
        )}
        {!loading && !error && entries.length > 0 && (
          <StaggerGroup className="space-y-2">
            {entries.map((e) => (
              <StaggerItem key={e.id}>
                <Card className="py-3.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-[var(--foreground)]">{e.action}</span>
                    <span className="text-xs text-[var(--text-dim)]">{new Date(e.created_at).toLocaleString()}</span>
                  </div>
                  <p className="mt-0.5 text-xs text-[var(--text-dim)]">
                    {e.actor} · {e.entity_type} {e.entity_id.slice(0, 8)}
                  </p>
                </Card>
              </StaggerItem>
            ))}
          </StaggerGroup>
        )}
      </div>
    </div>
  );
}
