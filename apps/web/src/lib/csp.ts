/**
 * Per-request Content-Security-Policy (ported from PR #5, see
 * docs/transformation/baseline.md). Session tokens live in the browser, so
 * the main threat is injected script (XSS). With a fresh nonce per request
 * and 'strict-dynamic', only scripts Next.js stamps with the nonce (and the
 * scripts they load) run; an injected <script> or inline handler does not.
 * This replaces the old static policy's script-src 'unsafe-inline'.
 */
export function buildContentSecurityPolicy(opts: { nonce: string; apiOrigin: string; isDev: boolean }): string {
  const { nonce, apiOrigin, isDev } = opts;
  return [
    "default-src 'self'",
    // 'unsafe-eval' only in dev: React uses eval for debugging there.
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDev ? " 'unsafe-eval'" : ""}`,
    // Inline style attributes (React, animation libraries) can't carry a
    // nonce; styles can't execute code, so this is the standard trade-off.
    "style-src 'self' 'unsafe-inline'",
    // Any https image: client portals show the agency's own logo from its own
    // host (the API only accepts https logo URLs). Images can't run script.
    "img-src 'self' data: blob: https:",
    "font-src 'self' data:",
    `connect-src 'self' ${apiOrigin}${isDev ? " ws://localhost:53000 ws://127.0.0.1:53000" : ""}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    ...(isDev ? [] : ["upgrade-insecure-requests"]),
  ].join("; ");
}

/** Browser-facing API origin; must match src/lib/config.ts. */
export function apiOrigin(): string {
  const raw = process.env.API_BASE_URL ?? process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
  return new URL(raw).origin;
}
