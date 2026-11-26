import assert from "node:assert/strict";
import { test } from "node:test";

import { safeNextPath } from "../lib/safe-next-path.mjs";

const ORIGIN = "https://nestfind.example";

test("reproducer: tab-smuggled protocol-relative next is rejected", () => {
  const next = new URLSearchParams("next=%2F%09%2Fevil.example%2Fpay").get("next");
  assert.equal(safeNextPath(next, ORIGIN), null);
});

test("off-origin and malformed next values are rejected", () => {
  const rejected = [
    "/\t/evil.example",
    "/\n/evil.example",
    "/\r/evil.example",
    decodeURIComponent("%2F%09%2Fevil.example"),
    "/\\evil.example",
    "/\\/evil.example",
    "//evil.example",
    "https://evil.example",
    "javascript:alert(1)",
    "/ok\u0000/x",
    "/ok\u007F",
    "",
    null,
    undefined,
  ];
  for (const value of rejected) {
    const result = safeNextPath(value, ORIGIN);
    assert.equal(result, null, `expected null for ${JSON.stringify(value)}`);
  }
});

test("same-origin paths are accepted and normalised", () => {
  assert.equal(safeNextPath("/dashboard", ORIGIN), "/dashboard");
  assert.equal(safeNextPath("/listings/abc?x=1#y", ORIGIN), "/listings/abc?x=1#y");
  // Percent-encoded slash stays on-origin (the URL parser does not decode it).
  assert.equal(safeNextPath("/%2F/evil.example", ORIGIN), "/%2F/evil.example");
});

test("no origin (server render) falls back to null", () => {
  assert.equal(safeNextPath("/dashboard", undefined), null);
  assert.equal(safeNextPath("/dashboard", null), null);
});
