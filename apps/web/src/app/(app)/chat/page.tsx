"use client";

import { useState } from "react";
import { ArrowUpRight, Bot, CircleSlash, GitCommitHorizontal, MessageSquareText, Send, Sparkles, User } from "lucide-react";
import { api, apiErrorDetail, type ChatCitation, type RepoChatAnswer } from "@/lib/api";
import { useAccessTokenClaims } from "@/lib/auth";
import { RepoPicker } from "@/components/RepoPicker";
import { RichText } from "@/components/RichText";
import { SkeletonBox } from "@/components/Skeletons";
import { FadeIn } from "@/components/Reveal";
import { Badge, Card, ErrorState, Input, PageContainer, PageHeader, PrimaryButton } from "@/components/ui";

type Exchange = { question: string } & RepoChatAnswer;

// Questions the Evidence Ledger can actually answer (commits, PRs, tickets, files).
const SUGGESTED_PROMPTS = [
  "What shipped this week?",
  "Which commits touched authentication?",
  "What changed in the last month?",
  "Which files changed for the most recent tickets?",
];

function citationSource(c: ChatCitation): string {
  const path = c.file_path ? `${c.file_path}${c.line_range ? `:${c.line_range}` : ""}` : null;
  return [c.ticket_key, path, c.ref].filter(Boolean).join(" · ") || c.kind;
}

/** Repo chat (VS-08): answers cite the Evidence Ledger, or the question isn't answered. */
export default function ChatPage() {
  const readOnly = useAccessTokenClaims()?.role === "viewer";
  const [repoId, setRepoId] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submitQuestion(text: string) {
    const q = text.trim();
    if (!repoId || !q) return;
    setLoading(true);
    setError(null);
    try {
      const result = await api.repoChat(repoId, q);
      setExchanges((prev) => [...prev, { question: q, ...result }]);
      setQuestion("");
    } catch (e) {
      setError(apiErrorDetail(e, "Couldn't get an answer right now. Try again in a moment."));
    } finally {
      setLoading(false);
    }
  }

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Codebase Q&A"
        icon={<MessageSquareText className="h-5 w-5" aria-hidden />}
        title="Ask Your Codebase"
        subtitle="Ask about indexed commits, pull requests and tickets. Answers cite the evidence they rest on; when the evidence doesn't answer the question, you're told so instead."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      <Card className="mt-8 flex min-h-[440px] flex-col justify-between p-0 overflow-hidden">
        <div className="flex-1 space-y-5 p-6">
          {exchanges.length === 0 && !loading && (
            <div className="py-6 text-center">
              <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl border border-[#cde0e4] bg-[#eef5f6] text-[#014251]">
                <Sparkles className="h-5 w-5" aria-hidden />
              </div>
              <h2 className="text-base font-semibold text-[var(--foreground)]">Ask about this repository&apos;s history</h2>
              <p className="mx-auto mt-1 max-w-md text-sm text-[var(--text-muted)]">
                {readOnly
                  ? "Viewer accounts are read-only, so they can't ask questions. Ask a workspace admin for a different role."
                  : "Pick a starter question or ask your own about what merged and what changed."}
              </p>
              <div className="mx-auto mt-6 grid max-w-2xl gap-2.5 sm:grid-cols-2">
                {SUGGESTED_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    disabled={!repoId || loading || readOnly}
                    onClick={() => {
                      setQuestion(prompt);
                      submitQuestion(prompt);
                    }}
                    className="flex items-center justify-between gap-2 rounded-xl border border-[var(--line)] bg-[#fafbfd] px-3.5 py-2.5 text-left text-xs font-medium text-[var(--foreground)] transition-all hover:border-[#cde0e4] hover:bg-[#eef5f6]/50 disabled:opacity-50 cursor-pointer"
                  >
                    <span>{prompt}</span>
                    <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-[#014251]" aria-hidden />
                  </button>
                ))}
              </div>
            </div>
          )}

          {exchanges.map((ex, i) => (
            <FadeIn key={i} className="space-y-3">
              <div className="flex items-start justify-end gap-2.5">
                <div className="max-w-lg rounded-2xl rounded-tr-sm bg-[#014251] px-4 py-2.5 text-sm text-white shadow-xs">
                  {ex.question}
                </div>
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[var(--line)] bg-white text-[var(--foreground)]">
                  <User className="h-4 w-4" aria-hidden />
                </span>
              </div>

              <div className="flex items-start gap-2.5">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[#cde0e4] bg-[#eef5f6] text-[#014251]">
                  <Bot className="h-4 w-4" aria-hidden />
                </span>
                <div className="max-w-2xl flex-1 rounded-2xl rounded-tl-sm border border-[var(--line)] bg-[#fafbfd] px-4 py-3.5 text-sm text-[var(--foreground)]">
                  {ex.abstained ? (
                    <div className="flex items-start gap-2 text-[var(--text-muted)]">
                      <CircleSlash className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
                      <div>
                        <Badge>Not answered</Badge>
                        <p className="mt-1.5 leading-relaxed">{ex.answer}</p>
                      </div>
                    </div>
                  ) : (
                    <RichText text={ex.answer} />
                  )}
                  {ex.citations.length > 0 && (
                    <div className="mt-3.5 border-t border-[var(--line)] pt-3">
                      <p className="mb-2 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                        Sources ({ex.citations.length})
                      </p>
                      <ol className="space-y-1.5" aria-label="Sources">
                        {ex.citations.map((c) => (
                          <li
                            key={c.evidence_id}
                            className="flex items-start gap-2 rounded-lg border border-[var(--line)] bg-white px-2.5 py-1.5 text-xs text-[var(--text-muted)]"
                          >
                            <GitCommitHorizontal className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#014251]" aria-hidden />
                            <span className="font-mono text-[11px] font-semibold text-[#014251]">[{c.n}]</span>
                            <span className="leading-snug">
                              <span className="font-mono text-[11px] text-[var(--foreground)]">{citationSource(c)}</span>
                              <span className="block">{c.description}</span>
                            </span>
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}
                </div>
              </div>
            </FadeIn>
          ))}

          {loading && (
            <FadeIn>
              <div className="flex items-start gap-2.5">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[#cde0e4] bg-[#eef5f6] text-[#014251]">
                  <Bot className="h-4 w-4" aria-hidden />
                </span>
                <div className="w-full max-w-lg space-y-2.5 rounded-2xl border border-[var(--line)] bg-[#fafbfd] px-4 py-3.5" aria-busy="true">
                  <Badge tone="brand">Searching commit and PR evidence…</Badge>
                  <SkeletonBox className="h-3.5 w-11/12" />
                  <SkeletonBox className="h-3.5 w-4/5" />
                  <SkeletonBox className="h-3 w-1/2" />
                </div>
              </div>
            </FadeIn>
          )}
        </div>

        {error && (
          <div className="px-6 pb-4">
            <ErrorState title="Chat request failed" message={error} onRetry={() => submitQuestion(question)} />
          </div>
        )}

        <div className="border-t border-[var(--line)] bg-[#fafbfd] p-4">
          <div className="flex gap-2.5">
            <Input
              className="flex-1 bg-white"
              placeholder={readOnly ? "Viewer accounts can't ask questions" : repoId ? "Ask a question about this repository…" : "Select a repository above to start…"}
              value={question}
              maxLength={2000}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && submitQuestion(question)}
              disabled={!repoId || readOnly}
            />
            <PrimaryButton onClick={() => submitQuestion(question)} disabled={!repoId || !question.trim() || loading || readOnly}>
              <Send className="h-4 w-4" aria-hidden />
              <span>{loading ? "Asking…" : "Ask"}</span>
            </PrimaryButton>
          </div>
        </div>
      </Card>
    </PageContainer>
  );
}
