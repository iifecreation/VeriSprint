"use client";

import { API_BASE_URL } from "./config";

/**
 * Session auth — same cookie-based scheme as apps/web, against the
 * operator-only /admin/auth/* surface (separate AdminAccount table, see
 * apps/api/app/db/models.py). The backend sets an httpOnly
 * `verisprint_admin_refresh` cookie (Path=/admin/auth, SameSite=Strict) on
 * admin login and every refresh, so the client keeps ONLY the short-lived
 * access token in a module-level variable — never localStorage, where any
 * XSS would read it. POST /admin/auth/session (no body, cookie only) returns
 * 200 {access_token, expires_in, admin} | 401.
 */

let accessToken: string | null = null;

// One-time scrub of the pre-migration keys — any browser that still holds
// the old localStorage tokens gets them removed on first load (best effort,
// client only, nothing ever reads them again).
if (typeof window !== "undefined") {
  for (const legacyKey of ["verisprint_admin_access_token", "verisprint_admin_refresh_token"]) {
    window.localStorage.removeItem(legacyKey);
  }
}

export type SessionToken = { access_token: string; expires_in: number; admin: unknown };

export function getAccessToken(): string | null {
  return accessToken;
}

/** Called by the login page — the API's Set-Cookie carries the refresh
 * session, the response body's access_token goes to memory, nothing to disk. */
export function setAccessToken(token: string): void {
  accessToken = token;
  bootstrapPromise = null;
}

export function clearTokens(): void {
  accessToken = null;
  bootstrapPromise = null;
}

export function isLoggedIn(): boolean {
  return accessToken !== null;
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

/** One POST /admin/auth/session in flight at a time — several `apiFetch`
 * callers hitting 401 together (and AdminShell's bootstrap) must collapse
 * into a single request, since each call rotates the refresh cookie. */
let sessionInFlight: Promise<string | null> | null = null;

async function requestSession(): Promise<string | null> {
  if (!sessionInFlight) {
    sessionInFlight = (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/admin/auth/session`, {
          method: "POST",
          credentials: "include",
        });
        if (!res.ok) return null;
        const session: SessionToken = await res.json();
        accessToken = session.access_token;
        return session.access_token;
      } catch {
        return null;
      } finally {
        sessionInFlight = null;
      }
    })();
  }
  return sessionInFlight;
}

/** Cached so the "is there a cookie?" question is asked once per
 * logged-out load, not on every route change. */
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

/** Called by `apiFetch` on a 401 — POST /admin/auth/session and retry.
 * Returns the new access token, or null when the refresh cookie is
 * gone/expired (the caller treats that as "logged out"). */
export async function refreshAccessToken(): Promise<string | null> {
  const token = await requestSession();
  if (!token) clearTokens();
  return token;
}

export async function logout(): Promise<void> {
  clearTokens();
  try {
    // The httpOnly cookie identifies the session — no bearer token needed.
    await fetch(`${API_BASE_URL}/admin/auth/logout`, { method: "POST", credentials: "include" });
  } catch {
    // Token's cleared client-side either way.
  }
}
