"use client";

import { useEffect, useState } from "react";
import { api, API_BASE_URL, type Repo } from "@/lib/api";
import { useAccessTokenClaims } from "@/lib/auth";

export function RepoPicker({
  selectedRepoId,
  onChange,
}: {
  selectedRepoId: string | null;
  onChange: (repoId: string) => void;
}) {
  const [repos, setRepos] = useState<Repo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const isSignedIn = useAccessTokenClaims() !== null;
  const [loading, setLoading] = useState(isSignedIn);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (!isSignedIn) return;
    queueMicrotask(() => {
      setLoading(true);
      setError(null);
      api
        .listRepos()
        .then((data) => {
          setRepos(data);
          if (!selectedRepoId && data.length > 0) onChange(data[0].id);
        })
        // A thrown Error here is a real fetch/network failure (an auth
        // failure — no/expired token — is handled by the isSignedIn check
        // above and by apiFetch's own refresh-or-redirect-to-login logic in
        // lib/api.ts), so this message is accurate rather than a guess.
        .catch(() => setError("Couldn't reach the API — is it running on NEXT_PUBLIC_API_BASE_URL?"))
        .finally(() => setLoading(false));
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isSignedIn, reloadKey]);

  if (!isSignedIn) {
    return <p className="text-sm text-[var(--text-dim)]">Sign in to see your repos.</p>;
  }

  if (loading && repos.length === 0) {
    return (
      <div
        className="skeleton-block h-9 w-52 rounded-full border border-[var(--card-border)]"
        aria-busy="true"
        aria-label="Loading connected repositories"
      />
    );
  }

  if (error) {
    return (
      <div
        role="alert"
        className="inline-flex items-center gap-2 rounded-full border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs text-rose-700"
      >
        <span className="max-w-xs truncate" title={error}>
          {error}
        </span>
        <button
          type="button"
          onClick={() => setReloadKey((k) => k + 1)}
          className="rounded-full bg-rose-600 px-2.5 py-0.5 font-medium text-white transition hover:bg-rose-700"
        >
          Retry
        </button>
      </div>
    );
  }

  if (repos.length === 0) {
    return (
      <a
        href={`${API_BASE_URL}/github/install`}
        className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line-strong)] bg-[var(--surface)] px-4 py-2 text-sm font-medium text-[var(--foreground)] transition-colors hover:bg-[var(--background)]"
      >
        No repos connected yet — Install the GitHub App →
      </a>
    );
  }

  return (
    <select
      className="rounded-full border border-[var(--line-strong)] bg-[var(--surface)] px-4 py-2 text-sm font-medium text-[var(--foreground)] focus:border-[var(--accent-neon-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-neon)]/30"
      value={selectedRepoId ?? ""}
      onChange={(e) => onChange(e.target.value)}
    >
      {repos.map((repo) => (
        <option key={repo.id} value={repo.id}>
          {repo.full_name}
        </option>
      ))}
    </select>
  );
}
