"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type OrphanCommit } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { TicketListSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import { Card, EmptyState, ErrorState, Input, PageHeader, SecondaryButton } from "@/components/ui";

/** Orphan Commit Detector (spec Section 5.6) — real work with no linked ticket. */
export default function OrphanCommitsPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [commits, setCommits] = useState<OrphanCommit[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [linkInputs, setLinkInputs] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    if (!repoId) return;
    setLoading(true);
    setError(null);
    try {
      setCommits(await api.listOrphanCommits(repoId));
    } catch {
      setError("Couldn't load orphan commits from the API.");
    } finally {
      setLoading(false);
    }
  }, [repoId]);

  useEffect(() => {
    // Deferred to a microtask — see dashboard/page.tsx for why.
    queueMicrotask(() => {
      refresh();
    });
  }, [refresh]);

  async function handleDetect() {
    if (!repoId) return;
    setBusy(true);
    setActionError(null);
    try {
      await api.detectOrphans(repoId);
      await refresh();
    } catch {
      setActionError("Couldn't trigger orphan commit scan.");
    } finally {
      setBusy(false);
    }
  }

  async function handleLink(commitId: string) {
    const key = linkInputs[commitId];
    if (!key?.trim()) return;
    setActionError(null);
    try {
      await api.linkOrphanCommit(commitId, key.trim());
      await refresh();
    } catch {
      setActionError("Couldn't link that commit to the ticket key.");
    }
  }

  return (
    <div className="mx-auto max-w-3xl px-6 py-10">
      <PageHeader
        title="Orphan Commits"
        subtitle="Real work shipped with no linked ticket — link it, or leave it as-is."
        actions={
          <div className="flex items-center gap-2">
            <RepoPicker selectedRepoId={repoId} onChange={setRepoId} />
            <SecondaryButton disabled={!repoId || busy} onClick={handleDetect}>
              {busy ? "Scanning…" : "Scan for orphans"}
            </SecondaryButton>
          </div>
        }
      />

      <div className="mt-8 space-y-3">
        {actionError && <ErrorState title="Action failed" message={actionError} />}
        {loading && <TicketListSkeleton count={3} />}
        {!loading && error && <ErrorState title="Couldn't load orphan commits" message={error} onRetry={refresh} />}
        {!loading && !error && commits.length === 0 && (
          <EmptyState title="No orphan commits found" body="Or none scanned yet." />
        )}
        {!loading && !error && commits.length > 0 && (
          <StaggerGroup className="space-y-3">
            {commits.map((c) => (
              <StaggerItem key={c.id}>
                <Card>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="font-mono text-xs text-[var(--text-dim)]">{c.sha.slice(0, 7)}</p>
                      <p className="mt-1 text-sm text-[var(--foreground)]">{c.message.split("\n")[0]}</p>
                      <p className="mt-0.5 text-xs text-[var(--text-dim)]">
                        @{c.author_github_login} · {new Date(c.committed_at).toLocaleDateString()} · {c.files_changed} file(s)
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Input
                        className="w-28"
                        placeholder="ENG-123"
                        value={linkInputs[c.id] ?? ""}
                        onChange={(e) => setLinkInputs((prev) => ({ ...prev, [c.id]: e.target.value }))}
                      />
                      <button
                        onClick={() => handleLink(c.id)}
                        className="rounded-full bg-[var(--accent-neon)] px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-[var(--accent-neon-hover)]"
                      >
                        Link
                      </button>
                    </div>
                  </div>
                </Card>
              </StaggerItem>
            ))}
          </StaggerGroup>
        )}
      </div>
    </div>
  );
}
