/**
 * PR-9.50/9.52 — Nonce-based Content-Security-Policy middleware.
 *
 * Generates a per-request nonce and sets the CSP on BOTH the request and
 * response headers:
 *
 *   - Request header `Content-Security-Policy`: Next.js app-render reads
 *     this via getScriptNonceFromHeader() (app-render.js:108) and injects
 *     the nonce onto every inline bootstrap <script> it emits. Without this,
 *     the browser refuses all hydration scripts under a strict nonce CSP and
 *     the page stays blank (NF-SEC-058 / PR-9.52).
 *
 *   - Request header `x-nonce`: server components that render their own
 *     inline <script> or next/script tags read the nonce here via
 *     headers().get('x-nonce') from next/headers.
 *
 *   - Response header `Content-Security-Policy`: delivered to the browser
 *     so it can enforce the policy.
 *
 * Trade-off: every route matched by this middleware is rendered dynamically
 * (see layout.tsx) so each response receives the nonce of its own request.
 * Static prerendering is therefore disabled for matched HTML routes; bundle
 * and API routes remain unaffected.
 *
 * This runs before every application route. Static bundle requests
 * (/_next/static/…), image optimisation (/_next/image), the favicon, and
 * BFF API routes (/api/…) are excluded: they serve bytes, not HTML, so a
 * nonce-bearing CSP is unnecessary and wastes per-request entropy.
 */

import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

import { buildCspHeader, generateNonce } from "./lib/csp-nonce.mjs";

export function middleware(request: NextRequest): NextResponse {
  const nonce = generateNonce();
  const csp = buildCspHeader(nonce);

  // Clone incoming headers and inject:
  //   1. Content-Security-Policy — so Next.js app-render can extract the
  //      nonce and stamp it onto its own inline bootstrap scripts.
  //   2. x-nonce — so server components that render hand-written inline
  //      scripts or next/script tags can read the nonce themselves.
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("Content-Security-Policy", csp);
  requestHeaders.set("x-nonce", nonce);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  // Mirror the CSP as a response header so the browser enforces the policy.
  // Nginx may set other security headers (HSTS, XFO, etc.) but must NOT
  // set its own CSP for this location — that would conflict with the nonce.
  response.headers.set("Content-Security-Policy", csp);

  return response;
}

export const config = {
  matcher: [
    /*
     * Match all paths except:
     *   - /_next/static  (compiled JS/CSS bundles)
     *   - /_next/image   (image optimisation)
     *   - /favicon.ico
     *   - /api/          (BFF JSON routes — no HTML, no nonce needed)
     */
    "/((?!_next/static|_next/image|favicon\\.ico|api/).*)",
  ],
};
