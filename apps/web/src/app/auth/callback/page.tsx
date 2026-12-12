"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { decodeAccessTokenClaims, homePathForRole, setAccessToken } from "@/lib/auth";
import { ErrorState, LoadingState } from "@/components/ui";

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
      router.replace(homePathForRole(decodeAccessTokenClaims()?.role));
    });
  }, [router]);

  if (error) {
    return (
      <div className="min-h-screen bg-sky-gradient flex items-center justify-center px-6">
        <div className="w-full max-w-md space-y-4 text-center">
          <ErrorState title="Sign-in incomplete" message={error} />
          <Link href="/login" className="inline-block text-sm font-semibold text-[#014251] underline">
            Back to sign in
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-sky-gradient flex flex-col items-center justify-center gap-4 px-6">
      <span className="inline-flex h-12 w-12 items-center justify-center rounded-xl border border-[var(--line)] bg-white shadow-xs">
        <Image src="/verisprint-color-logo.svg" alt="VeriSprint logo" width={30} height={28} className="h-7 w-auto" />
      </span>
      <LoadingState label="Signing you in…" />
    </div>
  );
}
