/**
 * Router-resolution check for safeNextPath (PR-9.53 / FE-02).
 *
 * Ported from the round-1 audit's next_redirect_probe.mjs.  Exercises every
 * payload through safeNextPath and, when a value is accepted, verifies that
 * resolving addBasePath(value) against the app origin still stays on-origin —
 * the same check Next.js's router performs internally.
 *
 * Before PR-9.53 the three dot-segment payloads returned "//evil.example/…"
 * which addBasePath preserved, and new URL("//evil.example/…", loginHref)
 * resolved to https://evil.example (external).
 */

import assert from "node:assert/strict";
import { test } from "node:test";
import { createRequire } from "node:module";

import { safeNextPath } from "../lib/safe-next-path.mjs";

// Load addBasePath from Next.js distribution (CJS → ESM via createRequire).
const _require = createRequire(import.meta.url);
const { addBasePath } = _require("../node_modules/next/dist/client/add-base-path.js");

const LOCATION_HREF = "https://nestfind.test/login";
const ORIGIN = new URL(LOCATION_HREF).origin; // "https://nestfind.test"

/**
 * All payloads must be either rejected (safeNextPath returns null) or, if
 * accepted, must resolve to the app origin when addBasePath() + URL resolution
 * is applied — the same chain Next.js uses when navigating.
 */
const PAYLOADS = [
  // dot-segment attack variants (audit observations: returned "//evil.example/…")
  "/.//evil.example/pay",
  "/..//evil.example/pay",
  "/x/..//evil.example/pay",
  // already rejected by control-character guard (tab is stripped by WHATWG parser)
  "/\t/evil.example",
  // safe path — must be accepted and stay on-origin
  "/dashboard/seeker",
];

test("every payload is rejected or resolves to app origin via addBasePath", () => {
  for (const raw of PAYLOADS) {
    const next = safeNextPath(raw, ORIGIN);
    if (next === null) {
      // Rejected — safe.  Record for visibility.
      continue;
    }
    const resolved = new URL(addBasePath(next), LOCATION_HREF);
    assert.equal(
      resolved.origin,
      ORIGIN,
      `open redirect: safeNextPath(${JSON.stringify(raw)}) = ${JSON.stringify(next)} ` +
        `resolves to ${resolved.origin} via addBasePath`
    );
  }
});

test("dot-segment attack payloads are rejected", () => {
  const attacks = [
    "/.//evil.example/pay",
    "/..//evil.example/pay",
    "/x/..//evil.example/pay",
    "/%2e//evil.example",
    "/%2E%2E//evil.example",
    "/.%2f/evil.example",
  ];
  for (const raw of attacks) {
    assert.equal(
      safeNextPath(raw, ORIGIN),
      null,
      `expected safeNextPath to reject dot-segment payload ${JSON.stringify(raw)}`
    );
  }
});

test("/dashboard/seeker?tab=briefs#x is accepted and stays on-origin", () => {
  const path = "/dashboard/seeker?tab=briefs#x";
  const next = safeNextPath(path, ORIGIN);
  assert.equal(next, path, "safeNextPath must return the path unchanged");
  const resolved = new URL(addBasePath(next), LOCATION_HREF);
  assert.equal(resolved.origin, ORIGIN, "must resolve to app origin");
});
