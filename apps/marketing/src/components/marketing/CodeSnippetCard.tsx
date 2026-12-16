"use client";

import { useState } from "react";
import { Check, Copy } from "lucide-react";

interface CodeSnippetCardProps {
  title: string;
  caption: string;
  code: string;
}

export function CodeSnippetCard({ title, caption, code }: CodeSnippetCardProps) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="overflow-hidden rounded-[var(--vs-radius-card)] border border-[var(--dark-line)] bg-[var(--vs-dark)] text-[var(--vs-dark-ink)]">
      <div className="flex items-center justify-between gap-3 border-b border-[var(--dark-line)] px-4 py-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--vs-accent)]">{title}</p>
          <p className="text-[11px] text-[var(--vs-dark-muted)]">{caption}</p>
        </div>
        <button
          type="button"
          onClick={() => void handleCopy()}
          className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-[var(--dark-line)] bg-[var(--vs-dark-surface)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--vs-primary)]"
        >
          {copied ? <Check className="h-3.5 w-3.5 text-[var(--vs-accent)]" aria-hidden="true" /> : <Copy className="h-3.5 w-3.5" aria-hidden="true" />}
          <span>{copied ? "Copied" : "Copy"}</span>
        </button>
      </div>
      <pre className="overflow-x-auto p-4 font-mono text-xs leading-relaxed text-[var(--vs-dark-ink)]">
        <code>{code}</code>
      </pre>
      <span className="sr-only" aria-live="polite">
        {copied ? "Code snippet copied to clipboard" : ""}
      </span>
    </div>
  );
}
