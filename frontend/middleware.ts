/**
 * PR-9.50 — Nonce-based Content-Security-Policy middleware.
 *
 * Generates a per-request nonce and sets the CSP response header with it,
 * removing 'unsafe-inline' from script-src. The nonce is also forwarded as
 * the x-nonce request header so server components (e.g. layout.tsx) and
 * Next.js's own hydration script injection can reference it.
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

  // Clone incoming headers and inject the nonce so server components can
  // read it via headers().get('x-nonce') from next/headers.
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  // Set the CSP as a response header; Nginx may still set other security
  // headers (HSTS, XFO, etc.) which do not conflict.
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
