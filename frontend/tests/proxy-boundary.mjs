/**
 * Maintained proxy-boundary regressions for encoded paths, edge IP parsing,
 * trusted forwarded-proto, and request body limits. Replaces the historical
 * full Next bootstrap probe for day-to-day checks.
 */
import assert from "node:assert/strict";
import { copyFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const repoDir = path.resolve(scriptDir, "../..");
const sourcePath = path.join(repoDir, "frontend/lib/proxy-security.ts");
const libDir = path.dirname(sourcePath);
const source = readFileSync(sourcePath, "utf8");
const require = createRequire(import.meta.url);

/**
 * Copy every relative .mjs sibling that the emitted JavaScript imports.
 * This resolves `import ... from "./name.mjs"` generically without
 * hard-coding any individual filename.
 */
function copyRelativeMjsSiblings(emittedText, srcDir, destDir) {
  const importPattern = /from\s+["'](\.[^"']+\.mjs)["']/g;
  let match;
  while ((match = importPattern.exec(emittedText)) !== null) {
    const relPath = match[1];
    const srcFile = path.resolve(srcDir, relPath);
    const destFile = path.resolve(destDir, relPath);
    try {
      copyFileSync(srcFile, destFile);
    } catch {
      // If the sibling itself is not in srcDir, ignore — it may already be
      // a bare specifier or resolved by the TypeScript compilation.
    }
  }
}

async function loadHelpers() {
  let ts;
  try {
    ts = require(path.join(repoDir, "frontend/node_modules/typescript"));
  } catch {
    throw new Error("Install frontend dependencies before running proxy-boundary.mjs");
  }
  const dir = mkdtempSync(path.join(tmpdir(), "nestfind-proxy-"));
  try {
    const emitted = ts.transpileModule(source, {
      compilerOptions: {
        module: ts.ModuleKind.ESNext,
        target: ts.ScriptTarget.ES2022,
      },
    }).outputText;
    copyRelativeMjsSiblings(emitted, libDir, dir);
    const out = path.join(dir, "proxy-security.mjs");
    writeFileSync(out, emitted);
    return await import(pathToFileURL(out).href);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

const {
  canonicalProxyPath,
  parseEdgeClientIp,
  trustedForwardedProto,
  limitedRequestBody,
  MAX_PROXY_BODY_BYTES,
  ProxyInputError,
} = await loadHelpers();

assert.equal(canonicalProxyPath(["v1", "auth", "login"]), "v1/auth/login");
assert.throws(() => canonicalProxyPath(["v1", "..", "secret"]), ProxyInputError);
assert.throws(() => canonicalProxyPath(["v1", "%2e%2e", "secret"]), ProxyInputError);
assert.throws(() => canonicalProxyPath(["v1", "a%2fb"]), ProxyInputError);
assert.throws(() => canonicalProxyPath(Array.from({ length: 17 }, () => "x")), ProxyInputError);

assert.equal(parseEdgeClientIp("203.0.113.10", "x-nestfind-client-ip"), "203.0.113.10");
assert.equal(
  parseEdgeClientIp("203.0.113.10, 198.51.100.1", "x-nestfind-client-ip"),
  "203.0.113.10",
);
assert.equal(parseEdgeClientIp("not-an-ip", "x-nestfind-client-ip"), null);
assert.equal(parseEdgeClientIp("203.0.113.10", undefined), null);
assert.equal(parseEdgeClientIp("2001:db8::1", "x-nestfind-client-ip"), "2001:db8::1");

assert.equal(trustedForwardedProto("https"), "https");
assert.equal(trustedForwardedProto("http"), "http");
assert.equal(trustedForwardedProto("HTTPS"), null);
assert.equal(trustedForwardedProto("https, http"), null);
assert.equal(trustedForwardedProto(null), null);

const small = new Request("http://127.0.0.1/api/v1/x/", {
  method: "POST",
  headers: { "content-length": "4" },
  body: "abcd",
});
const smallBody = await limitedRequestBody(small);
assert.equal(smallBody.byteLength, 4);

const oversizedHeader = new Request("http://127.0.0.1/api/v1/x/", {
  method: "POST",
  headers: { "content-length": String(MAX_PROXY_BODY_BYTES + 1) },
  body: "x",
});
await assert.rejects(() => limitedRequestBody(oversizedHeader), ProxyInputError);

console.log("proxy-boundary regressions passed.");
