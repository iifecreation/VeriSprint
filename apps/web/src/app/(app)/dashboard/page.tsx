"use client";

import { useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  FileCheck2,
  GitBranch,
  LayoutDashboard,
  Plus,
  Search,
  Sparkles,
} from "lucide-react";
import { api, API_BASE_URL, type DeliveryOverview, type Onboarding, type Ticket } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { DeliveryOverviewPanel } from "@/components/DeliveryOverview";
import { TicketCard } from "@/components/TicketCard";
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  Input,
  PageContainer,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  Select,
} from "@/components/ui";
import { FadeIn, StaggerGroup, StaggerItem } from "@/components/Reveal";
import { StatGridSkeleton, TicketListSkeleton } from "@/components/Skeletons";

const STATUS_OPTIONS = ["todo", "in_progress", "in_review", "done"] as const;
type FilterTab = "all" | "flagged" | (typeof STATUS_OPTIONS)[number];

/**
 * Workspace overview — delivery risk and verification (VeriSprint 2.0 §2).
 * Built from stored verdicts only; person-level productivity signals
 * (cycle-time bands, contributor counts, commit velocity) were removed.
 */
export default function DashboardPage() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [hasNoRepos, setHasNoRepos] = useState(false);
  const [overview, setOverview] = useState<DeliveryOverview | null>(null);
  const [setup, setSetup] = useState<Onboarding | null>(null);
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

  // Deep links from the risk list: ?ticket=KEY or ?filter=flagged
  function applyClaimParams(params: URLSearchParams) {
    const ticketKey = params.get("ticket");
    setSearch(ticketKey ?? "");
    setFilter(params.get("filter") === "flagged" ? "flagged" : "all");
    document.getElementById("tracked-claims")?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.has("ticket") || params.has("filter")) queueMicrotask(() => applyClaimParams(params));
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
      const [overviewData, ticketData] = await Promise.all([api.deliveryOverview(repoId), api.listTickets(repoId)]);
      setOverview(overviewData);
      setTickets(ticketData);
    } catch {
      setError("Couldn't reach the API to load the overview. Check your network connection or try again.");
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

  useEffect(() => {
    // Setup progress is a nudge, not a blocker: if it can't load, the Overview still works.
    api.getOnboarding().then(setSetup).catch(() => setSetup(null));
  }, []);

  const counts = useMemo(() => ({ flagged: tickets.filter((t) => t.flags.length > 0).length }), [tickets]);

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
        title="Overview"
        subtitle="What's at risk in this repository, and how much of what was claimed the evidence actually supports."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <RepoPicker selectedRepoId={repoId} onChange={setRepoId} />
            <PrimaryButton href="/assurance" className="text-xs">
              <FileCheck2 className="h-3.5 w-3.5" aria-hidden />
              Run verification
            </PrimaryButton>
          </div>
        }
      />

      {setup && !setup.complete && (
        <Card className="mt-6 flex flex-wrap items-center justify-between gap-3 !p-4">
          <p className="text-sm text-[var(--text-muted)]">
            <span className="font-semibold text-[var(--foreground)]">Finish setup</span> · {setup.completed} of {setup.total} steps
            done. Next: {setup.steps.find((s) => s.status !== "done")?.label}.
          </p>
          <PrimaryButton href="/onboarding" className="text-xs">
            Continue setup
          </PrimaryButton>
        </Card>
      )}

      {((!reposLoaded && !repoId) || (loading && !overview && repoId)) && (
        <div className="mt-6">
          <StatGridSkeleton count={3} />
        </div>
      )}

      {overview && !error && repoId && (
        <FadeIn className="mt-6">
          <DeliveryOverviewPanel overview={overview} onSamePageLink={applyClaimParams} />
        </FadeIn>
      )}

      {repoId && (
        <h2 id="tracked-claims" className="mt-8 scroll-mt-24 text-sm font-semibold text-[var(--foreground)]">Tracked claims</h2>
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
                    <Input aria-label="Key" className="mt-1.5" value={key} onChange={(e) => setKey(e.target.value)} placeholder="ENG-101" />
                  </div>
                  <div className="min-w-[220px] flex-1">
                    <label className="block text-xs font-semibold text-[var(--text-dim)]">Title</label>
                    <Input aria-label="Title" className="mt-1.5 w-full" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Add OAuth session recovery" />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[var(--text-dim)]">Status</label>
                    <div className="mt-1.5">
                      <Select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value as (typeof STATUS_OPTIONS)[number])}>
                        {STATUS_OPTIONS.map((s) => (
                          <option key={s} value={s}>{s.replace("_", " ")}</option>
                        ))}
                      </Select>
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[var(--text-dim)]">Assignee (optional)</label>
                    <Input aria-label="Assignee (optional)" className="mt-1.5" value={assignee} onChange={(e) => setAssignee(e.target.value)} placeholder="octocat" />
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
