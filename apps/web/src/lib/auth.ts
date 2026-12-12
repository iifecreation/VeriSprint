"use client";

import { useEffect, useState } from "react";
import { API_BASE_URL } from "./config";

/**
 * Session auth (spec Section 6, revised). The access token lives ONLY in a
 * module-level variable — never localStorage, where any XSS would read it
 * and any subdomain/frame sharing the origin could too. Persistence and
 * renewal are the backend's job now: it sets an httpOnly `verisprint_refresh`
 * cookie (Path=/auth, SameSite=Strict) on login/SSO/invite/reset/refresh
 * responses, so the client just needs `credentials: "include"` on every
 * request and a way to ask for a fresh short-lived access token:
 * POST /auth/session (no body) -> 200 {access_token, expires_in, user} | 401.
 */

let accessToken: string | null = null;
let authEpoch = 0;

// One-time scrub of the pre-migration keys — any browser that still holds
// the old localStorage tokens gets them removed on first load (best effort,
// client only, nothing ever reads them again).
if (typeof window !== "undefined") {
  for (const legacyKey of ["verisprint_access_token", "verisprint_refresh_token"]) {
    window.localStorage.removeItem(legacyKey);
  }
}

export type SessionToken = { access_token: string; expires_in: number; user: unknown };

export function getAccessToken(): string | null {
  return accessToken;
}

/** Called by the login/invite/reset pages and the OAuth callback — the API
 * response body still carries an access_token; the refresh token never
 * reaches client code (it's httpOnly cookie only, so there's nothing to
 * store). */
export function setAccessToken(token: string): void {
  accessToken = token;
  // A fresh login invalidates any cached "no session" bootstrap result.
  bootstrapPromise = null;
}

/** Test/localStorage-migration helper: clears the in-memory token. Logout
 * and a failed refresh both funnel through here. */
export function clearTokens(): void {
  authEpoch += 1;
  accessToken = null;
  bootstrapPromise = null;
  sessionInFlight = null;
}

export function isLoggedIn(): boolean {
  return accessToken !== null;
}

/** Decodes the access token's payload for UI hints only (e.g. showing the
 * Admin nav link) — never trust this for anything security-sensitive, the
 * API enforces every real permission check server-side regardless. */
/** Where a signed-in person lands: client accounts only have the client area. */
export function homePathForRole(role: string | null | undefined): string {
  return role === "client" ? "/client" : "/dashboard";
}

export function decodeAccessTokenClaims(): { role: string; workspace_id: string | null; sub: string } | null {
  if (!accessToken) return null;
  try {
    const payload = accessToken.split(".")[1];
    return JSON.parse(atob(payload.replace(/-/g, "+").replace(/_/g, "/")));
  } catch {
    return null;
  }
}

/** One POST /auth/session in flight at a time — several `apiFetch` callers
 * hitting 401 together (and the Sidebar's bootstrap) must collapse into a
 * single request, since each call rotates the refresh cookie. */
let sessionInFlight: Promise<string | null> | null = null;

async function requestSession(): Promise<string | null> {
  if (!sessionInFlight) {
    const requestEpoch = authEpoch;
    sessionInFlight = (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/auth/session`, {
          method: "POST",
          credentials: "include",
        });
        if (!res.ok) return null;
        const session: SessionToken = await res.json();
        if (requestEpoch === authEpoch) {
          accessToken = session.access_token;
        }
        return requestEpoch === authEpoch ? session.access_token : null;
      } catch {
        return null;
      } finally {
        sessionInFlight = null;
      }
    })();
  }
  return sessionInFlight;
}

/** Cached so the "is there a cookie?" question is asked once per logged-out
 * load, not on every route change (Sidebar) or every mounting page hook. */
let bootstrapPromise: Promise<string | null> | null = null;

/** App-load entry point: asks the backend for a session using only the
 * httpOnly refresh cookie. Returns the access token (now in memory) or
 * null when there's no valid session. */
export async function bootstrapSession(): Promise<string | null> {
  if (accessToken) return accessToken;
  if (!bootstrapPromise) {
    bootstrapPromise = requestSession();
  }
  return bootstrapPromise;
}

/** Called by `apiFetch` on a 401 — POST /auth/session and retry. Returns the
 * new access token, or null when the refresh cookie is gone/expired (the
 * caller treats that as "logged out"). */
export async function refreshAccessToken(): Promise<string | null> {
  const token = await requestSession();
  if (!token) clearTokens();
  return token;
}

export async function logout(): Promise<void> {
  clearTokens();
  try {
    // The httpOnly cookie identifies the session — no bearer token needed.
    await fetch(`${API_BASE_URL}/auth/logout`, { method: "POST", credentials: "include" });
  } catch {
    // Token's cleared client-side either way — a failed network call here isn't worth surfacing.
  }
}

/** Client-only hook around `decodeAccessTokenClaims`. On a hard reload the
 * in-memory token is empty until `bootstrapSession()` completes, so this
 * waits for that first (shared/cached across all mounting pages), then
 * decodes. Always renders `null` on the first pass (matching the server)
 * to avoid hydration mismatches. */
export function useAccessTokenClaims(): ReturnType<typeof decodeAccessTokenClaims> {
  const [claims, setClaims] = useState<ReturnType<typeof decodeAccessTokenClaims>>(null);
  useEffect(() => {
    let cancelled = false;
    // Deferred to a microtask — see dashboard/page.tsx for why.
    queueMicrotask(async () => {
      let token = getAccessToken();
      if (!token) token = await bootstrapSession();
      if (!cancelled) setClaims(decodeAccessTokenClaims());
    });
    return () => {
      cancelled = true;
    };
  }, []);
  return claims;
}

/**
 * Role helpers (VeriSprint 2.0 roles). Mirrors the API: `owner` has every
 * `workspace_admin` permission, `reviewer` records milestone decisions,
 * `viewer` is read-only. UI visibility is a convenience only — the API
 * enforces every one of these rules server-side.
 */
export function isWorkspaceAdminRole(role: string | null | undefined): boolean {
  return role === "owner" || role === "workspace_admin";
}

export function canRecordMilestoneDecision(role: string | null | undefined): boolean {
  return isWorkspaceAdminRole(role) || role === "reviewer";
}

export function isReadOnlyRole(role: string | null | undefined): boolean {
  return role === "viewer";
}
