"use client";

import { useState } from "react";
import { ArrowUpRight, Bot, GitCommitHorizontal, MessageSquareText, Send, Sparkles, User } from "lucide-react";
import { api, type EvidenceItem } from "@/lib/api";
import { RepoPicker } from "@/components/RepoPicker";
import { RichText } from "@/components/RichText";
import { SkeletonBox } from "@/components/Skeletons";
import { FadeIn } from "@/components/Reveal";
import { Badge, Card, ErrorState, Input, PageContainer, PageHeader, PrimaryButton } from "@/components/ui";

type Exchange = { question: string; answer: string; citations: EvidenceItem[] };


const SUGGESTED_PROMPTS = [
  "What shipped this week?",
  "Did we finish the authentication flow?",
  "Which tickets have low evidence confidence?",
  "Summarize recent PR activity and drift risks",
];

/** AI Repo Chat ("Ask Your Codebase") — spec Section 5.1. */
export default function ChatPage() {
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
      setExchanges((prev) => [...prev, { question: q, answer: result.answer, citations: result.citations }]);
      setQuestion("");
    } catch {
      setError("Couldn't get an answer right now — please try again in a moment.");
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
        subtitle="Ask plain-English questions over indexed commits and pull requests — every answer cites verifiable repository artifacts."
        actions={<RepoPicker selectedRepoId={repoId} onChange={setRepoId} />}
      />

      <Card className="mt-8 flex min-h-[440px] flex-col justify-between p-0 overflow-hidden">
        <div className="flex-1 space-y-5 p-6">
          {exchanges.length === 0 && !loading && (
            <div className="py-6 text-center">
              <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl border border-[#cde0e4] bg-[#eef5f6] text-[#014251]">
                <Sparkles className="h-5 w-5" aria-hidden />
              </div>
              <h2 className="text-base font-semibold text-[var(--foreground)]">Interrogate real commit history</h2>
              <p className="mx-auto mt-1 max-w-md text-sm text-[var(--text-muted)]">
                Pick a starter prompt below or ask anything about what merged, what changed, and what remains unverified.
              </p>
              <div className="mx-auto mt-6 grid max-w-2xl gap-2.5 sm:grid-cols-2">
                {SUGGESTED_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    disabled={!repoId || loading}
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
                  <RichText text={ex.answer} citations={ex.citations} />
                  {ex.citations.length > 0 && (
                    <div className="mt-3.5 border-t border-[var(--line)] pt-3">
                      <p className="mb-2 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-dim)]">
                        Grounded citations ({ex.citations.length})
                      </p>
                      <ul className="space-y-1.5">
                        {ex.citations.map((c, i) => (
                          <li
                            key={c.id}
                            className="flex items-start gap-2 rounded-lg border border-[var(--line)] bg-white px-2.5 py-1.5 text-xs text-[var(--text-muted)]"
                          >
                            <GitCommitHorizontal className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#014251]" aria-hidden />
                            <span className="font-mono text-[11px] font-semibold text-[#014251]">[{i + 1}]</span>
                            <span className="leading-snug">{c.description}</span>
                          </li>
                        ))}
                      </ul>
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
                  <Badge tone="brand">Searching commits &amp; PR evidence…</Badge>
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
              placeholder={repoId ? "Ask a question about this repository…" : "Select a repository above to start chatting…"}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && submitQuestion(question)}
              disabled={!repoId}
            />
            <PrimaryButton onClick={() => submitQuestion(question)} disabled={!repoId || !question.trim() || loading}>
              <Send className="h-4 w-4" aria-hidden />
              <span>{loading ? "Asking…" : "Ask"}</span>
            </PrimaryButton>
          </div>
        </div>
      </Card>
    </PageContainer>
  );
}
