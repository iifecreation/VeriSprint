import type { NextConfig } from "next";

// The origin the browser talks to for API calls (must match src/lib/config.ts,
// whose default mirrors it). Overridable per environment so staging/prod
// CSPs don't accidentally allow the local backend.
const API_BASE_URL =
  process.env.API_BASE_URL ?? process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

const isDev = process.env.NODE_ENV !== "production";

// Security headers — applied to every route (spec: security audit).
// CSP notes:
// - script-src keeps 'unsafe-inline' as the pragmatic baseline: Next.js 16
//   with webpack inlines bootstrap/replay scripts into the page, so a
//   nonce/hash-based CSP is the hardening step once those scripts are made
//   nonce-compatible (tracked as follow-up, not done here).
// - dev mode additionally needs 'unsafe-eval' (React Refresh / HMR) and
//   ws:// for the HMR websocket; neither is shipped in production.
const contentSecurityPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: https://avatars.githubusercontent.com https://*.githubusercontent.com",
  `connect-src 'self' ${API_BASE_URL}${isDev ? " ws://localhost:53000 ws://127.0.0.1:53000" : ""}`,
  "font-src 'self' data:",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const nextConfig: NextConfig = {
  // Needed to preview the dev server through a proxied browser during
  // verification. Harmless in prod (Next only consults this in dev mode).
  allowedDevOrigins: ["127.0.0.1"],
  images: {
    remotePatterns: [
      { protocol: "https", hostname: "avatars.githubusercontent.com" },
      { protocol: "https", hostname: "*.githubusercontent.com" },
    ],
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "Content-Security-Policy", value: contentSecurityPolicy },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          // Meaningful once the app is served over TLS; setting it always is
          // the standard posture for a container that expects HTTPS in prod.
          { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
        ],
      },
    ];
  },
};
export default nextConfig;
