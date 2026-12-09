"use client";

import { useEffect, useState } from "react";
import { AlertCircle, ChevronDown, GitBranch, RefreshCw } from "lucide-react";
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
        className="skeleton-block h-10 w-56 rounded-full border border-[var(--line)]"
        aria-busy="true"
        aria-label="Loading connected repositories"
      />
    );
  }

  if (error) {
    return (
      <div
        role="alert"
        className="inline-flex items-center gap-2 rounded-full border border-rose-200 bg-rose-50 px-3.5 py-1.5 text-xs text-rose-700"
      >
        <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden />
        <span className="max-w-xs truncate" title={error}>
          {error}
        </span>
        <button
          type="button"
          onClick={() => setReloadKey((k) => k + 1)}
          className="inline-flex items-center gap-1 rounded-full bg-rose-600 px-2.5 py-0.5 font-medium text-white transition hover:bg-rose-700 cursor-pointer"
        >
          <RefreshCw className="h-3 w-3" aria-hidden />
          Retry
        </button>
      </div>
    );
  }

  if (repos.length === 0) {
    return (
      <a
        href={`${API_BASE_URL}/github/install`}
        className="inline-flex items-center gap-2 rounded-full border border-[#cde0e4] bg-[#eef5f6] px-4 py-2 text-xs font-semibold text-[#014251] transition-colors hover:bg-[#e2eff2]"
      >
        <GitBranch className="h-3.5 w-3.5" aria-hidden />
        No repos connected yet — Install GitHub App →
      </a>
    );
  }

  return (
    <div className="relative inline-flex items-center">
      <GitBranch className="pointer-events-none absolute left-3.5 h-4 w-4 text-[#014251]" aria-hidden />
      <select
        aria-label="Select repository"
        className="appearance-none rounded-full border border-[var(--line-strong)] bg-[var(--surface)] py-2 pl-9 pr-9 text-sm font-medium text-[var(--foreground)] shadow-2xs transition-colors hover:border-[#b9c0d4] focus:border-[var(--accent-neon-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-neon)]/25 cursor-pointer"
        value={selectedRepoId ?? ""}
        onChange={(e) => onChange(e.target.value)}
      >
        {repos.map((repo) => (
          <option key={repo.id} value={repo.id}>
            {repo.full_name}
          </option>
        ))}
      </select>
      <ChevronDown className="pointer-events-none absolute right-3 h-4 w-4 text-[var(--text-dim)]" aria-hidden />
    </div>
  );
}
