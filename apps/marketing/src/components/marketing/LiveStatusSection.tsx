"use client";

import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { API_BASE_URL } from "@/lib/config";
import { VerdictBadge, type VerdictStatus } from "./VerdictBadge";

interface ComponentHealth {
  name: string;
  status: VerdictStatus;
  detail: string;
}

async function fetchObservedComponents(): Promise<{ components: ComponentHealth[]; checkedAt: string }> {
  const checkedAt = new Date().toISOString();
  try {
    const res = await fetch(`${API_BASE_URL}/health/ready`, { cache: "no-store" });
    const body = await res.json().catch(() => ({}));
    const ok = res.ok && body?.status === "ok";
    return {
      checkedAt,
      components: [
        {
          name: "Verification API & database readiness (/health/ready)",
          status: ok ? "verified" : "contradicted",
          detail: ok
            ? "Observed HTTP 200 and database ready."
            : `Observed HTTP ${res.status} (${body?.database ?? "unavailable"}).`,
        },
        {
          name: "Public intake endpoint (/contact)",
          status: ok ? "verified" : "inconclusive",
          detail: ok
            ? "API reachable; persists submissions to PostgreSQL."
            : "Cannot confirm while readiness probe is failing.",
        },
        {
          name: "Self-serve payment checkout",
          status: "blocked",
          detail: "Intentionally paused (Stripe on hold). Quote-only requests active.",
        },
        {
          name: "Isolated runtime staging runner",
          status: "not_assessed",
          detail: "Staging runner infrastructure not yet provisioned.",
        },
      ],
    };
  } catch {
    return {
      checkedAt,
      components: [
        {
          name: "Verification API & database readiness (/health/ready)",
          status: "inconclusive",
          detail: "Status unknown — could not reach the API readiness endpoint from this browser.",
        },
        {
          name: "Self-serve payment checkout",
          status: "blocked",
          detail: "Intentionally paused (Stripe on hold).",
        },
        {
          name: "Isolated runtime staging runner",
          status: "not_assessed",
          detail: "Staging runner infrastructure not yet provisioned.",
        },
      ],
    };
  }
}

export function LiveStatusSection() {
  const [checkedAt, setCheckedAt] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [components, setComponents] = useState<ComponentHealth[]>([]);

  const checkHealth = useCallback(async () => {
    setLoading(true);
    const result = await fetchObservedComponents();
    setComponents(result.components);
    setCheckedAt(result.checkedAt);
    setLoading(false);
  }, []);

  useEffect(() => {
    let active = true;
    fetchObservedComponents().then((result) => {
      if (!active) return;
      setComponents(result.components);
      setCheckedAt(result.checkedAt);
      setLoading(false);
    });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="rounded-[var(--vs-radius-card)] border border-[var(--vs-border)] bg-[var(--vs-surface)] p-6 sm:p-8">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--vs-border)] pb-4">
        <div>
          <h2 className="font-heading text-lg font-bold text-[var(--vs-ink)]">Observed service components</h2>
          <p className="mt-1 text-xs text-[var(--vs-text-secondary)]">
            Live check against <code className="font-mono">/health/ready</code>. We never display a hardcoded green
            badge when monitoring is unreachable.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void checkHealth()}
          disabled={loading}
          className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--vs-radius-control)] border border-[var(--vs-border)] bg-[var(--vs-canvas)] px-4 py-2 text-xs font-semibold text-[var(--vs-ink)] hover:bg-[var(--background-alt)] disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
          <span>{loading ? "Checking…" : "Re-check"}</span>
        </button>
      </div>

      <ul className="mt-4 divide-y divide-[var(--vs-border)]" aria-live="polite">
        {components.map((c) => (
          <li key={c.name} className="flex flex-col gap-2 py-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-sm font-semibold text-[var(--vs-ink)]">{c.name}</p>
              <p className="mt-0.5 text-xs text-[var(--vs-text-secondary)]">{c.detail}</p>
            </div>
            <VerdictBadge status={c.status} />
          </li>
        ))}
      </ul>

      {checkedAt && (
        <p className="mt-4 font-mono text-xs text-[var(--vs-text-secondary)]">Last checked: {checkedAt}</p>
      )}
    </div>
  );
}
