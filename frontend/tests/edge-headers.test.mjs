/**
 * PR-9.50 — Edge header hardening
 *
 * Reproducing checks for FE-14:
 *   1. BFF must forward `content-security-policy` and `x-content-type-options`
 *      from upstream Django for private stream responses.
 *   2. Nginx template configs must include security headers in the /static/
 *      location block (nginx inheritance bug).
 *   3. Nginx template CSP must not contain 'unsafe-inline' in script-src.
 *   4. Nonce-based CSP helper must produce a valid single-use nonce header.
 *
 * Tests 1 and 4 are unit tests of the forwarded-headers list and the
 * middleware CSP generator. Tests 2 and 3 inspect the config template files.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { FORWARDED_RESPONSE_HEADER_NAMES } from "../lib/forwarded-response-headers.mjs";
import { buildCspHeader } from "../lib/csp-nonce.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(__dirname, "../../");

// ---------------------------------------------------------------------------
// 1. BFF forwarded-header list
// ---------------------------------------------------------------------------

test("forwardedResponseHeaders list includes content-security-policy", () => {
  assert.ok(
    FORWARDED_RESPONSE_HEADER_NAMES.includes("content-security-policy"),
    "content-security-policy must be forwarded so private streams keep Django's sandbox CSP",
  );
});

test("forwardedResponseHeaders list includes x-content-type-options", () => {
  assert.ok(
    FORWARDED_RESPONSE_HEADER_NAMES.includes("x-content-type-options"),
    "x-content-type-options must be forwarded so private streams keep Django's nosniff",
  );
});

test("forwardedResponseHeaders still includes the original five headers", () => {
  for (const name of ["content-type", "content-length", "cache-control", "etag", "content-disposition"]) {
    assert.ok(
      FORWARDED_RESPONSE_HEADER_NAMES.includes(name),
      `${name} must remain in the forwarded-headers list`,
    );
  }
});

// ---------------------------------------------------------------------------
// 2. Nonce-based CSP helper
// ---------------------------------------------------------------------------

test("buildCspHeader returns a string containing the supplied nonce", () => {
  const nonce = "abc123def456";
  const header = buildCspHeader(nonce);
  assert.ok(
    header.includes(`'nonce-${nonce}'`),
    "CSP header must include the supplied nonce in script-src",
  );
});

test("buildCspHeader does not contain 'unsafe-inline' in script-src", () => {
  const header = buildCspHeader("test-nonce");
  // Pull just the script-src directive so we don't accidentally match
  // style-src which intentionally keeps 'unsafe-inline'.
  const scriptSrc = header
    .split(";")
    .map((d) => d.trim())
    .find((d) => d.startsWith("script-src"));
  assert.ok(scriptSrc, "CSP must contain a script-src directive");
  assert.ok(
    !scriptSrc.includes("'unsafe-inline'"),
    `script-src must not contain 'unsafe-inline'; got: ${scriptSrc}`,
  );
});

test("buildCspHeader produces a different CSP for each nonce", () => {
  const csp1 = buildCspHeader("nonce-aaaa");
  const csp2 = buildCspHeader("nonce-bbbb");
  assert.notEqual(csp1, csp2);
});

// ---------------------------------------------------------------------------
// 3. Nginx template: CSP must not have 'unsafe-inline' in script-src
// ---------------------------------------------------------------------------

function readTemplate(relPath) {
  return readFileSync(join(repoRoot, relPath), "utf8");
}

function extractScriptSrc(cspValue) {
  return cspValue
    .split(";")
    .map((d) => d.trim())
    .find((d) => d.startsWith("script-src"));
}

test("nestfind.conf.template: script-src does not contain 'unsafe-inline'", () => {
  const conf = readTemplate("deploy/nginx/nestfind.conf.template");
  // Find all CSP header values in the config.
  const matches = [...conf.matchAll(/Content-Security-Policy\s+"([^"]+)"/g)];
  assert.ok(matches.length > 0, "nestfind.conf.template must define at least one CSP header");
  for (const [, cspValue] of matches) {
    const scriptSrc = extractScriptSrc(cspValue);
    if (scriptSrc) {
      assert.ok(
        !scriptSrc.includes("'unsafe-inline'"),
        `nestfind.conf.template: script-src must not contain 'unsafe-inline'; got: ${scriptSrc}`,
      );
    }
  }
});

test("nestfind-quick-tunnel.conf.template: script-src does not contain 'unsafe-inline'", () => {
  const conf = readTemplate("deploy/qemu/nginx/nestfind-quick-tunnel.conf.template");
  const matches = [...conf.matchAll(/Content-Security-Policy\s+"([^"]+)"/g)];
  assert.ok(matches.length > 0, "quick-tunnel template must define at least one CSP header");
  for (const [, cspValue] of matches) {
    const scriptSrc = extractScriptSrc(cspValue);
    if (scriptSrc) {
      assert.ok(
        !scriptSrc.includes("'unsafe-inline'"),
        `nestfind-quick-tunnel.conf.template: script-src must not contain 'unsafe-inline'; got: ${scriptSrc}`,
      );
    }
  }
});

// ---------------------------------------------------------------------------
// 4. Nginx template: /static/ block must include the security-headers snippet
// ---------------------------------------------------------------------------

test("security-headers.conf.template exists", () => {
  // Will throw if the file is absent.
  const snippet = readTemplate("deploy/nginx/security-headers.conf.template");
  assert.ok(snippet.includes("Strict-Transport-Security"), "snippet must contain HSTS");
  assert.ok(snippet.includes("X-Frame-Options"), "snippet must contain XFO");
  assert.ok(snippet.includes("Cross-Origin-Opener-Policy"), "snippet must contain COOP");
});

test("nestfind.conf.template: /static/ block includes the security-headers snippet", () => {
  const conf = readTemplate("deploy/nginx/nestfind.conf.template");
  // Isolate the /static/ location block.
  const staticBlock = conf.match(/location\s+\^\~\s+\/static\/\s*\{([^}]+)\}/s)?.[1] ?? "";
  assert.ok(
    staticBlock.includes("security-headers"),
    "nestfind.conf.template: /static/ location must include the security-headers snippet",
  );
  // The original HSTS header must NOT appear inline in the static block
  // (it should come from the include).
  assert.ok(
    !staticBlock.includes("add_header Strict-Transport-Security"),
    "/static/ block must not duplicate HSTS inline; use the include",
  );
});

test("nestfind-quick-tunnel.conf.template: /static/ block includes the security-headers snippet", () => {
  const conf = readTemplate("deploy/qemu/nginx/nestfind-quick-tunnel.conf.template");
  const staticBlock = conf.match(/location\s+\^\~\s+\/static\/\s*\{([^}]+)\}/s)?.[1] ?? "";
  assert.ok(
    staticBlock.includes("security-headers"),
    "quick-tunnel template: /static/ location must include the security-headers snippet",
  );
});
