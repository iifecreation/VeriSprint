"use client";

import { useEffect, useState } from "react";
import { AlertCircle, ChevronDown, GitBranch, RefreshCw } from "lucide-react";
import { api, API_BASE_URL, type Repo } from "@/lib/api";
import { useAccessTokenClaims } from "@/lib/auth";

const STORAGE_KEY = "verisprint_selected_repo_id";

function readStoredRepoId(): string | null {
  try {
    return typeof window !== "undefined" ? window.localStorage.getItem(STORAGE_KEY) : null;
  } catch {
    return null;
  }
}

function writeStoredRepoId(repoId: string) {
  try {
    if (typeof window !== "undefined") window.localStorage.setItem(STORAGE_KEY, repoId);
  } catch {
    // Ignore storage errors in restricted contexts
  }
}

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
          if (!selectedRepoId && data.length > 0) {
            const stored = readStoredRepoId();
            const preferred = stored && data.some((r) => r.id === stored) ? stored : data[0].id;
            writeStoredRepoId(preferred);
            onChange(preferred);
          }
        })
        .catch(() => setError("Couldn't load your repositories — check your connection and try again."))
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
        className="skeleton-block h-10 w-56 rounded-xl border border-[var(--line)]"
        aria-busy="true"
        aria-label="Loading connected repositories"
      />
    );
  }

  if (error) {
    return (
      <div
        role="alert"
        className="inline-flex h-10 items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 text-xs text-rose-700"
      >
        <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden />
        <span className="max-w-xs truncate" title={error}>
          {error}
        </span>
        <button
          type="button"
          onClick={() => setReloadKey((k) => k + 1)}
          className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-2.5 py-1 font-medium text-white transition hover:bg-rose-700 cursor-pointer"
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
        className="inline-flex h-10 items-center gap-2 rounded-xl border border-[#cde0e4] bg-[#eef5f6] px-4 text-xs font-semibold text-[#014251] transition-colors hover:bg-[#e2eff2]"
      >
        <GitBranch className="h-3.5 w-3.5" aria-hidden />
        Install GitHub App →
      </a>
    );
  }

  return (
    <div className="relative inline-flex items-center">
      <GitBranch className="pointer-events-none absolute left-3.5 h-4 w-4 text-[#014251]" aria-hidden />
      <select
        aria-label="Select repository"
        className="h-10 appearance-none rounded-xl border border-[var(--line-strong)] bg-[var(--surface)] pl-9 pr-9 text-sm font-medium text-[var(--foreground)] shadow-2xs transition-colors hover:border-[#b9c0d4] focus:border-[var(--accent-neon-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-neon)]/25 cursor-pointer"
        value={selectedRepoId ?? ""}
        onChange={(e) => {
          writeStoredRepoId(e.target.value);
          onChange(e.target.value);
        }}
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
