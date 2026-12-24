#!/usr/bin/env node
/**
 * BASE_URL-driven security harness (Node fetch; no Playwright).
 *
 * Credentials and tunnel hostnames stay outside source — supply BASE_URL only.
 *
 *   BASE_URL=https://… node scripts/security/security-harness.mjs
 *   node scripts/security/security-harness.mjs --static-only
 */
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const repoDir = path.resolve(scriptDir, "../..");
const staticOnly = process.argv.includes("--static-only");
const baseUrl = (process.env.BASE_URL || "").replace(/\/$/, "");

function read(rel) {
  return readFileSync(path.join(repoDir, rel), "utf8");
}

function static_no_localStorage_jwt_helpers() {
  const auth = read("frontend/lib/auth.ts");
  assert.match(auth, /HttpOnly BFF cookies/);
  assert.doesNotMatch(
    auth,
    /localStorage\.setItem\(\s*["']nestfind_access["']/,
  );
  assert.doesNotMatch(
    auth,
    /localStorage\.setItem\(\s*["']nestfind_refresh["']/,
  );
}

function static_public_logout_uses_bff() {
  const chrome = read("frontend/app/(public)/_components/PublicChrome.tsx");
  assert.match(chrome, /\blogout\b/);
  assert.doesNotMatch(chrome, /clearAuth\(\)\s*;?\s*$/m);
  const auth = read("frontend/lib/auth.ts");
  assert.match(auth, /async function logout/);
  assert.match(auth, /\/api\/v1\/auth\/logout\//);
}

function static_privacy_page_no_placeholder_fallback() {
  const page = read("frontend/app/(public)/privacy/page.tsx");
  assert.doesNotMatch(page, /support@nestfind\.local/);
  assert.doesNotMatch(page, /privacy@nestfind\.local/);
  assert.match(page, /NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL/);
  assert.match(page, /not configured|must be set for production/);
}

/** Nominatim turns positions into addresses. Asking it would reveal exact positions. */
function static_no_nominatim_private_coords() {
  const sources = ["frontend/app", "frontend/lib"].flatMap((folder) =>
    readdirSync(path.join(repoDir, folder), { recursive: true, withFileTypes: true })
      .filter((entry) => entry.isFile() && /\.(tsx?|mjs|js)$/.test(entry.name))
      .map((entry) => path.join(entry.parentPath, entry.name)),
  );
  assert.ok(sources.length > 50, "the frontend sources were not found");
  for (const file of sources) {
    assert.doesNotMatch(readFileSync(file, "utf8"), /nominatim/i, path.relative(repoDir, file));
  }
}

function static_requirements_lock_present() {
  assert.ok(existsSync(path.join(repoDir, "backend/requirements.txt")));
  assert.ok(existsSync(path.join(repoDir, "frontend/package.json")));
}

async function liveChecks(origin) {
  const health = await fetch(`${origin}/api/v1/health/`);
  assert.ok(
    health.status === 200 || health.status === 404,
    `health unexpected ${health.status}`,
  );

  // Direct capability URL must not 500; missing token → 404 without leaking shape.
  const share = await fetch(
    `${origin}/api/v1/public/brief-share/not-a-real-capability-token/`,
  );
  assert.equal(share.status, 404);

  const privacy = await fetch(`${origin}/privacy`);
  assert.equal(privacy.status, 200);
  const privacyHtml = await privacy.text();
  assert.doesNotMatch(privacyHtml, /support@nestfind\.local/);
  assert.doesNotMatch(privacyHtml, /privacy@nestfind\.local/);

  // Registration must not auto-issue tokens (shape check only; no credentials).
  const register = await fetch(`${origin}/api/v1/auth/register/`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      email: `harness-unused-${Date.now()}@invalid.example`,
      password: "StrongPass123!",
      role: "seeker",
    }),
  });
  assert.ok(
    [202, 400, 429].includes(register.status),
    `register status ${register.status}`,
  );
  if (register.status === 202) {
    const body = await register.json();
    assert.equal(body.access, undefined);
    assert.equal(body.refresh, undefined);
    assert.equal(body.user, undefined);
  }

  // Direct media probe must fail closed (no disk alias).
  const media = await fetch(`${origin}/media/does-not-exist.jpg`);
  assert.ok([404, 403].includes(media.status), `media ${media.status}`);
}

const staticChecks = [
  static_no_localStorage_jwt_helpers,
  static_public_logout_uses_bff,
  static_privacy_page_no_placeholder_fallback,
  static_no_nominatim_private_coords,
  static_requirements_lock_present,
];

for (const check of staticChecks) {
  check();
}

if (staticOnly) {
  console.log(JSON.stringify({ ok: true, mode: "static-only" }, null, 2));
  process.exit(0);
}

if (!baseUrl) {
  console.error(
    "BASE_URL is required for live checks (or pass --static-only). " +
      "Do not commit tunnel hostnames or credentials.",
  );
  process.exit(2);
}

await liveChecks(baseUrl);
console.log(JSON.stringify({ ok: true, mode: "live", base_host: "[redacted]" }, null, 2));
