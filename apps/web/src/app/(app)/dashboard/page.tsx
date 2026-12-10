"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  FileCheck2,
  FileText,
  GitBranch,
  GitCommitVertical,
  GitPullRequest,
  LayoutDashboard,
  Plus,
  Search,
  Sparkles,
} from "lucide-react";
import { api, API_BASE_URL, type DashboardSummary, type Ticket } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { DeliveryPulseChart } from "@/components/SEICharts";
import { TicketCard } from "@/components/TicketCard";
import {
  Badge,
  Card,
  ConfidenceRing,
  EmptyState,
  ErrorState,
  Input,
  PageContainer,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  Select,
  StatCard,
} from "@/components/ui";
import { FadeIn, StaggerGroup, StaggerItem } from "@/components/Reveal";
import { StatGridSkeleton, TicketListSkeleton } from "@/components/Skeletons";

const STATUS_OPTIONS = ["todo", "in_progress", "in_review", "done"] as const;
type FilterTab = "all" | "flagged" | (typeof STATUS_OPTIONS)[number];

const STATUS_SEGMENTS: Array<{
  key: (typeof STATUS_OPTIONS)[number];
  label: string;
  barClass: string;
  dotClass: string;
}> = [
  { key: "done", label: "Done", barClass: "bg-emerald-500", dotClass: "bg-emerald-500" },
  { key: "in_review", label: "In review", barClass: "bg-amber-500", dotClass: "bg-amber-500" },
  { key: "in_progress", label: "In progress", barClass: "bg-sky-500", dotClass: "bg-sky-500" },
  { key: "todo", label: "To do", barClass: "bg-slate-400", dotClass: "bg-slate-400" },
];

const QUICK_LAUNCH = [
  {
    href: "/assurance",
    title: "Requirements Audit",
    desc: "Verify PRD vs. shipped code",
    icon: FileCheck2,
  },
  {
    href: "/reports",
    title: "Assurance Reports",
    desc: "Client & stakeholder proof",
    icon: FileText,
  },
  {
    href: "/orphan-commits",
    title: "Orphan Commits",
    desc: "Find unlinked code",
    icon: GitCommitVertical,
  },
  {
    href: "/reviewers",
    title: "PR Assurance",
    desc: "File-history routing",
    icon: GitPullRequest,
  },
];

/**
 * PM Dashboard — "claimed vs shipped" delivery cockpit backed by commit evidence.
 */
export default function DashboardPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [hasNoRepos, setHasNoRepos] = useState(false);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reposLoaded, setReposLoaded] = useState(false);
  const [filter, setFilter] = useState<FilterTab>("all");
  const [search, setSearch] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [key, setKey] = useState("");
  const [title, setTitle] = useState("");
  const [status, setStatus] = useState<(typeof STATUS_OPTIONS)[number]>("todo");
  const [assignee, setAssignee] = useState("");
  const [creating, setCreating] = useState(false);

  useEffect(() => {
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

  const counts = useMemo(() => {
    const byStatus: Record<string, number> = { todo: 0, in_progress: 0, in_review: 0, done: 0 };
    let flagged = 0;
    let verified = 0;
    let unscored = 0;
    for (const t of tickets) {
      byStatus[t.status] = (byStatus[t.status] ?? 0) + 1;
      if (t.flags.length > 0) flagged += 1;
      if (t.confidence === null) unscored += 1;
      else if (t.confidence.score >= 75) verified += 1;
    }
    return { byStatus, flagged, verified, unscored };
  }, [tickets]);

  const filteredTickets = useMemo(() => {
    const q = search.trim().toLowerCase();
    return tickets.filter((t) => {
      if (filter === "flagged" && t.flags.length === 0) return false;
      if (filter !== "all" && filter !== "flagged" && t.status !== filter) return false;
      if (q) {
        const hay = `${t.key} ${t.title} ${t.assignee_github_login ?? ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [tickets, filter, search]);

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Software Delivery Assurance"
        icon={<LayoutDashboard className="h-5 w-5" aria-hidden />}
        title="Verification Hub"
        subtitle="Independently verify what was actually built against tickets, PRs, and commit evidence — before you approve, pay, or deploy."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      {!reposLoaded && !repoId && (
        <div className="mt-8">
          <StatGridSkeleton count={3} />
        </div>
      )}

      {loading && !summary && repoId && (
        <div className="mt-8">
          <StatGridSkeleton count={3} />
        </div>
      )}

      {summary && !error && (
        <div className="mt-8 space-y-6">
          <FadeIn>
            <div className="grid gap-5 lg:grid-cols-[1.35fr_1fr]">
              <div className="relative overflow-hidden rounded-2xl border border-[#232734] bg-[#111318] p-6 text-white shadow-lg">
                <div className="flex flex-wrap items-center justify-between gap-5">
                  <div className="flex items-center gap-5">
                    <ConfidenceRing score={summary.avg_confidence} size={96} label="Confidence" dark />
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                          Verification Telemetry
                        </span>
                        {summary.last_commit_at && (
                          <span className="font-mono text-[10px] text-slate-400">
                            Last sync {new Date(summary.last_commit_at).toLocaleDateString()}
                          </span>
                        )}
                      </div>
                      <h2 className="mt-2 text-lg font-semibold tracking-tight text-white">
                        {summary.avg_confidence !== null
                          ? summary.avg_confidence >= 75
                            ? "Strong ship-to-claim alignment"
                            : "Review flagged delivery items"
                          : "Awaiting commit reconciliation"}
                      </h2>
                      <p className="mt-1 max-w-sm text-xs leading-relaxed text-slate-400">
                        {summary.ticket_count === 0
                          ? "Track your first ticket or sync Jira/Linear to begin scoring commit evidence."
                          : `${summary.ticket_count} tracked · ${counts.verified} verified (≥75) · ${counts.unscored} unscored.`}
                      </p>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-2">
                    <Link
                      href="/analytics"
                      className="group rounded-xl border border-white/10 bg-white/5 px-3.5 py-2.5 transition-colors hover:border-white/25 hover:bg-white/10"
                    >
                      <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">Commits (30d)</p>
                      <p className="mt-1 font-mono text-xl font-bold tabular-nums text-emerald-400">{summary.commits_30d}</p>
                    </Link>
                    <Link
                      href="/reviewers"
                      className="group rounded-xl border border-white/10 bg-white/5 px-3.5 py-2.5 transition-colors hover:border-white/25 hover:bg-white/10"
                    >
                      <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">Open / Merged PRs</p>
                      <p className="mt-1 font-mono text-xl font-bold tabular-nums text-slate-200">
                        {summary.open_prs} / {summary.merged_prs_30d}
                      </p>
                    </Link>
                    <Link
                      href="/insights"
                      className="group rounded-xl border border-white/10 bg-white/5 px-3.5 py-2.5 transition-colors hover:border-white/25 hover:bg-white/10"
                    >
                      <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">Cycle Time</p>
                      <p className="mt-1 font-mono text-base font-bold tabular-nums text-white">
                        {summary.avg_cycle_time_hours !== null ? `${summary.avg_cycle_time_hours}h` : "—"}
                      </p>
                    </Link>
                    <Link
                      href="/orphan-commits"
                      className="group rounded-xl border border-white/10 bg-white/5 px-3.5 py-2.5 transition-colors hover:border-white/25 hover:bg-white/10"
                    >
                      <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">Orphans · Devs</p>
                      <p className="mt-1 font-mono text-base font-bold tabular-nums text-amber-300">
                        {summary.orphan_commits} · {summary.active_contributors_30d}
                      </p>
                    </Link>
                  </div>
                </div>

                <div className="mt-5 border-t border-white/10 pt-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                    <span className="font-mono uppercase tracking-wider">Ticket lifecycle distribution</span>
                    <div className="flex flex-wrap items-center gap-3">
                      {STATUS_SEGMENTS.map((seg) => (
                        <span key={seg.key} className="inline-flex items-center gap-1.5">
                          <span className={`h-2 w-2 rounded-full ${seg.dotClass}`} aria-hidden />
                          <span>{seg.label}:</span>
                          <span className="font-mono font-semibold text-white">{counts.byStatus[seg.key] ?? 0}</span>
                        </span>
                      ))}
                    </div>
                  </div>
                  <div className="mt-2.5 flex h-2 w-full overflow-hidden rounded-full bg-white/10">
                    {tickets.length > 0 &&
                      STATUS_SEGMENTS.map((seg) => {
                        const pct = ((counts.byStatus[seg.key] ?? 0) / tickets.length) * 100;
                        if (pct <= 0) return null;
                        return (
                          <div
                            key={seg.key}
                            className={`${seg.barClass} h-full transition-all duration-500`}
                            style={{ width: `${pct}%` }}
                          />
                        );
                      })}
                  </div>
                </div>

                {summary.daily_activity && summary.daily_activity.length > 0 && (
                  <div className="mt-4 border-t border-white/10 pt-4">
                    <DeliveryPulseChart days={summary.daily_activity} />
                  </div>
                )}
              </div>

              <Card className="flex flex-col justify-between p-5">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                      Workspace Workflows
                    </p>
                    <Link
                      href="/settings#integrations"
                      className="text-xs font-semibold text-[#014251] hover:underline"
                    >
                      Sync Jira / Linear →
                    </Link>
                  </div>
                  <div className="mt-3 grid grid-cols-2 gap-2.5">
                    {QUICK_LAUNCH.map((item) => {
                      const Icon = item.icon;
                      return (
                        <Link
                          key={item.href}
                          href={item.href}
                          className="group flex flex-col justify-between rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3 transition-all hover:border-[#cde0e4] hover:bg-[#eef5f6]/50"
                        >
                          <div className="flex items-center justify-between">
                            <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-[var(--line)] bg-white text-[#014251]">
                              <Icon className="h-3.5 w-3.5" aria-hidden />
                            </span>
                            <ArrowUpRight className="h-3.5 w-3.5 text-[var(--text-dim)] transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[#014251]" aria-hidden />
                          </div>
                          <div className="mt-2.5">
                            <p className="text-xs font-semibold text-[var(--foreground)]">{item.title}</p>
                            <p className="text-[11px] text-[var(--text-dim)]">{item.desc}</p>
                          </div>
                        </Link>
                      );
                    })}
                  </div>
                </div>
              </Card>
            </div>
          </FadeIn>

          <StaggerGroup className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <StaggerItem>
              <StatCard
                label="PR cycle velocity (30d)"
                value={summary.avg_cycle_time_hours !== null ? `${summary.avg_cycle_time_hours} hrs` : "—"}
                icon={<Clock className="h-4 w-4" aria-hidden />}
                badge={
                  summary.avg_cycle_time_hours !== null ? (
                    <Badge tone={summary.avg_cycle_time_hours <= 4.5 ? "brand" : summary.avg_cycle_time_hours <= 24 ? "success" : "warning"}>
                      {summary.avg_cycle_time_hours <= 4.5 ? "Elite" : summary.avg_cycle_time_hours <= 24 ? "Good" : "Watch"}
                    </Badge>
                  ) : undefined
                }
                hint={`${summary.merged_prs_30d} merged PR(s) · ${summary.open_prs} open`}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                label="Orphan commit rate"
                value={
                  summary.commits_30d > 0
                    ? `${Math.round((summary.orphan_commits / summary.commits_30d) * 100)}%`
                    : `${summary.orphan_commits}`
                }
                icon={<GitCommitVertical className="h-4 w-4" aria-hidden />}
                badge={
                  summary.orphan_commits > 0 ? (
                    <Badge tone="warning">{summary.orphan_commits} unlinked</Badge>
                  ) : (
                    <Badge tone="success">100% linked</Badge>
                  )
                }
                hint={`${summary.commits_30d} commit(s) by ${summary.active_contributors_30d} active dev(s)`}
              />
            </StaggerItem>
            <StaggerItem>
              <StatCard
                label="Open drift flags"
                value={summary.open_flags}
                accent={summary.open_flags > 0}
                icon={<AlertTriangle className="h-4 w-4" aria-hidden />}
                badge={
                  summary.open_flags > 0 ? (
                    <Badge tone="warning">Needs attention</Badge>
                  ) : (
                    <Badge tone="success">Clear</Badge>
                  )
                }
                hint={`${counts.byStatus.done ?? 0} verified done across ${summary.ticket_count} ticket(s)`}
              />
            </StaggerItem>
          </StaggerGroup>
        </div>
      )}

      {reposLoaded && hasNoRepos && !repoId && (
        <FadeIn className="mt-8">
          <Card className="grid gap-6 md:grid-cols-[1.3fr_1fr] md:items-center">
            <div>
              <Badge tone="brand">First-run setup</Badge>
              <h2 className="mt-3 text-xl font-semibold tracking-tight text-[var(--foreground)]">
                Connect a GitHub repository to activate verification
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-[var(--text-muted)]">
                Once the VeriSprint GitHub App is installed on a repo, commits and pull requests stream into your Evidence Ledger automatically.
              </p>
              <div className="mt-5">
                <a
                  href={`${API_BASE_URL}/github/install`}
                  className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-[#014251] px-4 text-sm font-semibold text-white shadow-xs transition-all hover:-translate-y-0.5 hover:bg-[#025b6f]"
                >
                  <GitBranch className="h-4 w-4" aria-hidden />
                  Connect a GitHub repo →
                </a>
              </div>
            </div>
            <ol className="space-y-2.5 rounded-2xl border border-[var(--line)] bg-[#fafbfd] p-4 text-xs">
              <li className="flex items-center gap-2.5 font-medium text-[var(--foreground)]">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#014251] font-mono text-[11px] font-bold text-white">1</span>
                Install GitHub App on target repos
              </li>
              <li className="flex items-center gap-2.5 text-[var(--text-muted)]">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-[var(--line-strong)] bg-white font-mono text-[11px] font-bold">2</span>
                Create or sync Jira / Linear tickets
              </li>
              <li className="flex items-center gap-2.5 text-[var(--text-muted)]">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-[var(--line-strong)] bg-white font-mono text-[11px] font-bold">3</span>
                Inspect confidence scores &amp; drift alerts
              </li>
            </ol>
          </Card>
        </FadeIn>
      )}

      {repoId && (
        <div className="mt-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-1 rounded-xl border border-[var(--line)] bg-white p-1 shadow-2xs">
              {(
                [
                  { id: "all", label: `All (${tickets.length})` },
                  { id: "flagged", label: `Flagged (${counts.flagged})` },
                  { id: "in_progress", label: "In progress" },
                  { id: "in_review", label: "In review" },
                  { id: "done", label: "Done" },
                  { id: "todo", label: "To do" },
                ] as { id: FilterTab; label: string }[]
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setFilter(tab.id)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                    filter === tab.id
                      ? "bg-[#014251] text-white"
                      : "text-[var(--text-muted)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)]"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-dim)]" aria-hidden />
                <Input
                  aria-label="Filter tickets"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search key, title, assignee…"
                  className="w-56 pl-8 text-xs"
                />
              </div>
              {!formOpen && (
                <PrimaryButton onClick={() => setFormOpen(true)} className="text-xs">
                  <Plus className="h-3.5 w-3.5" aria-hidden />
                  New ticket
                </PrimaryButton>
              )}
            </div>
          </div>

          {formOpen && (
            <FadeIn>
              <Card className="border-[#cde0e4] bg-gradient-to-br from-white to-[#f6fafb]">
                <div className="mb-4 flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-[#014251]" aria-hidden />
                  <h2 className="text-sm font-semibold text-[var(--foreground)]">Track a new ticket</h2>
                </div>
                <div className="flex flex-wrap items-end gap-4">
                  <div>
                    <label className="block text-xs font-semibold text-[var(--text-dim)]">Key</label>
                    <Input className="mt-1.5" value={key} onChange={(e) => setKey(e.target.value)} placeholder="ENG-101" />
                  </div>
                  <div className="min-w-[220px] flex-1">
                    <label className="block text-xs font-semibold text-[var(--text-dim)]">Title</label>
                    <Input className="mt-1.5 w-full" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Add OAuth session recovery" />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[var(--text-dim)]">Status</label>
                    <div className="mt-1.5">
                      <Select value={status} onChange={(e) => setStatus(e.target.value as (typeof STATUS_OPTIONS)[number])}>
                        {STATUS_OPTIONS.map((s) => (
                          <option key={s} value={s}>{s.replace("_", " ")}</option>
                        ))}
                      </Select>
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[var(--text-dim)]">Assignee (optional)</label>
                    <Input className="mt-1.5" value={assignee} onChange={(e) => setAssignee(e.target.value)} placeholder="octocat" />
                  </div>
                  <div className="flex items-center gap-2">
                    <PrimaryButton onClick={handleCreate} disabled={!key.trim() || !title.trim() || creating}>
                      {creating ? "Creating…" : "Create ticket"}
                    </PrimaryButton>
                    <SecondaryButton onClick={() => setFormOpen(false)}>Cancel</SecondaryButton>
                  </div>
                </div>
              </Card>
            </FadeIn>
          )}
        </div>
      )}

      <div className="mt-6">
        {loading && <TicketListSkeleton count={3} />}
        {!loading && error && (
          <ErrorState title="Couldn't load dashboard" message={error} onRetry={refresh} />
        )}
        {!loading && !error && tickets.length === 0 && repoId && (
          <FadeIn>
            <EmptyState
              icon={<CheckCircle2 className="h-5 w-5" aria-hidden />}
              title="Ready for your first tracked ticket"
              body="Create a ticket above, connect Jira/Linear in Settings, or push commits referencing a ticket key so the Evidence Ledger begins scoring."
              action={
                !formOpen && (
                  <PrimaryButton onClick={() => setFormOpen(true)} className="text-xs">
                    <Plus className="h-3.5 w-3.5" aria-hidden />
                    Create first ticket
                  </PrimaryButton>
                )
              }
            />
          </FadeIn>
        )}
        {!loading && !error && tickets.length > 0 && filteredTickets.length === 0 && (
          <EmptyState
            title="No tickets match this filter"
            body="Try clearing the search box or switching back to All tickets."
            action={
              <SecondaryButton
                onClick={() => {
                  setFilter("all");
                  setSearch("");
                }}
                className="text-xs"
              >
                Reset filters
              </SecondaryButton>
            }
          />
        )}
        {!loading && !error && filteredTickets.length > 0 && (
          <StaggerGroup className="space-y-4">
            {filteredTickets.map((ticket) => (
              <StaggerItem key={ticket.id}>
                <TicketCard ticket={ticket} onUpdated={handleTicketUpdated} />
              </StaggerItem>
            ))}
          </StaggerGroup>
        )}
      </div>
    </PageContainer>
  );
}
