#!/usr/bin/env node
/**
 * PR-9.26, extended through PR-9.31 — every NF-SEC-001..055 appears exactly once.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const mapPath = path.resolve(scriptDir, "../../docs/security/finding-map.json");
const map = JSON.parse(readFileSync(mapPath, "utf8"));

assert.equal(map.version, 1);
assert.ok(Array.isArray(map.findings));

const expected = Array.from({ length: 55 }, (_, i) =>
  `NF-SEC-${String(i + 1).padStart(3, "0")}`,
);
const seen = new Map();
for (const entry of map.findings) {
  assert.ok(entry && typeof entry.id === "string", "finding requires id");
  assert.ok(
    entry.status === "closed" || entry.status === "open",
    `${entry.id} status must be closed|open`,
  );
  assert.ok(entry.owning_pr, `${entry.id} requires owning_pr`);
  assert.ok(Array.isArray(entry.tests), `${entry.id} requires tests array`);
  if (entry.status === "closed") {
    assert.ok(
      entry.tests.length > 0,
      `${entry.id} closed entries must list asserting tests`,
    );
  } else {
    assert.ok(
      entry.reason && String(entry.reason).trim(),
      `${entry.id} open entries must include reason`,
    );
  }
  assert.equal(seen.has(entry.id), false, `duplicate ${entry.id}`);
  seen.set(entry.id, entry);
}

assert.equal(seen.size, 55, `expected 55 findings, got ${seen.size}`);
for (const id of expected) {
  assert.ok(seen.has(id), `missing ${id}`);
}

console.log(
  JSON.stringify(
    {
      ok: true,
      findings: 55,
      closed: [...seen.values()].filter((f) => f.status === "closed").length,
      open: [...seen.values()].filter((f) => f.status === "open").length,
      open_ids: [...seen.values()]
        .filter((f) => f.status === "open")
        .map((f) => f.id),
    },
    null,
    2,
  ),
);
