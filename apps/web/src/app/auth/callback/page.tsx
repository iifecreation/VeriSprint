"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { setAccessToken } from "@/lib/auth";

/**
 * Landing point for the GitHub OAuth / SSO redirect (spec Section 6), and for
 * the Operator Console's "View as this workspace" impersonation hand-off.
 * The API hands the token back as a URL *fragment* (`#access_token=...`),
 * never a query string — fragments never reach the server or access logs.
 * This page's only job is to read that fragment, park the access token in
 * memory, and get out of the way. The refresh token no longer appears in
 * the fragment at all — it's an httpOnly cookie the API sets on the
 * redirect response — and its absence for impersonation sessions is
 * likewise by design: no silent renewal of a session started on someone
 * else's behalf.
 */
export default function AuthCallbackPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Deferred to a microtask — see Sidebar.tsx for why direct setState in an
    // effect body is avoided here.
    queueMicrotask(async () => {
      const fragment = new URLSearchParams(window.location.hash.slice(1));
      const accessToken = fragment.get("access_token");

      if (!accessToken) {
        setError("Sign-in didn't come back with a token — please try again.");
        return;
      }

      setAccessToken(accessToken);
      // Clear the fragment from the URL bar before navigating away.
      window.history.replaceState(null, "", window.location.pathname);
      // The API already rotated the httpOnly refresh cookie on the redirect
      // response; the token above is fresh, so the first /auth/session POST
      // only needs to happen once it nears expiry (apiFetch's 401 path).
      router.replace("/dashboard");
    });
  }, [router]);

  if (error) {
    return (
      <div className="mx-auto flex min-h-[70vh] max-w-sm flex-col items-center justify-center px-6 text-center text-sm text-rose-600">
        {error}{" "}
        <a href="/login" className="mt-2 font-semibold underline">
          Back to sign in
        </a>
      </div>
    );
  }

  return (
    <div className="flex min-h-[70vh] items-center justify-center gap-2 text-sm text-[var(--text-dim)]">
      <span className="inline-block h-3 w-3 animate-pulse rounded-full bg-[var(--accent-neon)]" />
      Signing you in…
    </div>
  );
}
