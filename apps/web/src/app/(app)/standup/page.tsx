"use client";

import { useEffect, useState } from "react";
import { ModuleGate } from "@/components/ModuleGate";
import { CalendarCheck2, Check, Copy, RefreshCw, Sparkles, User } from "lucide-react";
import { api, type StandupUpdate } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { RichText } from "@/components/RichText";
import { TicketListSkeleton } from "@/components/Skeletons";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import { Badge, Card, ConnectRepoPrompt, EmptyState, ErrorState, GhostButton, Input, PageContainer, PageHeader, PrimaryButton, SecondaryButton } from "@/components/ui";

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

function StandupPageContent() {
  const [repoId, setRepoId] = useState<string | null>(null);
  const [githubLogin, setGithubLogin] = useState("");
  const [day, setDay] = useState(today());
  const [standups, setStandups] = useState<StandupUpdate[]>([]);
  const [status, setStatus] = useState<"idle" | "loading" | "generating" | "error">("idle");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  useEffect(() => {
    api
      .me()
      .then((me) => {
        if (me.github_login) setGithubLogin((prev) => prev || me.github_login || "");
      })
      .catch(() => {});
  }, []);

  async function refresh() {
    if (!repoId) return;
    setStatus("loading");
    setErrorMessage(null);
    try {
      setStandups(await api.listStandups(repoId, day));
      setStatus("idle");
    } catch {
      setErrorMessage("Couldn't fetch standups from the API. Check your connection and try again.");
      setStatus("error");
    }
  }

  async function handleGenerate() {
    if (!repoId || !githubLogin) return;
    setStatus("generating");
    setErrorMessage(null);
    try {
      await api.generateStandup(repoId, githubLogin, day);
      await new Promise((resolve) => setTimeout(resolve, 3000));
      setStandups(await api.listStandups(repoId, day));
      setStatus("idle");
    } catch {
      setErrorMessage("Couldn't reach the API to generate a standup.");
      setStatus("error");
    }
  }

  async function copyDraft(item: StandupUpdate) {
    try {
      await navigator.clipboard.writeText(item.draft_text);
      setCopiedId(item.id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      // Clipboard may be unavailable in restricted contexts
    }
  }

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Async Rituals"
        icon={<CalendarCheck2 className="h-5 w-5" aria-hidden />}
        title="Auto-drafted Standups"
        subtitle="Daily summaries drafted straight from analyzed commits and PR merges — ready to paste into Slack with zero manual writeup."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      <Card className="mt-8">
        <div className="flex flex-wrap items-end gap-4">
          <div className="min-w-[180px] flex-1">
            <label className="block text-xs font-semibold text-[var(--text-dim)]">GitHub username</label>
            <div className="relative mt-1.5">
              <User className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-dim)]" aria-hidden />
              <Input
                className="w-full pl-8"
                value={githubLogin}
                onChange={(e) => setGithubLogin(e.target.value)}
                placeholder="octocat"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-[var(--text-dim)]">Date</label>
            <Input aria-label="Date" type="date" className="mt-1.5" value={day} onChange={(e) => setDay(e.target.value)} />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <PrimaryButton onClick={handleGenerate} disabled={!repoId || !githubLogin || status === "generating"}>
              <Sparkles className="h-4 w-4" aria-hidden />
              {status === "generating" ? "Generating…" : "Generate standup"}
            </PrimaryButton>
            <SecondaryButton disabled={!repoId || status === "loading" || status === "generating"} onClick={refresh}>
              <RefreshCw className="h-4 w-4" aria-hidden />
              {status === "loading" ? "Refreshing…" : "Refresh"}
            </SecondaryButton>
          </div>
        </div>
      </Card>

      {status === "error" && (
        <div className="mt-6">
          <ErrorState
            title="Standup request failed"
            message={errorMessage ?? "Couldn't reach the API to generate a standup."}
            onRetry={githubLogin ? handleGenerate : refresh}
          />
        </div>
      )}

      <div className="mt-8 space-y-4">
        {!repoId && status === "idle" && <ConnectRepoPrompt context="auto-drafted daily standups" />}
        {(status === "loading" || status === "generating") && <TicketListSkeleton count={2} />}
        {repoId && status === "idle" && standups.length === 0 && (
          <EmptyState
            icon={<CalendarCheck2 className="h-5 w-5" aria-hidden />}
            title="No standup drafted yet"
            body="Generate one above from today's commit trail, or no commits landed on this date."
          />
        )}
        {standups.length > 0 && (
          <StaggerGroup className="space-y-4">
            {standups.map((s) => (
              <StaggerItem key={s.id}>
                <Card interactive>
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--line)] pb-3">
                    <div className="flex items-center gap-2">
                      <Badge tone="brand">Commit-backed draft</Badge>
                      <span className="font-mono text-xs text-[var(--text-dim)]">{day}</span>
                    </div>
                    <GhostButton onClick={() => copyDraft(s)}>
                      {copiedId === s.id ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-emerald-600" aria-hidden />
                          <span>Copied</span>
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" aria-hidden />
                          <span>Copy text</span>
                        </>
                      )}
                    </GhostButton>
                  </div>
                  <RichText text={s.draft_text} className="text-sm text-[var(--foreground)]" />
                </Card>
              </StaggerItem>
            ))}
          </StaggerGroup>
        )}
      </div>
    </PageContainer>
  );
}

export default function StandupPage() {
  return (
    <ModuleGate href="/standup" feature="Standups">
      <StandupPageContent />
    </ModuleGate>
  );
}
