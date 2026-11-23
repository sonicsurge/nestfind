/** Cache policy for browser-facing BFF responses. Shared with the node tests. */

export function isSensitiveBffExchange({
  hadSession = false,
  authPath = "",
  media = false,
  upstreamCacheControl = "",
} = {}) {
  if (media || hadSession) return true;
  if (authPath === "auth" || authPath.startsWith("auth/")) return true;
  const value = String(upstreamCacheControl || "").toLowerCase();
  return value.includes("no-store") || value.includes("private");
}

export function sealCacheHeaders(headers, sensitive) {
  if (sensitive) {
    headers.set("cache-control", "private, no-store");
    headers.set("pragma", "no-cache");
  }
  return headers;
}
