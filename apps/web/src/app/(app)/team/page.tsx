"use client";

import { useCallback, useEffect, useState } from "react";
import { BookOpenCheck, HeartHandshake, Send, Users } from "lucide-react";
import { api, type PulseSurvey, type WorkingAgreement } from "@/lib/api";
import { useAccessTokenClaims, isWorkspaceAdminRole } from "@/lib/auth";
import { PanelGridSkeleton, TicketListSkeleton } from "@/components/Skeletons";
import { RichText } from "@/components/RichText";
import { StaggerGroup, StaggerItem } from "@/components/Reveal";
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  FeatureDisabledState,
  Input,
  MetricBar,
  PageContainer,
  PageHeader,
  PrimaryButton,
  SecondaryButton,
  Select,
} from "@/components/ui";

const FLAG_KEY = "pulse_surveys";

/**
 * Team: Pulse Surveys (anonymous, single-question sentiment checks) and
 * Working Agreements (team-authored, versioned).
 */
export default function TeamPage() {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [flagError, setFlagError] = useState<string | null>(null);
  const claims = useAccessTokenClaims();
  const workspaceId = claims?.workspace_id ?? null;
  const role = claims?.role ?? null;
  const canManage = isWorkspaceAdminRole(role) || role === "manager";

  const loadFlags = useCallback(() => {
    setFlagError(null);
    api
      .resolvedFeatureFlags([FLAG_KEY])
      .then((r) => setEnabled(r.flags[FLAG_KEY] ?? false))
      .catch(() => setFlagError("Couldn't check workspace feature flags."));
  }, []);

  useEffect(() => {
    queueMicrotask(loadFlags);
  }, [loadFlags]);

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Team Health & Norms"
        icon={<Users className="h-5 w-5" aria-hidden />}
        title="Team"
        subtitle="Anonymous pulse sentiment checks and team-authored working agreements."
      />

      {enabled === null && !flagError && (
        <div className="mt-8">
          <PanelGridSkeleton count={2} />
        </div>
      )}

      {flagError && (
        <div className="mt-8">
          <ErrorState title="Couldn't load Team settings" message={flagError} onRetry={loadFlags} />
        </div>
      )}

      {enabled === false && (
        <div className="mt-8">
          <FeatureDisabledState feature="Pulse Surveys & Working Agreements" />
        </div>
      )}

      {enabled && workspaceId && (
        <div className="mt-8 space-y-10">
          <PulseSurveysSection workspaceId={workspaceId} canManage={canManage} />
          <WorkingAgreementsSection workspaceId={workspaceId} canManage={canManage} />
        </div>
      )}

      {enabled && !workspaceId && (
        <p className="mt-8 text-sm text-[var(--text-dim)]">Sign in to a workspace to view this page.</p>
      )}
    </PageContainer>
  );
}

function PulseSurveysSection({ workspaceId, canManage }: { workspaceId: string; canManage: boolean }) {
  const [surveys, setSurveys] = useState<PulseSurvey[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [respondScore, setRespondScore] = useState<Record<string, number>>({});
  const [responded, setResponded] = useState<Record<string, boolean>>({});
  const [status, setStatus] = useState<"idle" | "error">("idle");
  const [createError, setCreateError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      setSurveys(await api.listPulseSurveys(workspaceId));
    } catch {
      setLoadError("Couldn't load pulse surveys from the API.");
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    queueMicrotask(() => {
      refresh();
    });
  }, [refresh]);

  async function handleCreate() {
    if (!question.trim()) return;
    setCreateError(null);
    try {
      await api.createPulseSurvey({ question: question.trim() });
      setQuestion("");
      await refresh();
    } catch {
      setCreateError("Couldn't create pulse survey.");
    }
  }

  async function handleRespond(surveyId: string) {
    const score = respondScore[surveyId] ?? 3;
    try {
      await api.respondToPulseSurvey(surveyId, score);
      setResponded((r) => ({ ...r, [surveyId]: true }));
      await refresh();
      setStatus("idle");
    } catch {
      setStatus("error");
    }
  }

  return (
    <section>
      <div className="flex items-center gap-2">
        <HeartHandshake className="h-4 w-4 text-[#014251]" aria-hidden />
        <h2 className="text-lg font-semibold text-[var(--foreground)]">Pulse surveys</h2>
      </div>
      <p className="mt-1 text-sm text-[var(--text-muted)]">
        Responses are strictly anonymous — no user identity is ever recorded on responses or audit logs.
      </p>

      {canManage && (
        <Card className="mt-4 flex flex-wrap items-end gap-3">
          <div className="min-w-[280px] flex-1">
            <label className="block text-xs font-semibold text-[var(--text-dim)]">New pulse question</label>
            <Input aria-label="New pulse question" className="mt-1.5 w-full" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="How sustainable does this sprint's pace feel?" />
          </div>
          <PrimaryButton onClick={handleCreate} disabled={!question.trim()}>
            <Send className="h-3.5 w-3.5" aria-hidden />
            Send survey
          </PrimaryButton>
        </Card>
      )}

      {createError && (
        <div className="mt-3">
          <ErrorState title="Create survey failed" message={createError} />
        </div>
      )}

      {status === "error" && (
        <div className="mt-3">
          <ErrorState title="Response failed" message="Couldn't submit your response." />
        </div>
      )}

      <div className="mt-4 space-y-3">
        {loading && <TicketListSkeleton count={2} />}
        {!loading && loadError && <ErrorState title="Couldn't load pulse surveys" message={loadError} onRetry={refresh} />}
        {!loading && !loadError && surveys.length === 0 && (
          <EmptyState title="No pulse surveys yet" body={canManage ? "Send one above." : "A manager or admin hasn't sent one yet."} />
        )}
        {!loading && !loadError && surveys.length > 0 && (
          <StaggerGroup className="space-y-3">
            {surveys.map((s) => (
              <StaggerItem key={s.id}>
                <Card interactive>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <p className="font-semibold text-[var(--foreground)]">{s.question}</p>
                    <Badge tone="brand">{s.response_count} response(s)</Badge>
                  </div>
                  {s.average_score !== null && (
                    <div className="mt-3 max-w-xs space-y-1">
                      <div className="flex justify-between text-xs text-[var(--text-muted)]">
                        <span>Average rating</span>
                        <span className="font-mono font-semibold text-[var(--foreground)]">{s.average_score}/5</span>
                      </div>
                      <MetricBar value={s.average_score} max={5} tone="brand" />
                    </div>
                  )}
                  {s.closes_at && (
                    <p className="mt-2 text-xs text-[var(--text-dim)]">Closes {new Date(s.closes_at).toLocaleDateString()}</p>
                  )}
                  {!responded[s.id] && (
                    <div className="mt-4 flex items-center gap-2.5">
                      <Select
                        aria-label={`Score for ${s.question}`}
                        value={respondScore[s.id] ?? 3}
                        onChange={(e) => setRespondScore((r) => ({ ...r, [s.id]: Number(e.target.value) }))}
                      >
                        {[1, 2, 3, 4, 5].map((n) => (
                          <option key={n} value={n}>{n} / 5</option>
                        ))}
                      </Select>
                      <SecondaryButton onClick={() => handleRespond(s.id)} className="px-4 py-2 text-xs">
                        Respond anonymously
                      </SecondaryButton>
                    </div>
                  )}
                  {responded[s.id] && (
                    <p className="mt-3 text-xs font-medium text-emerald-600">Thanks — your response was recorded anonymously.</p>
                  )}
                </Card>
              </StaggerItem>
            ))}
          </StaggerGroup>
        )}
      </div>
    </section>
  );
}

function WorkingAgreementsSection({ workspaceId, canManage }: { workspaceId: string; canManage: boolean }) {
  const [agreements, setAgreements] = useState<WorkingAgreement[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [editingTitle, setEditingTitle] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setAgreements(await api.listWorkingAgreements(workspaceId));
    } catch {
      setError("Couldn't load working agreements from the API.");
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    queueMicrotask(() => {
      refresh();
    });
  }, [refresh]);

  async function handleSave() {
    if (!title.trim() || !body.trim()) return;
    setSaveError(null);
    try {
      await api.upsertWorkingAgreement(title.trim(), { body_markdown: body.trim() });
      setTitle("");
      setBody("");
      setEditingTitle(null);
      await refresh();
    } catch {
      setSaveError("Couldn't save working agreement.");
    }
  }

  function startEdit(a: WorkingAgreement) {
    setTitle(a.title);
    setBody(a.body_markdown);
    setEditingTitle(a.title);
  }

  return (
    <section>
      <div className="flex items-center gap-2">
        <BookOpenCheck className="h-4 w-4 text-[#014251]" aria-hidden />
        <h2 className="text-lg font-semibold text-[var(--foreground)]">Working agreements</h2>
      </div>
      <p className="mt-1 text-sm text-[var(--text-muted)]">Real team norms authored and versioned by your team.</p>

      {canManage && (
        <Card className="mt-4 space-y-3">
          <div>
            <label className="block text-xs font-semibold text-[var(--text-dim)]">Title</label>
            <Input aria-label="Title" className="mt-1.5 w-full" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Code review SLA" disabled={editingTitle !== null} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[var(--text-dim)]">Agreement text (Markdown)</label>
            <textarea aria-label="Agreement text (Markdown)"
              className="mt-1.5 w-full rounded-xl border border-[var(--line-strong)] bg-[var(--surface)] px-3.5 py-2 text-sm text-[var(--foreground)] focus:border-[var(--accent-neon-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-neon)]/25"
              rows={4}
              value={body}
              onChange={(e) => setBody(e.target.value)}
            />
          </div>
          <div className="flex items-center gap-3">
            <PrimaryButton onClick={handleSave} disabled={!title.trim() || !body.trim()}>
              {editingTitle ? "Save changes" : "Add agreement"}
            </PrimaryButton>
            {editingTitle && (
              <SecondaryButton onClick={() => { setTitle(""); setBody(""); setEditingTitle(null); }}>
                Cancel
              </SecondaryButton>
            )}
          </div>
        </Card>
      )}

      <div className="mt-4 space-y-3">
        {saveError && <ErrorState title="Save failed" message={saveError} />}
        {loading && <TicketListSkeleton count={2} />}
        {!loading && error && <ErrorState title="Couldn't load agreements" message={error} onRetry={refresh} />}
        {!loading && !error && agreements.length === 0 && (
          <EmptyState title="No working agreements yet" body={canManage ? "Add one above." : "A manager or admin hasn't written one yet."} />
        )}
        {!loading && !error && agreements.length > 0 && (
          <StaggerGroup className="space-y-3">
            {agreements.map((a) => (
              <StaggerItem key={a.id}>
                <Card interactive>
                  <div className="flex items-start justify-between gap-3">
                    <h3 className="font-semibold text-[var(--foreground)]">{a.title}</h3>
                    {canManage && <SecondaryButton className="px-3 py-1 text-xs" onClick={() => startEdit(a)}>Edit</SecondaryButton>}
                  </div>
                  <RichText text={a.body_markdown} className="mt-2 text-sm text-[var(--text-muted)]" />
                  <p className="mt-2 font-mono text-xs text-[var(--text-dim)]">Updated {new Date(a.updated_at).toLocaleDateString()}</p>
                </Card>
              </StaggerItem>
            ))}
          </StaggerGroup>
        )}
      </div>
    </section>
  );
}
