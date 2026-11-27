/**
 * Same-origin post-auth redirect target (PR-9.38, PR-9.53, FE-02).
 *
 * Rejects ASCII control characters (the WHATWG URL parser strips TAB/LF/CR, so
 * "/\t/evil.example" would otherwise become "//evil.example") and backslashes,
 * rejects dot segments (including percent-encoded variants: %2e, %2f, %5c) to
 * prevent open-redirect via URL normalisation (PR-9.53), then resolves against
 * the app origin and requires both the origin and the resolved pathname to be
 * unambiguous.  Returns null when there is no origin (server render) so callers
 * fall back to the role home.
 */

/**
 * Return true when the raw path contains a dot segment, including when dots or
 * slashes are percent-encoded (%2e, %2E, %2f, %2F, %5c, %5C).
 *
 * "/.//evil.example" and "/%2e//evil.example" both decode to a path with /./
 * which the WHATWG URL parser normalises to "//evil.example".  Next.js then
 * treats that as a protocol-relative URL and routes off-origin.
 */
function hasDotSegment(path) {
  const decoded = path
    .replace(/%2[eE]/g, ".")
    .replace(/%2[fF]/g, "/")
    .replace(/%5[cC]/g, "/");
  // Matches  /./  /../  trailing /.  trailing /..
  return /\/\.\.?(\/|$)/.test(decoded);
}

export function safeNextPath(next, origin = globalThis.window?.location?.origin) {
  if (!next || typeof next !== "string" || !origin) return null;
  if (!next.startsWith("/")) return null;
  if (/[\u0000-\u001F\u007F\\]/.test(next)) return null;
  // Reject dot segments (including percent-encoded forms) before URL parsing.
  if (hasDotSegment(next)) return null;
  let url;
  try {
    url = new URL(next, origin);
  } catch {
    return null;
  }
  if (url.origin !== origin) return null;
  // Defence-in-depth: reject a resolved pathname starting with "//" —
  // Next.js treats it as a protocol-relative URL and would route off-origin.
  if (url.pathname.startsWith("//")) return null;
  return url.pathname + url.search + url.hash;
}
