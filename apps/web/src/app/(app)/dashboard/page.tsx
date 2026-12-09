"use client";

import { useEffect, useState } from "react";
import { api, API_BASE_URL, type DashboardSummary, type Ticket } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { TicketCard } from "@/components/TicketCard";
import { Card, EmptyState, ErrorState, Input, PageHeader, PrimaryButton, SecondaryButton, StatCard } from "@/components/ui";
import { FadeIn, StaggerGroup, StaggerItem } from "@/components/Reveal";
import { StatGridSkeleton, TicketListSkeleton } from "@/components/Skeletons";

const STATUS_OPTIONS = ["todo", "in_progress", "in_review", "done"] as const;

/**
 * PM Dashboard — "claimed vs shipped" across the whole team. Same underlying
 * data as the Developer view (app/dev/page.tsx), just unfiltered and framed
 * as a team overview instead of "your tickets".
 */
export default function DashboardPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [hasNoRepos, setHasNoRepos] = useState(false);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reposLoaded, setReposLoaded] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [key, setKey] = useState("");
  const [title, setTitle] = useState("");
  const [status, setStatus] = useState<(typeof STATUS_OPTIONS)[number]>("todo");
  const [assignee, setAssignee] = useState("");
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    // First-run signal for the welcome card below — RepoPicker does its own
    // identical fetch for the picker itself; this is a second, cheap,
    // read-only call rather than threading a "repos are empty" callback
    // through RepoPicker's props for every one of its other callers.
    api
      .listRepos()
      .then((repos) => {
        setHasNoRepos(repos.length === 0);
        setReposLoaded(true);
      })
      .catch(() => {
        setReposLoaded(true);
      });
  }, []);

  async function refresh() {
    if (!repoId) return;
    setLoading(true);
    setError(null);
    try {
      const [summaryData, ticketData] = await Promise.all([api.dashboardSummary(repoId), api.listTickets(repoId)]);
      setSummary(summaryData);
      setTickets(ticketData);
    } catch {
      setError("Couldn't reach the API to load dashboard data. Check your network connection or try again.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!repoId) return;
    // Deferred to a microtask — the effect body fetches from the API (an
    // external system), so the resulting setState calls aren't a synchronous
    // render-triggering pattern even though the first one looks like it is.
    queueMicrotask(() => {
      refresh();
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [repoId]);

  async function handleCreate() {
    if (!repoId || !key.trim() || !title.trim()) return;
    setCreating(true);
    try {
      await api.createTicket({
        repo_id: repoId,
        key: key.trim(),
        title: title.trim(),
        status,
        assignee_github_login: assignee.trim() || undefined,
      });
      setKey("");
      setTitle("");
      setAssignee("");
      setStatus("todo");
      setFormOpen(false);
      await refresh();
    } finally {
      setCreating(false);
    }
  }

  function handleTicketUpdated(updated: Ticket) {
    setTickets((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
  }

  return (
    <div className="mx-auto max-w-5xl px-6 py-10">
      <PageHeader
        title="PM Dashboard"
        subtitle="Claimed vs. shipped across the whole team — every judgment here traces back to a real commit."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      {!reposLoaded && !repoId && <StatGridSkeleton count={3} />}

      {loading && !summary && repoId && <StatGridSkeleton count={3} />}

      {summary && !error && (
        <StaggerGroup className="mt-8 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <StaggerItem><StatCard label="Tickets tracked" value={summary.ticket_count} /></StaggerItem>
          <StaggerItem><StatCard label="Avg. confidence" value={summary.avg_confidence !== null ? `${summary.avg_confidence}/100` : "—"} /></StaggerItem>
          <StaggerItem><StatCard label="Open flags" value={summary.open_flags} accent={summary.open_flags > 0} /></StaggerItem>
        </StaggerGroup>
      )}

      {reposLoaded && hasNoRepos && !repoId && (
        <FadeIn>
          <div className="mt-8">
            <EmptyState
              title="Welcome to VeriSprint"
              body="Connect a GitHub repo to start seeing real evidence — commits, PRs, and tickets, backed by what actually shipped. Takes about a minute, no credit card needed."
              action={
                <a
                  href={`${API_BASE_URL}/github/install`}
                  className="inline-flex items-center justify-center rounded-full bg-[var(--accent-neon)] px-5 py-2.5 text-sm font-semibold text-white transition-all hover:bg-[var(--accent-neon-hover)] hover:-translate-y-0.5 shadow-sm"
                >
                  Connect a GitHub repo →
                </a>
              }
            />
          </div>
        </FadeIn>
      )}

      {repoId && (
        <div className="mt-8">
          {!formOpen ? (
            <SecondaryButton onClick={() => setFormOpen(true)} disabled={!repoId}>+ New ticket</SecondaryButton>
          ) : (
            <Card className="flex flex-wrap items-end gap-4">
              <div>
                <label className="block text-xs font-semibold text-[var(--text-dim)]">Key</label>
                <Input className="mt-1.5" value={key} onChange={(e) => setKey(e.target.value)} placeholder="ENG-101" />
              </div>
              <div className="min-w-[220px] flex-1">
                <label className="block text-xs font-semibold text-[var(--text-dim)]">Title</label>
                <Input className="mt-1.5 w-full" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Add login flow" />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[var(--text-dim)]">Status</label>
                <select
                  className="mt-1.5 rounded-lg border border-[var(--line-strong)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--foreground)]"
                  value={status}
                  onChange={(e) => setStatus(e.target.value as (typeof STATUS_OPTIONS)[number])}
                >
                  {STATUS_OPTIONS.map((s) => (
                    <option key={s} value={s}>{s.replace("_", " ")}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-[var(--text-dim)]">Assignee (optional)</label>
                <Input className="mt-1.5" value={assignee} onChange={(e) => setAssignee(e.target.value)} placeholder="octocat" />
              </div>
              <PrimaryButton onClick={handleCreate} disabled={!key.trim() || !title.trim() || creating}>
                {creating ? "Creating…" : "Create ticket"}
              </PrimaryButton>
              <SecondaryButton onClick={() => setFormOpen(false)}>Cancel</SecondaryButton>
            </Card>
          )}
        </div>
      )}

      <div className="mt-8">
        {loading && <TicketListSkeleton count={3} />}
        {!loading && error && (
          <ErrorState title="Couldn't load dashboard" message={error} onRetry={refresh} />
        )}
        {!loading && !error && tickets.length === 0 && repoId && (
          <FadeIn>
            <EmptyState title="No tickets yet" body="Create one above, connect Jira/Linear, or wait for the reconciliation worker to pick up linked commits." />
          </FadeIn>
        )}
        {!loading && !error && tickets.length > 0 && (
          <StaggerGroup className="space-y-4">
            {tickets.map((ticket) => (
              <StaggerItem key={ticket.id}>
                <TicketCard ticket={ticket} onUpdated={handleTicketUpdated} />
              </StaggerItem>
            ))}
          </StaggerGroup>
        )}
      </div>
    </div>
  );
}
