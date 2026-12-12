import { NextRequest, NextResponse } from "next/server";
import { apiOrigin, buildContentSecurityPolicy } from "@/lib/csp";

/**
 * Sets a nonce-based Content-Security-Policy on every page request. Next.js
 * reads the nonce from the request's CSP header during server rendering and
 * stamps it on its own scripts; pages are rendered per request (see
 * `connection()` in the root layout), because a prerendered page has no nonce.
 */
export function proxy(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const csp = buildContentSecurityPolicy({
    nonce,
    apiOrigin: apiOrigin(),
    isDev: process.env.NODE_ENV === "development",
  });

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", csp);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export const config = {
  matcher: [
    {
      // Static assets and prefetches don't need a policy of their own.
      source: "/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
