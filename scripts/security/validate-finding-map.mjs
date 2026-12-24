#!/usr/bin/env node
/**
 * Checks docs/security/finding-map.json and the page generated from it.
 *
 *   node scripts/security/validate-finding-map.mjs           check only (CI)
 *   node scripts/security/validate-finding-map.mjs --write   also update findings.md
 */
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const read = (file) => readFileSync(path.join(root, file), "utf8");
const { version, findings } = JSON.parse(read("docs/security/finding-map.json"));
const SEVERITIES = ["Critical", "High", "Medium", "Low"];

assert.equal(version, 2);
const decisions = new Map(
  readdirSync(path.join(root, "docs/adr"))
    .filter((name) => /^\d{3}-/.test(name))
    .map((name) => [`ADR-${name.slice(0, 3)}`, name]),
);

findings.forEach((entry, index) => {
  const id = `NF-SEC-${String(index + 1).padStart(3, "0")}`;
  assert.equal(entry.id, id, `expected ${id}, found ${entry.id}`);
  assert.ok(entry.title?.trim(), `${id} requires a title`);
  assert.ok(SEVERITIES.includes(entry.severity), `${id} has an unknown severity`);
  assert.ok(["closed", "open"].includes(entry.status), `${id} must be closed or open`);
  assert.ok(entry.tests.length > 0, `${id} must list the tests that cover it`);
  for (const test of entry.tests) {
    assert.ok(existsSync(path.join(root, test.split("::")[0])), `${id} -> missing ${test}`);
  }
  assert.ok(entry.status === "closed" || entry.note, `${id} is open and needs a note`);
  assert.ok(!entry.decision || decisions.has(entry.decision), `${id} -> ${entry.decision}`);
});

const count = (key, value) => findings.filter((f) => f[key] === value).length;
const link = (entry) =>
  entry.decision
    ? `[${entry.decision.slice(4)}](../adr/${decisions.get(entry.decision)})`
    : "";
const open = findings.filter((f) => f.status === "open");

const page = `# Security findings

<!-- Generated from finding-map.json by scripts/security/validate-finding-map.mjs --write -->

Between November and December 2026, AI tools reviewed the project's security again and
again, and each problem got a number. Comments and tests in the code use these
numbers. **This was not an independent penetration test.**

**${findings.length} findings:** ${SEVERITIES.map((s) => `${count("severity", s)} ${s.toLowerCase()}`).join(", ")}.
**${findings.length - open.length} are closed**, each with tests that prove the fix. **${open.length} is open:** ${open.map((f) => f.id).join(", ")}, because only a real server can prove it.

The titles describe the problem as it was *before* the fix. The test files for each
finding are listed in [finding-map.json](finding-map.json).

| Finding | Severity | Problem that was found | Status | Decision |
|---|---|---|---|---|
${findings.map((f) => `| ${f.id} | ${f.severity} | ${f.title} | ${f.status === "open" ? "**Open**" : "Closed"} | ${link(f)} |`).join("\n")}

## Notes

${findings.filter((f) => f.note).map((f) => `- **${f.id}:** ${f.note}`).join("\n")}
`;

if (process.argv.includes("--write")) {
  writeFileSync(path.join(root, "docs/security/findings.md"), page);
}
assert.equal(
  read("docs/security/findings.md"),
  page,
  "docs/security/findings.md is out of date: run this script with --write",
);

console.log(
  JSON.stringify({
    ok: true,
    findings: findings.length,
    closed: findings.length - open.length,
    open_ids: open.map((f) => f.id),
  }),
);
