import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { API_ORIGIN } from "@/lib/api";

type Ctx = { params: Promise<{ path: string[] }> };

const ACCESS_COOKIE = "nestfind_access";
const REFRESH_COOKIE = "nestfind_refresh";
const CSRF_COOKIE = "nestfind_csrf";
const AUTH_TOKEN_PATHS = new Set(["auth/login", "auth/register", "auth/refresh"]);
const SESSION_UNSAFE_PATHS = new Set(["auth/logout"]);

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

async function refreshSession(refresh: string): Promise<AuthPayload | null> {
  const response = await fetch(`${API_ORIGIN}/api/v1/auth/refresh/`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ refresh }),
    redirect: "manual",
  });
  if (!response.ok) return null;
  try {
    const payload = (await response.json()) as AuthPayload;
    return payload.access && payload.refresh ? payload : null;
  } catch {
    return null;
  }
}

async function proxy(req: Request, ctx: Ctx): Promise<Response> {
  const { path } = await ctx.params;
  const incoming = new URL(req.url);
  // Django CommonMiddleware expects a trailing slash on API routes. Proxy path
  // canonicalisation and resource bounds are added separately in PR-9.4.
  const joined = path.join("/");
  const withSlash = joined.endsWith("/") ? joined : `${joined}/`;
  const authPath = joined.replace(/^v1\//, "").replace(/\/$/, "");
  const cookieStore = await cookies();
  const access = cookieStore.get(ACCESS_COOKIE)?.value;
  const refresh = cookieStore.get(REFRESH_COOKIE)?.value;
  const csrf = cookieStore.get(CSRF_COOKIE)?.value;

  if (isUnsafe(req.method)) {
    const origin = req.headers.get("origin");
    if (origin && origin !== incoming.origin) {
      return NextResponse.json({ detail: "Cross-origin request denied." }, { status: 403 });
    }
    if ((access || refresh) && !AUTH_TOKEN_PATHS.has(authPath)) {
      if (!csrf || req.headers.get("x-nestfind-csrf") !== csrf) {
        return NextResponse.json({ detail: "CSRF validation failed." }, { status: 403 });
      }
    }
  }

  const headers = new Headers();
  for (const name of ["accept", "content-type", "content-length"]) {
    const value = req.headers.get(name);
    if (value) headers.set(name, value);
  }
  let body: BodyInit | undefined;
  if (req.method !== "GET" && req.method !== "HEAD") {
    if (authPath === "auth/refresh" || SESSION_UNSAFE_PATHS.has(authPath)) {
      headers.set("content-type", "application/json");
      headers.delete("content-length");
      body = JSON.stringify({ refresh: refresh || "" });
    } else {
      body = await req.arrayBuffer();
    }
  }

  const requestUpstream = (bearer?: string) => {
    const upstreamHeaders = new Headers(headers);
    if (bearer && !AUTH_TOKEN_PATHS.has(authPath)) {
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
  // The buffered request body is replayable. A 401 means Django rejected
  // credentials before the view performs work, so one refresh/retry is safe.
  if (upstream.status === 401 && refresh && !AUTH_TOKEN_PATHS.has(authPath)) {
    rotatedSession = await refreshSession(refresh);
    if (rotatedSession) upstream = await requestUpstream(rotatedSession.access);
  }

  if (AUTH_TOKEN_PATHS.has(authPath)) {
    let payload: AuthPayload = {};
    try {
      payload = (await upstream.json()) as typeof payload;
    } catch {
      return NextResponse.json(
        { detail: "Authentication upstream returned an invalid response." },
        { status: 502 },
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
    return response;
  }

  if (SESSION_UNSAFE_PATHS.has(authPath)) {
    const response = new NextResponse(null, { status: upstream.status });
    response.cookies.delete(ACCESS_COOKIE);
    response.cookies.delete(REFRESH_COOKIE);
    response.cookies.delete(CSRF_COOKIE);
    return response;
  }

  const outHeaders = new Headers(upstream.headers);
  outHeaders.delete("transfer-encoding");
  outHeaders.delete("connection");
  const response = new NextResponse(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: outHeaders,
  });
  if (rotatedSession) setSessionCookies(response, rotatedSession, csrf);
  return response;
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const OPTIONS = proxy;
