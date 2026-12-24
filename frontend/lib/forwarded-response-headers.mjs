/**
 * Names of upstream Django response headers forwarded to the browser.
 *
 * Keep in sync with proxy-security.ts forwardedResponseHeaders.
 * This module exists as .mjs so unit tests can import it without TypeScript
 * compilation.
 *
 * PR-9.50 adds content-security-policy (for Django's sandbox on private
 * media streams) and x-content-type-options (nosniff).
 */
export const FORWARDED_RESPONSE_HEADER_NAMES = Object.freeze([
  "content-type",
  "content-length",
  "cache-control",
  "etag",
  "content-disposition",
  // Private media streams set Content-Security-Policy: sandbox.
  // Forward it so the browser enforces the sandbox restriction end-to-end.
  "content-security-policy",
  // Django sets X-Content-Type-Options: nosniff on all responses.
  // Forward it so the BFF response carries the same protection.
  "x-content-type-options",
]);
