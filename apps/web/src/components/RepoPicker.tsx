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

  useEffect(() => {
    if (!isSignedIn) return;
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
      .catch(() => setError("Couldn't reach the API — is it running on NEXT_PUBLIC_API_BASE_URL?"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isSignedIn]);

  if (!isSignedIn) {
    return <p className="text-sm text-[var(--text-dim)]">Sign in to see your repos.</p>;
  }

  if (error) {
    return <p className="text-sm text-rose-600">{error}</p>;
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
