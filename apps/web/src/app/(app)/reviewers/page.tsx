"use client";

import { useEffect, useMemo, useState } from "react";
import { CheckCircle2, FileCode2, GitPullRequest, Link2Off, Sparkles, UserCheck } from "lucide-react";
import { api, type PRAutoRouteResult, type PullRequest } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { PanelGridSkeleton, SkeletonBox } from "@/components/Skeletons";
import { FadeIn, StaggerGroup, StaggerItem } from "@/components/Reveal";
import { Badge, Card, ConnectRepoPrompt, EmptyState, ErrorState, FeatureDisabledState, PageContainer, PageHeader, PrimaryButton, Select, StatCard } from "@/components/ui";

type PrFilter = "all" | "open" | "unlinked";

/**
 * PR AutoRoute (Phase 3 competitor-parity): suggests reviewers for a PR based
 * on real commit history touching the same files.
 */
export default function ReviewersPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [prs, setPrs] = useState<PullRequest[]>([]);
  const [prsLoading, setPrsLoading] = useState(false);
  const [prsError, setPrsError] = useState<string | null>(null);
  const [selectedPrId, setSelectedPrId] = useState<string | null>(null);
  const [prFilter, setPrFilter] = useState<PrFilter>("all");
  const [result, setResult] = useState<PRAutoRouteResult | null>(null);
  const [status, setStatus] = useState<"idle" | "loading" | "error">("idle");

  useEffect(() => {
    api
      .resolvedFeatureFlags(["pr_autoroute"])
      .then((r) => setEnabled(r.flags.pr_autoroute ?? false))
      .catch(() => setEnabled(false));
  }, []);

  function loadPullRequests(targetRepoId: string) {
    setPrsLoading(true);
    setPrsError(null);
    api
      .listPullRequests(targetRepoId)
      .then((data) => {
        setPrs(data);
        if (data.length > 0) setSelectedPrId(data[0].id);
      })
      .catch(() => setPrsError("Couldn't load pull requests for this repository."))
      .finally(() => setPrsLoading(false));
  }

  useEffect(() => {
    if (!repoId || !enabled) return;
    queueMicrotask(() => {
      setPrs([]);
      setSelectedPrId(null);
      setResult(null);
      loadPullRequests(repoId);
    });
  }, [repoId, enabled]);

  const openPrCount = useMemo(() => prs.filter((p) => p.state === "open").length, [prs]);
  const mergedPrCount = useMemo(() => prs.filter((p) => p.state === "merged").length, [prs]);
  const unlinkedPrCount = useMemo(() => prs.filter((p) => !p.linked_ticket_key).length, [prs]);

  const filteredPrs = useMemo(() => {
    if (prFilter === "open") return prs.filter((p) => p.state === "open");
    if (prFilter === "unlinked") return prs.filter((p) => !p.linked_ticket_key);
    return prs;
  }, [prs, prFilter]);

  const activePrId = useMemo(() => {
    if (filteredPrs.some((p) => p.id === selectedPrId)) return selectedPrId;
    return filteredPrs[0]?.id ?? null;
  }, [filteredPrs, selectedPrId]);

  const selectedPr = filteredPrs.find((p) => p.id === activePrId) ?? null;

  async function handleSuggest() {
    if (!activePrId) return;
    setStatus("loading");
    try {
      setResult(await api.suggestReviewers(activePrId));
      setStatus("idle");
    } catch {
      setStatus("error");
    }
  }

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Review Intelligence"
        icon={<GitPullRequest className="h-5 w-5" aria-hidden />}
        title="PR AutoRoute"
        subtitle="Reviewer routing grounded in real file-level commit authorship — never a synthetic expertise guess."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      {enabled === null && (
        <div className="mt-8">
          <PanelGridSkeleton count={1} />
        </div>
      )}

      {enabled === false && (
        <div className="mt-8">
          <FeatureDisabledState feature="PR AutoRoute" />
        </div>
      )}

      {enabled && (
        <>
          {prs.length > 0 && !prsLoading && (
            <div className="mt-8 grid grid-cols-1 gap-4 sm:grid-cols-3">
              <StatCard
                label="Open PRs"
                value={openPrCount}
                icon={<GitPullRequest className="h-4 w-4" aria-hidden />}
                hint="Awaiting review or merge"
              />
              <StatCard
                label="Merged PRs"
                value={mergedPrCount}
                icon={<CheckCircle2 className="h-4 w-4" aria-hidden />}
                hint="Completed in ingested history"
              />
              <StatCard
                label="Missing ticket link"
                value={unlinkedPrCount}
                accent={unlinkedPrCount > 0}
                icon={<Link2Off className="h-4 w-4" aria-hidden />}
                hint="PRs without a Jira/Linear key"
              />
            </div>
          )}

          <Card className={`${prs.length > 0 && !prsLoading ? "mt-6" : "mt-8"} space-y-4`}>
            {prs.length > 0 && !prsLoading && (
              <div className="inline-flex flex-wrap items-center gap-1 rounded-full border border-[var(--line)] bg-[#fafbfd] p-1">
                {(
                  [
                    { id: "all", label: `All (${prs.length})` },
                    { id: "open", label: `Open (${openPrCount})` },
                    { id: "unlinked", label: `Unlinked (${unlinkedPrCount})` },
                  ] as { id: PrFilter; label: string }[]
                ).map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => {
                      setPrFilter(tab.id);
                      setResult(null);
                    }}
                    className={`rounded-full px-3 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                      prFilter === tab.id
                        ? "bg-[#014251] text-white"
                        : "text-[var(--text-muted)] hover:bg-white hover:text-[var(--foreground)]"
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            )}

            <div className="flex flex-wrap items-end gap-4">
              <div className="min-w-[280px] flex-1">
                <label className="block text-xs font-semibold text-[var(--text-dim)]">Pull request</label>
                {prsLoading ? (
                  <SkeletonBox className="mt-1.5 h-10 w-full rounded-xl" />
                ) : filteredPrs.length === 0 ? (
                  <p className="mt-2 text-sm text-[var(--text-dim)]">
                    {repoId
                      ? prs.length === 0
                        ? "No pull requests ingested yet for this repo."
                        : "No pull requests match the current filter."
                      : "Pick a repo above."}
                  </p>
                ) : (
                  <div className="mt-1.5">
                    <Select
                      className="w-full"
                      value={activePrId ?? ""}
                      onChange={(e) => {
                        setSelectedPrId(e.target.value);
                        setResult(null);
                      }}
                    >
                      {filteredPrs.map((pr) => (
                        <option key={pr.id} value={pr.id}>
                          #{pr.number} {pr.title} ({pr.state})
                        </option>
                      ))}
                    </Select>
                  </div>
                )}
              </div>
              <PrimaryButton onClick={handleSuggest} disabled={!activePrId || prsLoading || status === "loading"}>
                <Sparkles className="h-4 w-4" aria-hidden />
                {status === "loading" ? "Suggesting…" : "Suggest reviewers"}
              </PrimaryButton>
            </div>
          </Card>

          {prsError && repoId && (
            <div className="mt-4">
              <ErrorState title="Couldn't load pull requests" message={prsError} onRetry={() => loadPullRequests(repoId)} />
            </div>
          )}

          {status === "error" && (
            <div className="mt-4">
              <ErrorState title="Suggestion failed" message="Couldn't reach the API to suggest reviewers." onRetry={handleSuggest} />
            </div>
          )}

          {status === "loading" && (
            <div className="mt-6">
              <PanelGridSkeleton count={2} />
            </div>
          )}

          {selectedPr && (
            <p className="mt-4 font-mono text-xs text-[var(--text-dim)]">
              @{selectedPr.author_github_login} opened #{selectedPr.number} on {new Date(selectedPr.opened_at).toLocaleDateString()}
              {selectedPr.linked_ticket_key && <> · linked to {selectedPr.linked_ticket_key}</>}
            </p>
          )}

          {selectedPr &&
            (selectedPr.policy_labels_applied.length > 0 ||
              selectedPr.policy_reviewers_requested.length > 0 ||
              selectedPr.policy_auto_approved_sha) && (
              <Card className="mt-4">
                <h2 className="text-sm font-semibold text-[var(--foreground)]">PR Workflow Automation</h2>
                <p className="mt-1 text-xs text-[var(--text-dim)]">
                  Actions executed on GitHub under workspace PR policy flags.
                </p>
                {selectedPr.policy_labels_applied.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {selectedPr.policy_labels_applied.map((l) => (
                      <Badge key={l} tone="default">
                        {l}
                      </Badge>
                    ))}
                  </div>
                )}
                {selectedPr.policy_reviewers_requested.length > 0 && (
                  <p className="mt-2 text-sm text-[var(--text-muted)]">
                    Review requested from: {selectedPr.policy_reviewers_requested.map((r) => `@${r}`).join(", ")}
                  </p>
                )}
                {selectedPr.policy_auto_approved_sha && (
                  <p className="mt-2 text-sm text-[var(--text-muted)]">
                    <Badge tone="success">auto-approved</Badge> at commit{" "}
                    <span className="font-mono text-xs">{selectedPr.policy_auto_approved_sha.slice(0, 7)}</span>
                  </p>
                )}
              </Card>
            )}

          {result && (
            <FadeIn>
              <div className="mt-6 space-y-4">
                <Card>
                  <div className="flex items-center gap-2">
                    <UserCheck className="h-4 w-4 text-[#014251]" aria-hidden />
                    <h2 className="text-sm font-semibold text-[var(--foreground)]">Top suggested reviewers</h2>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {result.top_suggested_reviewers.length === 0 ? (
                      <p className="text-sm text-[var(--text-dim)]">No history found for this PR&apos;s files — no reviewer has touched them before.</p>
                    ) : (
                      result.top_suggested_reviewers.map((r) => (
                        <Badge key={r} tone="brand">
                          @{r}
                        </Badge>
                      ))
                    )}
                  </div>
                </Card>

                {result.suggestions.length > 0 && (
                  <Card>
                    <div className="flex items-center gap-2">
                      <FileCode2 className="h-4 w-4 text-[#014251]" aria-hidden />
                      <h2 className="text-sm font-semibold text-[var(--foreground)]">By touched file</h2>
                    </div>
                    <StaggerGroup className="mt-3 space-y-2.5">
                      {result.suggestions.map((s) => (
                        <StaggerItem key={s.file_path}>
                          <li className="list-none rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3 text-sm">
                            <p className="font-mono text-xs font-medium text-[var(--foreground)]">{s.file_path}</p>
                            <p className="mt-1 text-xs font-semibold text-[#014251]">
                              {s.suggested_reviewers.map((r) => `@${r}`).join(", ")}
                            </p>
                            <p className="mt-1 text-xs text-[var(--text-dim)]">{s.basis}</p>
                          </li>
                        </StaggerItem>
                      ))}
                    </StaggerGroup>
                  </Card>
                )}
              </div>
            </FadeIn>
          )}

          {!repoId && !prsLoading && !prsError && (
            <div className="mt-6">
              <ConnectRepoPrompt context="file-level PR reviewer routing" />
            </div>
          )}

          {!prsLoading && !prsError && !result && prs.length === 0 && repoId && (
            <div className="mt-6">
              <EmptyState
                icon={<GitPullRequest className="h-5 w-5" aria-hidden />}
                title="No pull requests yet"
                body="PRs appear here as soon as the GitHub App ingests repository pull requests."
              />
            </div>
          )}
        </>
      )}
    </PageContainer>
  );
}
