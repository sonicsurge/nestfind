/**
 * PR-9.52 — CSP nonce hydration check
 *
 * Reproducing test for NF-SEC-058 / FE-14 (re-opened):
 * On a production Next.js build, every inline <script> tag emitted by
 * Next.js must carry a nonce= attribute matching the nonce in the per-request
 * Content-Security-Policy response header.
 *
 * The root cause (before PR-9.52): Next.js reads the nonce from the *request*
 * header `Content-Security-Policy` (app-render.js:108), but the PR-9.50
 * middleware only set that header on the *response*. So Next's bootstrap
 * scripts never received a nonce, triggering 7 CSP violations on /login and
 * leaving the page blank in Chromium.
 *
 * This test starts `next start` against the production build in .next/ and
 * fetches /login twice. It asserts:
 *
 *   1. The response has a Content-Security-Policy header with a nonce in
 *      script-src.
 *   2. At least one inline <script> tag (no src=) is present in the HTML.
 *   3. Every inline <script> carries nonce="{nonce}" matching the header.
 *   4. Two consecutive requests return different nonces (per-request entropy).
 *   5. script-src does not contain 'unsafe-inline'.
 *
 * Run after `npm run build`. The test fails fast when .next/ is absent.
 *
 * Network fonts: Google Fonts are loaded at build time by next/font/google.
 * No stub is added here; if CI lacks network access the test runner or the
 * build step will fail before reaching this file.
 */

import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { spawn } from "node:child_process";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const frontendDir = join(__dirname, "..");
const nextBuildDir = join(frontendDir, ".next");

// Dedicated loopback port that is unlikely to conflict with the dev server.
const PORT = 3997;
const BASE_URL = `http://127.0.0.1:${PORT}`;

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const CSP_NONCE_SOURCE_REGEX = /nonce-([A-Za-z0-9+/_-]+=*)/;

/**
 * Extract the nonce value from the script-src directive of a CSP header.
 * Returns null when the header is absent or contains no nonce token.
 *
 * @param {string|null} csp
 * @returns {string|null}
 */
function extractNonceFromCsp(csp) {
  if (!csp) return null;
  const scriptSrc = csp
    .split(";")
    .map((d) => d.trim())
    .find((d) => d.startsWith("script-src"));
  if (!scriptSrc) return null;
  for (const token of scriptSrc.split(/\s+/).slice(1)) {
    const m = token.match(CSP_NONCE_SOURCE_REGEX);
    if (m) return m[1];
  }
  return null;
}

/**
 * Return all inline <script> tags (those without a src= attribute) from html.
 * Returns an array of opening-tag strings, e.g. ['<script>', '<script nonce="...">'].
 *
 * @param {string} html
 * @returns {string[]}
 */
function findInlineScriptTags(html) {
  const tags = [];
  for (const [tag, attrs] of html.matchAll(/<script\b([^>]*)>/gi)) {
    if (!/src\s*=/i.test(attrs)) {
      tags.push(tag);
    }
  }
  return tags;
}

// ---------------------------------------------------------------------------
// Server lifecycle
// ---------------------------------------------------------------------------

/** @type {import("node:child_process").ChildProcess|null} */
let serverProcess = null;

before(async () => {
  assert.ok(
    existsSync(nextBuildDir),
    ".next/ build directory must exist — run `npm run build` before `npm run test:security`",
  );

  await new Promise((resolve, reject) => {
    serverProcess = spawn(
      "node_modules/.bin/next",
      ["start", "--hostname", "127.0.0.1", "--port", String(PORT)],
      {
        cwd: frontendDir,
        env: {
          ...process.env,
          NODE_ENV: "production",
          // Point the BFF at an unused loopback address so it fails fast
          // rather than hanging on a backend connection.
          API_ORIGIN: "http://127.0.0.1:19999",
          NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL: "privacy-ci@nestfind.example.ke",
        },
        stdio: ["ignore", "pipe", "pipe"],
      },
    );

    let started = false;
    const handleOutput = (chunk) => {
      const text = chunk.toString();
      // Next 15 prints "Local: http://127.0.0.1:<port>" when the server is ready.
      if (!started && (text.includes("Local:") || text.includes("ready"))) {
        started = true;
        resolve();
      }
    };
    serverProcess.stdout.on("data", handleOutput);
    serverProcess.stderr.on("data", handleOutput);
    serverProcess.on("error", reject);
    serverProcess.on("exit", (code) => {
      if (!started) {
        reject(new Error(`next start exited early with code ${code}`));
      }
    });

    // Hard timeout: 30 s is enough for a cold production start.
    setTimeout(() => {
      if (!started) {
        reject(new Error("next start did not become ready within 30 s"));
      }
    }, 30_000);
  });

  // Brief stabilisation pause.
  await new Promise((r) => setTimeout(r, 500));
});

after(() => {
  if (serverProcess) {
    serverProcess.kill("SIGTERM");
    serverProcess = null;
  }
});

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

test("csp-hydration: /login CSP contains a per-request nonce in script-src", async () => {
  const res = await fetch(`${BASE_URL}/login`);
  const csp = res.headers.get("content-security-policy");
  assert.ok(csp, "/login must return a Content-Security-Policy response header");
  const nonce = extractNonceFromCsp(csp);
  assert.ok(
    nonce,
    `script-src in the CSP must contain a 'nonce-...' token; got: ${csp}`,
  );
});

test("csp-hydration: every inline <script> in /login carries the response nonce", async () => {
  const res = await fetch(`${BASE_URL}/login`);
  const csp = res.headers.get("content-security-policy");
  const nonce = extractNonceFromCsp(csp);
  assert.ok(nonce, "nonce must be present in CSP (covered by previous test)");

  const html = await res.text();
  const inlineTags = findInlineScriptTags(html);
  assert.ok(
    inlineTags.length > 0,
    "Next.js must emit at least one inline <script> for hydration",
  );

  const withNonce = inlineTags.filter((tag) =>
    tag.includes(`nonce="${nonce}"`),
  );
  assert.equal(
    withNonce.length,
    inlineTags.length,
    `All ${inlineTags.length} inline <script> tags must carry nonce="${nonce}" ` +
      `but only ${withNonce.length} do. ` +
      "This is the NF-SEC-058 reproducing failure: Next.js only reads the nonce " +
      "from the *request* Content-Security-Policy header, not the response header.",
  );
});

test("csp-hydration: two consecutive requests to /login return different nonces", async () => {
  const [res1, res2] = await Promise.all([
    fetch(`${BASE_URL}/login`),
    fetch(`${BASE_URL}/login`),
  ]);
  const nonce1 = extractNonceFromCsp(res1.headers.get("content-security-policy"));
  const nonce2 = extractNonceFromCsp(res2.headers.get("content-security-policy"));
  assert.ok(nonce1, "first request must return a nonce in the CSP header");
  assert.ok(nonce2, "second request must return a nonce in the CSP header");
  assert.notEqual(
    nonce1,
    nonce2,
    "each request must receive a unique nonce (per-request entropy required)",
  );
});

test("csp-hydration: script-src does not contain 'unsafe-inline'", async () => {
  const res = await fetch(`${BASE_URL}/login`);
  const csp = res.headers.get("content-security-policy");
  assert.ok(csp, "Content-Security-Policy header must be present");
  const scriptSrc = csp
    .split(";")
    .map((d) => d.trim())
    .find((d) => d.startsWith("script-src"));
  assert.ok(scriptSrc, "CSP must have a script-src directive");
  assert.ok(
    !scriptSrc.includes("'unsafe-inline'"),
    `script-src must not contain 'unsafe-inline'; got: ${scriptSrc}`,
  );
});
