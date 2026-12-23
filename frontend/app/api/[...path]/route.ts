import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { API_ORIGIN } from "@/lib/api";
import { applyForwardingHeaders, createRefreshDeduper, refreshUpstream } from "@/lib/bff-refresh.mjs";
import { isSensitiveBffExchange, sealCacheHeaders } from "@/lib/cache-policy.mjs";
import {
  LOGIN_GRACE_COOKIE,
  LOGIN_GRACE_HEADER,
  LOGIN_GRACE_PATH,
  loginGraceCookieOptions,
  shouldClearLoginGrace,
  splitLoginGrace,
} from "@/lib/login-grace.mjs";
import {
  canonicalProxyPath,
  forwardedResponseHeaders,
  limitedRequestBody,
  parseEdgeClientIp,
  ProxyInputError,
  trustedForwardedProto,
} from "@/lib/proxy-security";

type Ctx = { params: Promise<{ path: string[] }> };

const ACCESS_COOKIE = "nestfind_access";
const REFRESH_COOKIE = "nestfind_refresh";
const CSRF_COOKIE = "nestfind_csrf";
const AUTH_TOKEN_PATHS = new Set(["auth/login", "auth/refresh"]);
const SESSION_UNSAFE_PATHS = new Set(["auth/logout"]);
const CLEAR_SESSION_ON_SUCCESS_PATHS = new Set(["auth/erasure"]);
// Registration returns a generic 202 without tokens and must not mint cookies.
const REGISTER_PATH = "auth/register";
// PR-9.68: reset-confirm hands the BFF a single-use login grace value.
const RESET_CONFIRM_PATH = "auth/password-reset/confirm";

function isUnsafe(method: string): boolean {
  return !["GET", "HEAD", "OPTIONS"].includes(method);
}

function secureCookieOptions() {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    path: "/",
  };
}

function csrfCookieOptions() {
  return {
    httpOnly: false,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    path: "/",
  };
}

function csrfToken(): string {
  return crypto.randomUUID().replaceAll("-", "");
}

function edgeClientIp(req: Request): string | null {
  // This name is deployment-configured: the edge must overwrite it before the
  // request reaches Next. Browser-supplied forwarding headers are never used.
  return parseEdgeClientIp(
    process.env.NESTFIND_EDGE_CLIENT_IP_HEADER
      ? req.headers.get(process.env.NESTFIND_EDGE_CLIENT_IP_HEADER)
      : null,
    process.env.NESTFIND_EDGE_CLIENT_IP_HEADER,
  );
}

function trustedRequestOrigin(req: Request, incoming: URL): string {
  // The loopback Nginx adapter overwrites this header at the public HTTPS edge.
  // Next otherwise sees its own HTTP listener and would reject same-origin
  // browser POSTs as cross-origin.
  const forwardedProto = trustedForwardedProto(req.headers.get("x-forwarded-proto"));
  const protocol = forwardedProto ?? incoming.protocol.slice(0, -1);
  // Next's Request URL describes its loopback listener, while Nginx preserves
  // the public Host header. Prefer that public host for the browser-origin
  // comparison and fall back only for direct local development requests.
  const host = req.headers.get("host") ?? incoming.host;
  return `${protocol}://${host}`;
}

type AuthPayload = { access?: string; refresh?: string; user?: unknown };

function setSessionCookies(response: NextResponse, payload: AuthPayload, csrf: string | undefined) {
  if (!payload.access || !payload.refresh) return;
  response.cookies.set(ACCESS_COOKIE, payload.access, {
    ...secureCookieOptions(),
    maxAge: 15 * 60,
  });
  response.cookies.set(REFRESH_COOKIE, payload.refresh, {
    ...secureCookieOptions(),
    maxAge: 7 * 24 * 60 * 60,
  });
  response.cookies.set(CSRF_COOKIE, csrf || csrfToken(), {
    ...csrfCookieOptions(),
    maxAge: 7 * 24 * 60 * 60,
  });
}

type Forwarding = { forwardedProto: "http" | "https" | null; clientIp: string | null };

function forwardingFor(req: Request): Forwarding {
  // Nginx overwrites x-forwarded-proto at the TLS edge. Only its tightly
  // constrained value is forwarded so SECURE_SSL_REDIRECT can tell the
  // production HTTPS path apart without trusting a browser. Shared by the
  // proxy and refresh calls so they cannot drift (PR-9.39).
  return {
    forwardedProto: trustedForwardedProto(req.headers.get("x-forwarded-proto")),
    clientIp: edgeClientIp(req),
  };
}

const refreshDeduper = createRefreshDeduper();

async function refreshSession(refresh: string, forwarding: Forwarding) {
  const digest = Buffer.from(
    await crypto.subtle.digest("SHA-256", new TextEncoder().encode(refresh)),
  ).toString("hex");
  return refreshDeduper.run(digest, () =>
    refreshUpstream({ apiOrigin: API_ORIGIN, refresh, forwarding }),
  ) as Promise<
    { status: "ok"; payload: AuthPayload } | { status: "failed" } | { status: "misconfigured" }
  >;
}

function seal(response: NextResponse, sensitive: boolean): NextResponse {
  sealCacheHeaders(response.headers, sensitive);
  return response;
}

async function proxy(req: Request, ctx: Ctx): Promise<Response> {
  const { path } = await ctx.params;
  const incoming = new URL(req.url);
  const cookieStore = await cookies();
  const access = cookieStore.get(ACCESS_COOKIE)?.value;
  const refresh = cookieStore.get(REFRESH_COOKIE)?.value;
  const csrf = cookieStore.get(CSRF_COOKIE)?.value;
  const hadSession = Boolean(access || refresh);
  let canonicalPath: string;
  try {
    canonicalPath = canonicalProxyPath(path);
  } catch (error) {
    const detail = error instanceof ProxyInputError ? error.message : "Invalid upstream path.";
    return seal(NextResponse.json({ detail }, { status: 400 }), hadSession);
  }
  const withSlash = `${canonicalPath}/`;
  const authPath = canonicalPath.replace(/^v1\//, "");
  const sensitiveExchange = (upstreamCacheControl?: string | null) =>
    isSensitiveBffExchange({
      hadSession,
      authPath,
      upstreamCacheControl: upstreamCacheControl || "",
    });

  if (isUnsafe(req.method)) {
    const origin = req.headers.get("origin");
    if (origin && origin !== trustedRequestOrigin(req, incoming)) {
      return seal(
        NextResponse.json({ detail: "Cross-origin request denied." }, { status: 403 }),
        sensitiveExchange(),
      );
    }
    if ((access || refresh) && !AUTH_TOKEN_PATHS.has(authPath)) {
      if (!csrf || req.headers.get("x-nestfind-csrf") !== csrf) {
        return seal(
          NextResponse.json({ detail: "CSRF validation failed." }, { status: 403 }),
          true,
        );
      }
    }
  }

  const headers = new Headers();
  for (const name of ["accept", "content-type", "content-length"]) {
    const value = req.headers.get(name);
    if (value) headers.set(name, value);
  }
  const forwarding = forwardingFor(req);
  applyForwardingHeaders(headers, forwarding);
  let body: BodyInit | undefined;
  if (req.method !== "GET" && req.method !== "HEAD") {
    if (authPath === "auth/refresh" || authPath === "auth/logout") {
      headers.set("content-type", "application/json");
      headers.delete("content-length");
      body = JSON.stringify({ refresh: refresh || "" });
    } else {
      try {
        body = await limitedRequestBody(req);
      } catch (error) {
        const detail = error instanceof ProxyInputError ? error.message : "Invalid request body.";
        return seal(NextResponse.json({ detail }, { status: 413 }), sensitiveExchange());
      }
    }
  }

  const graceCookie = authPath === "auth/login" ? cookieStore.get(LOGIN_GRACE_COOKIE)?.value : undefined;
  const requestUpstream = (bearer?: string) => {
    const upstreamHeaders = new Headers(headers);
    if (graceCookie) upstreamHeaders.set(LOGIN_GRACE_HEADER, graceCookie);
    if (bearer && !AUTH_TOKEN_PATHS.has(authPath) && authPath !== REGISTER_PATH) {
      upstreamHeaders.set("authorization", `Bearer ${bearer}`);
    }
    return fetch(`${API_ORIGIN}/api/${withSlash}${incoming.search}`, {
      method: req.method,
      headers: upstreamHeaders,
      body,
      redirect: "manual",
    });
  };

  let upstream = await requestUpstream(access);
  let rotatedSession: AuthPayload | null = null;
  // The bounded request body above is replayable. A 401 means Django rejected
  // credentials before the view performs work, so one refresh/retry is safe.
  if (
    upstream.status === 401 &&
    refresh &&
    !AUTH_TOKEN_PATHS.has(authPath) &&
    authPath !== REGISTER_PATH
  ) {
    const refreshed = await refreshSession(refresh, forwarding);
    if (refreshed.status === "misconfigured") {
      // Keep the cookies: a deployment fault must not log the user out.
      return seal(
        NextResponse.json({ detail: "Session refresh is temporarily unavailable." }, { status: 502 }),
        true,
      );
    }
    if (refreshed.status === "ok") {
      rotatedSession = refreshed.payload;
      upstream = await requestUpstream(rotatedSession.access);
    }
  }
  const refreshFailed =
    upstream.status === 401 &&
    Boolean(refresh) &&
    !rotatedSession &&
    !AUTH_TOKEN_PATHS.has(authPath) &&
    authPath !== REGISTER_PATH;

  if (AUTH_TOKEN_PATHS.has(authPath)) {
    let payload: AuthPayload = {};
    try {
      payload = (await upstream.json()) as typeof payload;
    } catch {
      return seal(
        NextResponse.json(
          { detail: "Authentication upstream returned an invalid response." },
          { status: 502 },
        ),
        true,
      );
    }
    // JWTs must never be returned to JavaScript: they are HttpOnly cookies only.
    const safePayload = { ...payload };
    delete safePayload.access;
    delete safePayload.refresh;
    const { user } = safePayload;
    delete safePayload.user;
    const response = NextResponse.json(user ? { user } : safePayload, { status: upstream.status });
    if (upstream.ok) setSessionCookies(response, payload, csrf);
    // The grace value is single-use, but only an evaluated attempt (200 or 400)
    // consumes it; a 429 or 5xx leaves it for a retry (PR-9.69, NF-SEC-073).
    if (graceCookie && shouldClearLoginGrace(upstream.status)) {
      response.cookies.set(LOGIN_GRACE_COOKIE, "", {
        ...loginGraceCookieOptions(process.env.NODE_ENV === "production"),
        maxAge: 0,
        path: LOGIN_GRACE_PATH,
      });
    }
    if (!upstream.ok) {
      response.cookies.delete(ACCESS_COOKIE);
      response.cookies.delete(REFRESH_COOKIE);
      response.cookies.delete(CSRF_COOKIE);
    }
    return seal(response, true);
  }

  if (authPath === RESET_CONFIRM_PATH && upstream.ok) {
    let payload: unknown = {};
    try {
      payload = await upstream.json();
    } catch {
      return seal(
        NextResponse.json({ detail: "Password reset upstream returned an invalid response." }, { status: 502 }),
        true,
      );
    }
    const { safe, grace } = splitLoginGrace(payload);
    const response = NextResponse.json(safe, { status: upstream.status });
    if (grace) {
      response.cookies.set(
        LOGIN_GRACE_COOKIE,
        grace,
        loginGraceCookieOptions(process.env.NODE_ENV === "production"),
      );
    }
    return seal(response, true);
  }

  if (SESSION_UNSAFE_PATHS.has(authPath)) {
    const response = new NextResponse(null, { status: upstream.status });
    response.cookies.delete(ACCESS_COOKIE);
    response.cookies.delete(REFRESH_COOKIE);
    response.cookies.delete(CSRF_COOKIE);
    return seal(response, true);
  }

  const response = new NextResponse(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: forwardedResponseHeaders(upstream),
  });
  const clearSession =
    (upstream.ok && CLEAR_SESSION_ON_SUCCESS_PATHS.has(authPath)) || refreshFailed;
  if (clearSession) {
    response.cookies.delete(ACCESS_COOKIE);
    response.cookies.delete(REFRESH_COOKIE);
    response.cookies.delete(CSRF_COOKIE);
  }
  if (rotatedSession && !clearSession) setSessionCookies(response, rotatedSession, csrf);
  const upstreamCache = upstream.headers.get("cache-control");
  return seal(response, sensitiveExchange(upstreamCache) || clearSession || Boolean(rotatedSession));
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const OPTIONS = proxy;
