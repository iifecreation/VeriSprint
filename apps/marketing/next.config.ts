import type { NextConfig } from "next";

// The marketing site talks to the backend API (contact form, status page,
// pricing plans). The API origin is configurable via NEXT_PUBLIC_API_BASE_URL
// so the CSP's connect-src must include it.
const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:58000";
let apiOrigin: string;
try {
  apiOrigin = new URL(apiBaseUrl).origin;
} catch {
  apiOrigin = "http://localhost:58000";
}

const isDev = process.env.NODE_ENV !== "production";

const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: https://avatars.githubusercontent.com https://*.githubusercontent.com",
  `connect-src 'self' ${apiOrigin}${isDev ? " ws://localhost:* ws://127.0.0.1:*" : ""}`,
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
  // Don't advertise the framework/version.
  poweredByHeader: false,
  images: {
    dangerouslyAllowSVG: true,
    unoptimized: true,
  },
  // VeriSprint 2.0 §2 hides legacy analytics and team-health products. Old
  // links land on the platform overview instead of a dead page; temporary
  // (307) so the URLs stay reusable if the owner restores them.
  async redirects() {
    return [
      { source: "/platform", destination: "/product", permanent: false },
      { source: "/platform/verification-engine", destination: "/product/application-auditor", permanent: false },
      { source: "/platform/reporting", destination: "/product/evidence-reports", permanent: false },
      { source: "/platform/risk-automation", destination: "/product/continuous-assurance", permanent: false },
      { source: "/platform/enterprise", destination: "/trust/compliance", permanent: false },
      { source: "/platform/team-intelligence", destination: "/product", permanent: false },
      { source: "/platform/team-health", destination: "/product", permanent: false },
      { source: "/features", destination: "/product", permanent: false },
      { source: "/features/claimed-vs-shipped", destination: "/product/requirements-verification", permanent: false },
      { source: "/security", destination: "/trust/security", permanent: false },
      { source: "/privacy", destination: "/legal/privacy", permanent: false },
      { source: "/terms", destination: "/legal/terms", permanent: false },
      { source: "/dpa", destination: "/legal/dpa", permanent: false },
    ];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
          { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
        ],
      },
    ];
  },
};

export default nextConfig;
