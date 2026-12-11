"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, FileText, Pencil, Trash2 } from "lucide-react";
import {
  api,
  apiErrorDetail,
  type BaselineConfirmResult,
  type BaselineRequirement,
  type RequirementBaseline,
  type RequirementBaselineSummary,
} from "@/lib/api";
import { Badge, Card, Input, PrimaryButton, SecondaryButton } from "@/components/ui";

const STATUS_TONE = { draft: "warning", confirmed: "success", superseded: "default" } as const;

type Props = {
  projectId: string;
  baselines: RequirementBaselineSummary[];
  canConfirm: boolean;
  readOnly: boolean;
  onChanged: () => void | Promise<void>;
};

/** Requirement baselines (VS-02, A01): upload a source, review the extracted
 * candidates against their exact excerpts, resolve ambiguity, then confirm. */
export function BaselineReview({ projectId, baselines, canConfirm, readOnly, onChanged }: Props) {
  const draftSummary = baselines.find((b) => b.status === "draft") ?? null;
  const [draft, setDraft] = useState<RequirementBaseline | null>(null);
  const [accepted, setAccepted] = useState<Record<string, boolean>>({});
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [editCriteria, setEditCriteria] = useState("");
  const [uploadOpen, setUploadOpen] = useState(false);
  const [sourceText, setSourceText] = useState("");
  const [sourceName, setSourceName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<BaselineConfirmResult | null>(null);

  const loadDraft = useCallback(async (id: string) => {
    try {
      setDraft(await api.getBaseline(id));
    } catch (e) {
      setError(apiErrorDetail(e, "Couldn't load the draft baseline."));
    }
  }, []);

  useEffect(() => {
    if (!draftSummary) {
      queueMicrotask(() => setDraft(null));
      return;
    }
    queueMicrotask(() => loadDraft(draftSummary.id));
  }, [draftSummary?.id, draftSummary?.lock_version, loadDraft]); // eslint-disable-line react-hooks/exhaustive-deps

  async function run(action: () => Promise<void>, fallback: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(apiErrorDetail(e, fallback));
    } finally {
      setBusy(false);
    }
  }

  function startEdit(r: BaselineRequirement) {
    setEditingKey(r.key);
    setEditTitle(r.title);
    setEditDesc(r.description);
    setEditCriteria(r.acceptance_criteria.join("\n"));
  }

  const saveEdit = (key: string) =>
    run(async () => {
      if (!draft) return;
      const criteria = editCriteria.split("\n").map((c) => c.trim()).filter(Boolean);
      setDraft(await api.updateBaselineRequirement(draft.id, key, draft.lock_version, {
        title: editTitle.trim(), description: editDesc.trim(), acceptance_criteria: criteria,
      }));
      setEditingKey(null);
    }, "Couldn't save the change.");

  const remove = (key: string) =>
    run(async () => {
      if (!draft) return;
      setDraft(await api.removeBaselineRequirement(draft.id, key, draft.lock_version));
    }, "Couldn't remove the requirement.");

  const upload = () =>
    run(async () => {
      await api.createBaseline(projectId, sourceText, sourceName.trim() || null);
      setSourceText("");
      setSourceName("");
      setUploadOpen(false);
      setResult(null);
      await onChanged();
    }, "Couldn't read requirements from that source.");

  const ambiguous = draft?.requirements.filter((r) => r.ambiguities.length > 0) ?? [];
  const unresolved = ambiguous.filter((r) => !accepted[r.key]);

  const confirm = () =>
    run(async () => {
      if (!draft) return;
      const res = await api.confirmBaseline(draft.id, draft.lock_version, ambiguous.map((r) => r.key));
      setResult(res);
      setAccepted({});
      await onChanged();
    }, "Couldn't confirm the baseline.");

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-[var(--ink)]">Requirements baseline</h3>
          <p className="mt-0.5 text-xs text-[var(--muted)]">
            Requirements count only after a reviewer confirms a version. Each version keeps its exact source.
          </p>
        </div>
        {!readOnly && (
          <SecondaryButton onClick={() => setUploadOpen((o) => !o)} disabled={busy}>
            <FileText className="h-4 w-4" aria-hidden /> {uploadOpen ? "Cancel" : "New version"}
          </SecondaryButton>
        )}
      </div>

      {error && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
          {error}
        </p>
      )}

      {uploadOpen && (
        <div className="space-y-2 rounded-xl border border-[var(--line)] bg-[#fafbfd] p-3">
          <Input placeholder="Source name (e.g. prd-v3.md)" value={sourceName}
                 onChange={(e) => setSourceName(e.target.value)} aria-label="Source name" />
          <textarea
            aria-label="Requirements source"
            className="h-40 w-full rounded-xl border border-[var(--line)] bg-white p-3 font-mono text-xs"
            placeholder={"Paste the requirements (Markdown or plain text).\n- Feature: what it does\n  - How to tell it's done"}
            value={sourceText}
            onChange={(e) => setSourceText(e.target.value)}
          />
          <PrimaryButton onClick={upload} disabled={busy || !sourceText.trim()}>Extract draft</PrimaryButton>
        </div>
      )}

      {result && (
        <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
          Version {result.baseline.version} confirmed: {result.added.length} added, {result.changed.length} changed
          {result.changed.length > 0 && " (earlier results for these no longer apply)"}, {result.unchanged.length} unchanged,{" "}
          {result.retired.length} retired.
        </p>
      )}

      {draft && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--muted)]">
            <Badge tone="warning">Draft v{draft.version}</Badge>
            <span>{draft.source_name ?? draft.source_kind}</span>
            <span className="font-mono" title={draft.source_sha256}>sha256 {draft.source_sha256.slice(0, 12)}</span>
            <span>{draft.requirements.length} requirements</span>
          </div>

          <ul className="space-y-2.5">
            {draft.requirements.map((r) => (
              <li key={r.key} className="rounded-xl border border-[var(--line)] bg-white p-3 text-sm">
                {editingKey === r.key ? (
                  <div className="space-y-2">
                    <Input aria-label="Title" value={editTitle} onChange={(e) => setEditTitle(e.target.value)} />
                    <textarea aria-label="Description" className="h-16 w-full rounded-xl border border-[var(--line)] p-2 text-xs"
                              value={editDesc} onChange={(e) => setEditDesc(e.target.value)} />
                    <textarea aria-label="Acceptance criteria, one per line"
                              className="h-20 w-full rounded-xl border border-[var(--line)] p-2 text-xs"
                              placeholder="One acceptance criterion per line"
                              value={editCriteria} onChange={(e) => setEditCriteria(e.target.value)} />
                    <div className="flex gap-2">
                      <PrimaryButton onClick={() => saveEdit(r.key)} disabled={busy || editTitle.trim().length < 2}>Save</PrimaryButton>
                      <SecondaryButton onClick={() => setEditingKey(null)}>Cancel</SecondaryButton>
                    </div>
                  </div>
                ) : (
                  <>
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <span className="font-mono text-xs text-[var(--muted)]">{r.key}</span>{" "}
                        <span className="font-semibold text-[var(--ink)]">{r.title}</span>
                        {r.source_ref && <span className="ml-2 text-xs text-[var(--muted)]">{r.source_ref}</span>}
                        {r.carried_over ? (
                          <span className="ml-2"><Badge>Unchanged, already live</Badge></span>
                        ) : draft.source_kind === "tickets" ? (
                          <span className="ml-2"><Badge tone="brand">New from ticket</Badge></span>
                        ) : null}
                      </div>
                      {!readOnly && (
                        <div className="flex gap-1">
                          <button type="button" aria-label={`Edit ${r.key}`} onClick={() => startEdit(r)}
                                  className="rounded-md p-1 text-[var(--muted)] hover:bg-[#f2f4f8]" disabled={busy}>
                            <Pencil className="h-3.5 w-3.5" aria-hidden />
                          </button>
                          <button type="button" aria-label={`Remove ${r.key}`} onClick={() => remove(r.key)}
                                  className="rounded-md p-1 text-[var(--muted)] hover:bg-[#f2f4f8]" disabled={busy}>
                            <Trash2 className="h-3.5 w-3.5" aria-hidden />
                          </button>
                        </div>
                      )}
                    </div>
                    {r.acceptance_criteria.length > 0 && (
                      <ul className="mt-2 list-disc space-y-0.5 pl-5 text-xs text-[var(--ink)]">
                        {r.acceptance_criteria.map((c, i) => <li key={i}>{c}</li>)}
                      </ul>
                    )}
                    {r.source_excerpt && (
                      <details className="mt-2 text-xs">
                        <summary className="cursor-pointer text-[var(--muted)]">Source excerpt</summary>
                        <pre className="mt-1 whitespace-pre-wrap rounded-lg bg-[#fafbfd] p-2 font-mono">{r.source_excerpt}</pre>
                      </details>
                    )}
                    {r.ambiguities.length > 0 && (
                      <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900">
                        <ul className="space-y-0.5">
                          {r.ambiguities.map((a, i) => (
                            <li key={i} className="flex gap-1.5">
                              <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" aria-hidden /> {a}
                            </li>
                          ))}
                        </ul>
                        {canConfirm && (
                          <label className="mt-1.5 flex items-center gap-1.5 font-medium">
                            <input type="checkbox" checked={!!accepted[r.key]}
                                   onChange={(e) => setAccepted((s) => ({ ...s, [r.key]: e.target.checked }))} />
                            Accept {r.key} as written
                          </label>
                        )}
                      </div>
                    )}
                  </>
                )}
              </li>
            ))}
          </ul>

          {canConfirm ? (
            <div className="flex flex-wrap items-center gap-3">
              <PrimaryButton onClick={confirm} disabled={busy || unresolved.length > 0 || editingKey !== null}>
                Confirm version {draft.version}
              </PrimaryButton>
              {unresolved.length > 0 && (
                <span className="text-xs text-[var(--muted)]">
                  {unresolved.length} flagged requirement{unresolved.length === 1 ? " still needs" : "s still need"} an edit or
                  acceptance.
                </span>
              )}
            </div>
          ) : (
            <p className="text-xs text-[var(--muted)]">A reviewer or workspace admin must confirm this version.</p>
          )}
        </div>
      )}

      {baselines.length > 0 && (
        <div>
          <p className="mb-1 text-xs font-semibold text-[var(--muted)]">Versions</p>
          <ul className="space-y-1 text-xs">
            {baselines.map((b) => (
              <li key={b.id} className="flex flex-wrap items-center gap-2">
                <span className="font-mono">v{b.version}</span>
                <Badge tone={STATUS_TONE[b.status]}>{b.status}</Badge>
                <span>{b.requirement_count} requirements</span>
                <span className="text-[var(--muted)]">{b.source_name ?? b.source_kind}</span>
                <span className="font-mono text-[var(--muted)]" title={b.source_sha256}>{b.source_sha256.slice(0, 12)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {baselines.length === 0 && !uploadOpen && (
        <p className="text-xs text-[var(--muted)]">No baseline yet. Add a requirements source to start one.</p>
      )}
    </Card>
  );
}
