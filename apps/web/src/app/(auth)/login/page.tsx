"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { API_BASE_URL, api } from "@/lib/api";
import { setAccessToken } from "@/lib/auth";
import { Input, PrimaryButton } from "@/components/ui";

/** Email/password login (spec Section 6's fallback path). GitHub OAuth is the
 * primary path — see the "Continue with GitHub" link below, which redirects
 * to the API and comes back to /auth/callback with an access token. The
 * API's Set-Cookie (`verisprint_refresh`, httpOnly) rides along on this
 * fetch; the response body's access_token goes to memory, nothing to disk. */
export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    queueMicrotask(() => {
      const oauthError = new URLSearchParams(window.location.search).get("error");
      if (oauthError === "github_unreachable") {
        setError("GitHub sign-in timed out or couldn't reach GitHub — please try again.");
      }
    });
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const pair = await api.login(email, password);
      setAccessToken(pair.access_token);
      router.push("/dashboard");
    } catch {
      setError("Invalid email or password.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="relative overflow-hidden bg-sky-gradient">
      <div className="mx-auto flex min-h-[85vh] max-w-sm flex-col justify-center px-6 py-16">
        <div className="animate-fade-in-up rounded-3xl glass-card p-8">
          <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--accent-neon)] text-white shadow-xs">
            <svg viewBox="0 0 20 20" fill="currentColor" className="h-6 w-6">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM9.555 7.168A1 1 0 008 8v4a1 1 0 001.555.832l3-2a1 1 0 000-1.664l-3-2z" clipRule="evenodd" />
            </svg>
          </span>
          <h1 className="mt-4 text-2xl font-bold text-[var(--foreground)]">Sign in</h1>
          <p className="mt-1 text-sm text-[var(--text-muted)]">Use your workspace email/password, or continue with GitHub.</p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label htmlFor="login-email" className="block text-xs font-semibold text-[var(--text-dim)]">Email</label>
              <Input
                id="login-email"
                type="email"
                required
                autoComplete="email"
                placeholder="you@company.com"
                className="mt-1.5 w-full"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div>
              <div className="flex items-center justify-between">
                <label htmlFor="login-password" className="block text-xs font-semibold text-[var(--text-dim)]">Password</label>
                <a href="/forgot-password" className="text-xs font-medium text-[var(--text-dim)] hover:text-[var(--text-muted)]">
                  Forgot password?
                </a>
              </div>
              <Input
                id="login-password"
                type="password"
                required
                autoComplete="current-password"
                placeholder="Enter your password"
                className="mt-1.5 w-full"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            {error && <p className="text-sm text-rose-600">{error}</p>}
            <PrimaryButton type="submit" disabled={loading} className="w-full">
              {loading ? "Signing in…" : "Sign in"}
            </PrimaryButton>
          </form>

          <div className="mt-6 flex items-center gap-3 text-xs text-[var(--text-dim)]">
            <div className="h-px flex-1 bg-[var(--line)]" />
            or
            <div className="h-px flex-1 bg-[var(--line)]" />
          </div>

          <a
            href={`${API_BASE_URL}/auth/github/login`}
            className="mt-4 flex w-full items-center justify-center gap-2 rounded-full border border-[var(--line-strong)] bg-[var(--surface)] px-4 py-2.5 text-sm font-semibold text-[var(--foreground)] transition-colors hover:bg-[var(--background)]"
          >
            Continue with GitHub
          </a>

          <a href={`${API_BASE_URL}/auth/sso/login`} className="mt-3 block text-center text-xs text-[var(--text-dim)] hover:text-[var(--text-muted)]">
            Enterprise SSO
          </a>
        </div>
      </div>
    </div>
  );
}
