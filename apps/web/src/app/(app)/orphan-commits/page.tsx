"use client";

import { useCallback, useEffect, useState } from "react";
import { GitCommitVertical, Link2, ScanSearch } from "lucide-react";
import { api, type OrphanCommit } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { TicketListSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import { Badge, Card, ConnectRepoPrompt, EmptyState, ErrorState, Input, PageContainer, PageHeader, PrimaryButton, SecondaryButton } from "@/components/ui";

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
    <PageContainer>
      <PageHeader
        eyebrow="Unlinked Delivery"
        icon={<GitCommitVertical className="h-5 w-5" aria-hidden />}
        title="Orphan Commits"
        subtitle="Commits shipped with no matching ticket key — attach them to existing tickets so delivery credit isn't lost."
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <RepoPicker selectedRepoId={repoId} onChange={setRepoId} />
            <SecondaryButton disabled={!repoId || busy} onClick={handleDetect} className="text-xs">
              <ScanSearch className="h-3.5 w-3.5" aria-hidden />
              {busy ? "Scanning…" : "Scan for orphans"}
            </SecondaryButton>
          </div>
        }
      />

      <div className="mt-8 space-y-3">
        {actionError && <ErrorState title="Action failed" message={actionError} />}
        {!repoId && !loading && !error && <ConnectRepoPrompt context="unlinked orphan commits" />}
        {loading && <TicketListSkeleton count={3} />}
        {!loading && error && <ErrorState title="Couldn't load orphan commits" message={error} onRetry={refresh} />}
        {!loading && !error && commits.length === 0 && repoId && (
          <EmptyState
            icon={<GitCommitVertical className="h-5 w-5" aria-hidden />}
            title="No orphan commits found"
            body="All indexed commits map cleanly to tracked tickets, or run a scan above to inspect recent history."
          />
        )}
        {!loading && !error && commits.length > 0 && (
          <StaggerGroup className="space-y-3">
            {commits.map((c) => (
              <StaggerItem key={c.id}>
                <Card interactive>
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-md border border-[var(--line)] bg-[#fafbfd] px-2 py-0.5 font-mono text-xs font-semibold text-[#014251]">
                          {c.sha.slice(0, 7)}
                        </span>
                        <Badge>{c.files_changed} file(s)</Badge>
                        <span className="font-mono text-xs text-[var(--text-dim)]">@{c.author_github_login}</span>
                        <span className="text-xs text-[var(--text-dim)]">· {new Date(c.committed_at).toLocaleDateString()}</span>
                      </div>
                      <p className="mt-2 font-medium text-[var(--foreground)]">{c.message.split("\n")[0]}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Input
                        className="w-32 text-xs"
                        placeholder="ENG-123"
                        value={linkInputs[c.id] ?? ""}
                        onChange={(e) => setLinkInputs((prev) => ({ ...prev, [c.id]: e.target.value }))}
                      />
                      <PrimaryButton
                        onClick={() => handleLink(c.id)}
                        disabled={!linkInputs[c.id]?.trim()}
                        className="text-xs"
                      >
                        <Link2 className="h-3.5 w-3.5" aria-hidden />
                        Link
                      </PrimaryButton>
                    </div>
                  </div>
                </Card>
              </StaggerItem>
            ))}
          </StaggerGroup>
        )}
      </div>
    </PageContainer>
  );
}
