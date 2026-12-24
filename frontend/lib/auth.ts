import { apiUrl } from "@/lib/api";
import { protectedRestoreAction } from "@/lib/protected-history-policy.mjs";

export type Role = "seeker" | "student" | "poster" | "scout" | "admin";
export type PosterType = "landlord" | "agent";

export type AuthUser = {
  id: string;
  email: string;
  role: Role;
  poster_type: PosterType | null;
  is_verified_poster: boolean;
  is_student_verified: boolean;
  university_id: string | null;
  phone: string;
  created_at: string;
};

export type AuthTokens = {
  user: AuthUser;
};

let currentUser: AuthUser | null = null;
let authChannel: BroadcastChannel | null = null;
let authSyncBound = false;
/** Counts sign-ins and sign-outs, so that a slow answer cannot undo a newer one. */
let authEpoch = 0;

/** Dispatched on storeAuth / clearAuth so mounted chrome can refresh without a remount. */
export const AUTH_CHANGE_EVENT = "nestfind-auth-change";

/** Set by RequireAuth before hard-nav to `/`; consumed by OpenLoginOnHome. */
export const OPEN_LOGIN_STORAGE_KEY = "nestfind.openLogin";

function isBrowser(): boolean {
  return typeof window !== "undefined";
}

function getAuthChannel(): BroadcastChannel | null {
  if (!isBrowser() || typeof BroadcastChannel === "undefined") return null;
  authChannel ??= new BroadcastChannel("nestfind-auth");
  return authChannel;
}

function notifyThisTab(): void {
  if (isBrowser()) window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
}

/** For sign-in and sign-out only: each message makes every other tab ask the server. */
function notifyAllTabs(): void {
  authEpoch += 1;
  notifyThisTab();
  getAuthChannel()?.postMessage({ type: "changed" });
}

export function getAccessToken(): string | null {
  // Credentials live only in HttpOnly BFF cookies. This compatibility marker
  // lets older call sites make a same-origin request; the BFF discards it.
  return isBrowser() ? "bff-cookie-session" : null;
}

export function getRefreshToken(): string | null {
  return null;
}

export function getStoredUser(): AuthUser | null {
  return currentUser;
}

export function storeAuth(payload: AuthTokens): void {
  currentUser = payload.user;
  notifyAllTabs();
}

export function clearAuth(): void {
  currentUser = null;
  if (isBrowser()) {
    // Remove credentials kept in browser storage by the earliest versions.
    localStorage.removeItem("nestfind_access");
    localStorage.removeItem("nestfind_refresh");
    localStorage.removeItem("nestfind_user");
  }
  notifyAllTabs();
}

export function csrfHeaders(): Record<string, string> {
  if (!isBrowser()) return {};
  const csrf = document.cookie
    .split("; ")
    .find((entry) => entry.startsWith("nestfind_csrf="))
    ?.split("=", 2)[1];
  return csrf ? { "X-Nestfind-CSRF": decodeURIComponent(csrf) } : {};
}

/** True when this browser holds a session, even if this tab does not know the user yet. */
export function hasSession(): boolean {
  return "X-Nestfind-CSRF" in csrfHeaders();
}

export function dashboardPathForRole(role: Role): string {
  switch (role) {
    case "student":
      return "/dashboard/student";
    case "poster":
      return "/dashboard/poster";
    case "scout":
      return "/dashboard/scout";
    case "admin":
      return "/dashboard/admin";
    case "seeker":
      return "/dashboard/seeker";
    default:
      return "/dashboard/seeker";
  }
}

/** Role gated by a `/dashboard/{role}` path prefix, or null if the path is not role-gated. */
export function roleRequiredForPath(path: string): Role | null {
  if (path.startsWith("/dashboard/student")) return "student";
  if (path.startsWith("/dashboard/poster")) return "poster";
  if (path.startsWith("/dashboard/scout")) return "scout";
  if (path.startsWith("/dashboard/admin")) return "admin";
  if (path.startsWith("/dashboard/seeker")) return "seeker";
  return null;
}

/**
 * Resolve post-login / already-signed-in destination.
 * Never send a signed-in user into another role's dashboard via `next=` (avoids login↔RequireAuth loops).
 */
export function resolveAuthNextPath(
  userRole: Role,
  nextPath: string | null | undefined,
): string {
  if (!nextPath) return dashboardPathForRole(userRole);
  const required = roleRequiredForPath(nextPath);
  if (required && required !== userRole) {
    return dashboardPathForRole(userRole);
  }
  return nextPath;
}

type ApiErrorBody = {
  detail?: string | string[];
  non_field_errors?: string[];
  [key: string]: unknown;
};

export function formatApiError(body: ApiErrorBody | null, fallback: string): string {
  if (!body) return fallback;
  if (typeof body.detail === "string") return body.detail;
  if (Array.isArray(body.detail)) return body.detail.join(" ");
  if (body.non_field_errors?.length) return body.non_field_errors.join(" ");
  for (const value of Object.values(body)) {
    if (Array.isArray(value) && value.length && typeof value[0] === "string") {
      return value.join(" ");
    }
  }
  return fallback;
}

async function parseJson(res: Response): Promise<ApiErrorBody | null> {
  try {
    return (await res.json()) as ApiErrorBody;
  } catch {
    return null;
  }
}

/**
 * Revalidate the cookie session against `/auth/me/`.
 * Clears local auth when the BFF session is gone so peer tabs converge.
 * A successful check stays in this tab. Announcing it would make the other tabs
 * check and announce as well, without end.
 */
export async function revalidateSession(): Promise<AuthUser | null> {
  const epoch = authEpoch;
  try {
    const me = await fetchMe();
    if (epoch !== authEpoch) return currentUser;
    currentUser = me;
    notifyThisTab();
    return me;
  } catch (error) {
    if (epoch !== authEpoch || !(error instanceof SessionEnded)) {
      return currentUser;
    }
    if (currentUser !== null) {
      clearAuth();
    } else {
      notifyThisTab();
    }
    return null;
  }
}

/**
 * Bind once: BroadcastChannel peers + focus/visibility revalidate `/auth/me/`.
 * Safe to call from multiple mounted trees.
 */
export function ensureAuthCrossTabSync(): void {
  if (!isBrowser() || authSyncBound) return;
  authSyncBound = true;

  const channel = getAuthChannel();
  channel?.addEventListener("message", () => {
    void revalidateSession();
  });

  const onForeground = () => {
    if (document.visibilityState === "hidden") return;
    void revalidateSession();
  };
  window.addEventListener("focus", onForeground);
  document.addEventListener("visibilitychange", onForeground);
  window.addEventListener("pageshow", (event) => {
    const action = protectedRestoreAction({
      type: "pageshow",
      persisted: event.persisted,
    });
    if (!action.conceal) return;
    clearAuth();
    void revalidateSession();
  });
}

export async function register(input: {
  email: string;
  password: string;
  role: "seeker" | "student" | "poster";
  poster_type?: PosterType;
  phone?: string;
}): Promise<{ detail: string }> {
  const res = await fetch(apiUrl(`/api/v1/auth/register/`), {
    method: "POST",
    headers: {
      ...csrfHeaders(),
      "Content-Type": "application/json",
    },
    credentials: "same-origin",
    body: JSON.stringify(input),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Registration failed."));
  }
  return {
    detail:
      typeof body?.detail === "string"
        ? body.detail
        : "If this email can be registered, you can sign in once the account is ready.",
  };
}

export async function login(
  email: string,
  password: string,
  oneTimeToken?: string,
): Promise<AuthTokens> {
  const res = await fetch(apiUrl(`/api/v1/auth/login/`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(oneTimeToken ? { email, password, one_time_token: oneTimeToken } : { email, password }),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Invalid email or password."));
  }
  return body as unknown as AuthTokens;
}

/** The server answered that nobody is signed in. A failed connection is not that. */
class SessionEnded extends Error {}

export async function fetchMe(): Promise<AuthUser> {
  const res = await fetch(apiUrl(`/api/v1/auth/me/`), {
    credentials: "same-origin",
  });
  const body = await parseJson(res);
  if (!res.ok) {
    const message = formatApiError(body, "Not authenticated.");
    throw res.status === 401 ? new SessionEnded(message) : new Error(message);
  }
  return body as unknown as AuthUser;
}

export async function logout(options?: { redirect?: boolean }): Promise<void> {
  try {
    await fetch(apiUrl(`/api/v1/auth/logout/`), {
      method: "POST",
      headers: { ...csrfHeaders(), "Content-Type": "application/json" },
      credentials: "same-origin",
    });
  } catch {
    // Clear in-memory state even if the BFF is unavailable.
  }
  clearAuth();
  const action = protectedRestoreAction({ type: "logout" });
  if (options?.redirect !== false && isBrowser() && action.navigate) {
    window.location.replace(action.navigate);
  }
}

export async function eraseAccount(password: string): Promise<void> {
  const res = await fetch(apiUrl(`/api/v1/auth/erasure/`), {
    method: "POST",
    headers: { ...csrfHeaders(), "Content-Type": "application/json" },
    credentials: "same-origin",
    body: JSON.stringify({ password, confirm: true }),
  });
  if (!res.ok) {
    const body = await parseJson(res);
    throw new Error(formatApiError(body, "Could not erase this account."));
  }
  clearAuth();
  if (isBrowser()) window.location.assign("/");
}

export async function requestPasswordReset(email: string): Promise<string> {
  const res = await fetch(apiUrl(`/api/v1/auth/password-reset/`), {
    method: "POST",
    headers: {
      ...csrfHeaders(),
      "Content-Type": "application/json",
    },
    credentials: "same-origin",
    body: JSON.stringify({ email }),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not request password reset."));
  }
  return typeof body?.detail === "string"
    ? body.detail
    : "If an account exists for that email, password reset instructions have been sent.";
}

export async function confirmPasswordReset(input: {
  uid: string;
  token: string;
  password: string;
}): Promise<void> {
  const res = await fetch(apiUrl(`/api/v1/auth/password-reset/confirm/`), {
    method: "POST",
    headers: {
      ...csrfHeaders(),
      "Content-Type": "application/json",
    },
    credentials: "same-origin",
    body: JSON.stringify(input),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not reset password."));
  }
}
