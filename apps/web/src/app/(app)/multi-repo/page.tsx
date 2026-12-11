"use client";

import { useCallback, useEffect, useState } from "react";
import { ModuleGate } from "@/components/ModuleGate";
import { GitBranch, GitCommitHorizontal, GitFork } from "lucide-react";
import { api, type LogicalWorkUnit } from "@/lib/api";
import { useAccessTokenClaims } from "@/lib/auth";
import { PanelGridSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import { Badge, Card, EmptyState, ErrorState, PageContainer, PageHeader, StatCard } from "@/components/ui";

/**
 * Multi-Repo / Monorepo Intelligence (spec Section 5.10): commits sharing
 * a ticket key across more than one repo stitched into a logical unit.
 */
function MultiRepoPageContent() {
  const workspaceId = useAccessTokenClaims()?.workspace_id ?? null;
  const [units, setUnits] = useState<LogicalWorkUnit[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadUnits = useCallback(() => {
    if (!workspaceId) return;
    setError(null);
    setUnits(null);
    api
      .listWorkUnits(workspaceId)
      .then(setUnits)
      .catch(() => setError("Couldn't load cross-repo work units from the API."));
  }, [workspaceId]);

  useEffect(() => {
    if (!workspaceId) return;
    queueMicrotask(() => {
      loadUnits();
    });
  }, [workspaceId, loadUnits]);

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Cross-Repo Graph"
        icon={<GitFork className="h-5 w-5" aria-hidden />}
        title="Multi-Repo Intelligence"
        subtitle="Work that spans multiple connected repositories, stitched into one logical unit by shared ticket keys."
      />

      {!workspaceId && <p className="mt-8 text-sm text-[var(--text-dim)]">Sign in to a workspace to view this page.</p>}

      {workspaceId && error && (
        <div className="mt-8">
          <ErrorState title="Couldn't load multi-repo data" message={error} onRetry={loadUnits} />
        </div>
      )}

      {workspaceId && !units && !error && (
        <div className="mt-8">
          <PanelGridSkeleton count={4} />
        </div>
      )}

      {workspaceId && !error && units && units.length === 0 && (
        <div className="mt-8">
          <EmptyState
            icon={<GitFork className="h-5 w-5" aria-hidden />}
            title="No cross-repo work yet"
            body="Connect two or more repositories and reference the same ticket key in commits across them to see stitched delivery units."
          />
        </div>
      )}

      {workspaceId && !error && units && units.length > 0 && (() => {
        const distinctRepos = new Set(units.flatMap((u) => u.repo_full_names)).size;
        const totalCommits = units.reduce((acc, u) => acc + u.commit_count, 0);

        return (
          <div className="mt-8 space-y-6">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <StatCard
                label="Cross-repo work units"
                value={units.length}
                icon={<GitFork className="h-4 w-4" aria-hidden />}
                hint="Tickets touching ≥ 2 repositories"
              />
              <StatCard
                label="Spanning repositories"
                value={distinctRepos}
                icon={<GitBranch className="h-4 w-4" aria-hidden />}
                hint="Unique connected repos stitched"
              />
              <StatCard
                label="Stitched commits"
                value={totalCommits}
                icon={<GitCommitHorizontal className="h-4 w-4" aria-hidden />}
                hint="Linked across repo boundaries"
              />
            </div>

            <StaggerGroup className="grid gap-4 md:grid-cols-2">
              {units.map((unit) => (
                <StaggerItem key={unit.ticket_key}>
                  <Card interactive className="h-full">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <span className="rounded-md border border-[var(--line)] bg-[#fafbfd] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--foreground)]">
                          {unit.ticket_key}
                        </span>
                        <p className="mt-2 flex items-center gap-1.5 text-sm font-semibold text-[var(--foreground)]">
                          <GitCommitHorizontal className="h-4 w-4 text-[#014251]" aria-hidden />
                          {unit.commit_count} commit{unit.commit_count === 1 ? "" : "s"} across {unit.repo_full_names.length} repos
                        </p>
                      </div>
                      <Badge tone="brand">
                        {new Date(unit.first_committed_at).toLocaleDateString()} – {new Date(unit.last_committed_at).toLocaleDateString()}
                      </Badge>
                    </div>
                    <div className="mt-4 flex flex-wrap gap-2 border-t border-[var(--line)] pt-3">
                      {unit.repo_full_names.map((name) => (
                        <span
                          key={name}
                          className="inline-flex items-center gap-1 rounded-full border border-[var(--line)] bg-[#fafbfd] px-2.5 py-1 font-mono text-[11px] font-medium text-[var(--text-muted)]"
                        >
                          <GitBranch className="h-3 w-3 text-[#014251]" aria-hidden />
                          {name}
                        </span>
                      ))}
                    </div>
                  </Card>
                </StaggerItem>
              ))}
            </StaggerGroup>
          </div>
        );
      })()}
    </PageContainer>
  );
}

export default function MultiRepoPage() {
  return (
    <ModuleGate href="/multi-repo" feature="Cross-Repo Work">
      <MultiRepoPageContent />
    </ModuleGate>
  );
}
