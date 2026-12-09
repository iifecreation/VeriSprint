"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, Layers, ShieldCheck, Terminal, User } from "lucide-react";
import { api, type Ticket } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { TicketCard } from "@/components/TicketCard";
import { TicketListSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import { ConnectRepoPrompt, EmptyState, ErrorState, Input, PageContainer, PageHeader, StatCard } from "@/components/ui";

type DevFilter = "all" | "flagged" | "active" | "done";

/**
 * Developer view — same TicketOut data as the PM dashboard, tailored to
 * your personal delivery queue before standups or PR handoff.
 */
export default function DeveloperViewPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [githubLogin, setGithubLogin] = useState("");
  const [filter, setFilter] = useState<DevFilter>("all");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .me()
      .then((me) => {
        if (me.github_login) {
          setGithubLogin((prev) => prev || me.github_login || "");
        }
      })
      .catch(() => {});
  }, []);

  const loadTickets = useCallback(() => {
    if (!repoId) return;
    setLoading(true);
    setError(null);
    api
      .listTickets(repoId)
      .then(setTickets)
      .catch(() => setError("Couldn't load your tickets from the API. Check your connection and try again."))
      .finally(() => setLoading(false));
  }, [repoId]);

  useEffect(() => {
    if (!repoId) return;
    queueMicrotask(() => {
      loadTickets();
    });
  }, [repoId, loadTickets]);

  const myTickets = useMemo(
    () =>
      githubLogin
        ? tickets.filter((t) => t.assignee_github_login?.toLowerCase() === githubLogin.toLowerCase())
        : tickets,
    [tickets, githubLogin],
  );

  const visibleTickets = useMemo(() => {
    if (filter === "flagged") return myTickets.filter((t) => t.flags.length > 0);
    if (filter === "active") return myTickets.filter((t) => t.status === "in_progress" || t.status === "in_review");
    if (filter === "done") return myTickets.filter((t) => t.status === "done");
    return myTickets;
  }, [myTickets, filter]);

  const stats = useMemo(() => {
    const scored = myTickets.map((t) => t.confidence?.score).filter((s): s is number => typeof s === "number");
    const avg = scored.length > 0 ? Math.round(scored.reduce((a, b) => a + b, 0) / scored.length) : null;
    const flagged = myTickets.filter((t) => t.flags.length > 0).length;
    return { total: myTickets.length, avg, flagged };
  }, [myTickets]);

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Engineer Workbench"
        icon={<Terminal className="h-5 w-5" aria-hidden />}
        title="Developer View"
        subtitle="What your recent commits prove for the tickets assigned to you — verify evidence and clear drift flags before standup."
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative">
              <User className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-dim)]" aria-hidden />
              <Input
                aria-label="GitHub username filter"
                placeholder="GitHub username"
                value={githubLogin}
                onChange={(e) => setGithubLogin(e.target.value)}
                className="w-48 pl-8 text-sm"
              />
            </div>
            <RepoPicker selectedRepoId={repoId} onChange={setRepoId} />
          </div>
        }
      />

      {repoId && !loading && !error && (
        <div className="mt-8 space-y-5">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <StatCard
              label={githubLogin ? `Assigned to @${githubLogin}` : "Repo tickets"}
              value={stats.total}
              icon={<Layers className="h-4 w-4" aria-hidden />}
            />
            <StatCard
              label="Avg. evidence score"
              value={stats.avg !== null ? `${stats.avg}/100` : "—"}
              progress={stats.avg}
              icon={<ShieldCheck className="h-4 w-4" aria-hidden />}
            />
            <StatCard
              label="Tickets flagged"
              value={stats.flagged}
              accent={stats.flagged > 0}
              icon={<AlertTriangle className="h-4 w-4" aria-hidden />}
            />
          </div>

          <div className="inline-flex flex-wrap items-center gap-1.5 rounded-full border border-[var(--line)] bg-white p-1 shadow-2xs">
            {(
              [
                { id: "all", label: `All (${myTickets.length})` },
                { id: "flagged", label: `Flagged (${stats.flagged})` },
                { id: "active", label: "Active" },
                { id: "done", label: "Done" },
              ] as { id: DevFilter; label: string }[]
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                  filter === tab.id
                    ? "bg-[#014251] text-white"
                    : "text-[var(--text-muted)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="mt-6 space-y-4">
        {!repoId && !loading && !error && <ConnectRepoPrompt context="your personal ticket queue" />}
        {loading && <TicketListSkeleton count={3} />}
        {!loading && error && (
          <ErrorState title="Couldn't load tickets" message={error} onRetry={loadTickets} />
        )}
        {!loading && !error && visibleTickets.length === 0 && repoId && (
          <EmptyState
            icon={<CheckCircle2 className="h-5 w-5" aria-hidden />}
            title={
              filter !== "all"
                ? "No matching tickets in this view"
                : githubLogin
                  ? `No tickets assigned to @${githubLogin} in this repo yet`
                  : "Enter your GitHub username"
            }
            body={
              filter !== "all"
                ? "Switch back to All to inspect every assigned ticket."
                : githubLogin
                  ? "Assign a ticket to your handle or clear the username filter to browse all repo tickets."
                  : "Filter the queue down to commits and tickets assigned to you."
            }
          />
        )}
        {!loading && !error && visibleTickets.length > 0 && (
          <StaggerGroup className="space-y-4">
            {visibleTickets.map((ticket) => (
              <StaggerItem key={ticket.id}>
                <TicketCard
                  ticket={ticket}
                  onUpdated={(updated) => setTickets((prev) => prev.map((t) => (t.id === updated.id ? updated : t)))}
                />
              </StaggerItem>
            ))}
          </StaggerGroup>
        )}
      </div>
    </PageContainer>
  );
}
