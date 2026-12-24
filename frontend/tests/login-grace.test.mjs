import assert from "node:assert/strict";
import test from "node:test";

import {
  LOGIN_GRACE_PATH,
  loginGraceCookieOptions,
  shouldClearLoginGrace,
  splitLoginGrace,
} from "../lib/login-grace.mjs";

test("grace value is removed from the browser-visible body", () => {
  const { safe, grace } = splitLoginGrace({ detail: "Password has been reset.", login_grace: "abc123" });
  assert.equal(grace, "abc123");
  assert.deepEqual(safe, { detail: "Password has been reset." });
  assert.equal(JSON.stringify(safe).includes("abc123"), false);
});

test("missing, non-string or oversized grace is dropped", () => {
  assert.equal(splitLoginGrace({ detail: "x" }).grace, "");
  assert.equal(splitLoginGrace({ login_grace: 5 }).grace, "");
  assert.equal(splitLoginGrace({ login_grace: "x".repeat(200) }).grace, "");
  assert.equal("login_grace" in splitLoginGrace({ login_grace: 5 }).safe, false);
  assert.deepEqual(splitLoginGrace(null).safe, {});
});

test("cookie is httpOnly, SameSite=Strict, login-scoped and short-lived", () => {
  const opts = loginGraceCookieOptions(true);
  assert.equal(opts.httpOnly, true);
  assert.equal(opts.sameSite, "strict");
  assert.equal(opts.secure, true);
  assert.equal(opts.path, LOGIN_GRACE_PATH);
  assert.equal(opts.maxAge, 600);
  assert.equal(loginGraceCookieOptions(false).secure, false);
});

test("grace cookie is cleared only after the password was evaluated", () => {
  assert.equal(shouldClearLoginGrace(200), true);
  assert.equal(shouldClearLoginGrace(400), true);
  assert.equal(shouldClearLoginGrace(429), false);
  assert.equal(shouldClearLoginGrace(502), false);
  assert.equal(shouldClearLoginGrace(500), false);
});
