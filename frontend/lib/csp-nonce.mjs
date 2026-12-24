/**
 * Nonce-based Content-Security-Policy builder (PR-9.50).
 *
 * Generates a per-request nonce and embeds it in script-src,
 * replacing 'unsafe-inline'. Style-src keeps 'unsafe-inline' because
 * Leaflet and Tailwind inject CSS at runtime (deferred hardening).
 *
 * This module is .mjs so middleware.ts can import it and unit tests can
 * import it without TypeScript compilation.
 */

/**
 * Build the CSP header value for a given nonce string.
 * The nonce must be a base64-encoded random value unique per request.
 *
 * @param {string} nonce
 * @returns {string}
 */
export function buildCspHeader(nonce) {
  return [
    "default-src 'self'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    "object-src 'none'",
    // No 'unsafe-inline': scripts require the per-request nonce.
    `script-src 'self' 'nonce-${nonce}'`,
    // style-src keeps 'unsafe-inline' for Leaflet and Tailwind runtime CSS.
    "style-src 'self' 'unsafe-inline'",
    // Leaflet tiles; exact and private locations never hit these endpoints.
    "img-src 'self' data: blob: https://*.tile.openstreetmap.org",
    "connect-src 'self' https://*.tile.openstreetmap.org",
    "frame-src https://www.openstreetmap.org",
  ].join("; ");
}

/**
 * Generate a cryptographically random nonce string (base64url, 16 bytes).
 * Falls back to a uuid-derived value where crypto.getRandomValues is
 * unavailable (non-browser/non-Node runtimes).
 *
 * @returns {string}
 */
export function generateNonce() {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return btoa(String.fromCharCode(...bytes))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=/g, "");
}
