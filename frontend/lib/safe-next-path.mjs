/**
 * Same-origin post-auth redirect target (PR-9.38, FE-02).
 *
 * Rejects ASCII control characters (the WHATWG URL parser strips TAB/LF/CR, so
 * "/\t/evil.example" would otherwise become "//evil.example") and backslashes,
 * then resolves against the app origin and requires the origin to be unchanged.
 * Returns null when there is no origin (server render) so callers fall back to
 * the role home.
 */
export function safeNextPath(next, origin = globalThis.window?.location?.origin) {
  if (!next || typeof next !== "string" || !origin) return null;
  if (!next.startsWith("/")) return null;
  if (/[\u0000-\u001F\u007F\\]/.test(next)) return null;
  let url;
  try {
    url = new URL(next, origin);
  } catch {
    return null;
  }
  if (url.origin !== origin) return null;
  return url.pathname + url.search + url.hash;
}
