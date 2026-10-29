/** Absolute origin used by Next.js rewrites (server) and non-browser callers. */
export const API_ORIGIN =
  process.env.API_ORIGIN?.replace(/\/$/, "") ??
  // Compatibility for existing local setups. Production uses the server-only
  // API_ORIGIN variable so the browser bundle never needs a backend address.
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ??
  "http://127.0.0.1:8000";

/**
 * Browser calls go same-origin (`/api/...`) so Next can proxy to Django.
 * Non-browser callers use the absolute API origin.
 */
export function getApiBase(): string {
  if (typeof window !== "undefined") return "";
  return API_ORIGIN;
}

/** Build a full request URL from an absolute API path (e.g. `/api/v1/listings/`). */
export function apiUrl(path: string): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${getApiBase()}${normalized}`;
}

export const NETWORK_ERROR_MESSAGE =
  "Cannot reach the Nestfind API. Start Django on port 8000, then retry.";

export function isNetworkError(err: unknown): boolean {
  if (!(err instanceof Error)) return false;
  if (err instanceof TypeError) return true;
  return /failed to fetch|networkerror|load failed|network request failed/i.test(
    err.message,
  );
}

export function toUserFacingFetchError(
  err: unknown,
  fallback: string,
): string {
  if (isNetworkError(err)) return NETWORK_ERROR_MESSAGE;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}
