// NF-SEC-008/016/027 re-test: transpile frontend/lib/proxy-security.ts together with its
// sibling forwarded-response-headers.mjs (the old repro harness copies only the .ts file and
// now crashes; see NF-SEC-063) and exercise path, client-IP and proto parsing.
// Usage: node proxy_canonical_probe.mjs <repo>/frontend <empty-scratch-dir>
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
const [fe, out] = process.argv.slice(2);
const require = createRequire(path.join(fe, "package.json"));
const ts = require("typescript");
fs.copyFileSync(path.join(fe, "lib/forwarded-response-headers.mjs"), path.join(out, "forwarded-response-headers.mjs"));
const src = fs.readFileSync(path.join(fe, "lib/proxy-security.ts"), "utf8");
fs.writeFileSync(path.join(out, "proxy-security.mjs"), ts.transpileModule(src, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText);
const m = await import(path.join(out, "proxy-security.mjs"));
const cases = [["v1", "listings"], ["v1", "..", "admin"], ["v1", "%2e%2e", "admin"], ["v1", "a\\b"],
  ["v1", "a%2fb"], ["v1", "."], ["v1", ""], ["v1", "a\u0000"], Array(17).fill("a")];
for (const c of cases) {
  try { console.log(JSON.stringify(c).slice(0, 60), "=>", m.canonicalProxyPath(c)); }
  catch { console.log(JSON.stringify(c).slice(0, 60), "=> rejected"); }
}
console.log("client ip", m.parseEdgeClientIp("1.2.3.4, 5.6.7.8", "X"), m.parseEdgeClientIp("evil", "X"),
  m.parseEdgeClientIp("1.2.3.4", undefined));
console.log("proto", m.trustedForwardedProto("https"), m.trustedForwardedProto("https, http"));
// Observed 2026-11-27: only ["v1","listings"] accepted; client ip 1.2.3.4 null null; proto https null.
