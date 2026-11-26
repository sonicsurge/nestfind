import assert from "node:assert/strict";
import { test } from "node:test";

import { isSensitiveBffExchange, sealCacheHeaders } from "../lib/cache-policy.mjs";
import {
  PROTECTED_ROLES,
  listingAuthChangeAction,
  listingProjectionForSession,
  protectedRestoreAction,
} from "../lib/protected-history-policy.mjs";

test("sensitive BFF exchanges are private no-store and public listings pass through", () => {
  const sensitiveCases = [
    { hadSession: true, authPath: "listings" },
    { authPath: "auth/me" },
    { authPath: "auth/logout" },
    { authPath: "auth/refresh" },
    { media: true, authPath: "media/private" },
    { upstreamCacheControl: "private, max-age=0" },
    { upstreamCacheControl: "no-store" },
  ];
  for (const item of sensitiveCases) {
    assert.equal(isSensitiveBffExchange(item), true);
    const headers = new Headers({ "cache-control": "public, max-age=60" });
    sealCacheHeaders(headers, true);
    assert.equal(headers.get("cache-control"), "private, no-store");
    assert.equal(headers.get("pragma"), "no-cache");
  }
  assert.equal(isSensitiveBffExchange({ authPath: "listings", hadSession: false }), false);
  const publicHeaders = new Headers({ "cache-control": "public, max-age=60" });
  sealCacheHeaders(publicHeaders, false);
  assert.equal(publicHeaders.get("cache-control"), "public, max-age=60");
  assert.equal(publicHeaders.get("pragma"), null);
});

test("logout, failed refresh, back, and bfcache conceal every role", () => {
  assert.deepEqual(PROTECTED_ROLES, ["seeker", "student", "poster", "scout", "admin"]);
  for (const role of PROTECTED_ROLES) {
    const logout = protectedRestoreAction({ type: "logout", role });
    assert.equal(logout.conceal, true);
    assert.equal(logout.clearSession, true);
    assert.equal(logout.navigate, "/");

    const failed = protectedRestoreAction({ type: "refresh-failed", role });
    assert.equal(failed.conceal, true);
    assert.equal(failed.clearSession, true);
    assert.equal(failed.revalidate, false);

    const restored = protectedRestoreAction({ type: "pageshow", persisted: true, role });
    assert.equal(restored.conceal, true);
    assert.equal(restored.revalidate, true);
    assert.equal(restored.clearSession, true);

    const back = protectedRestoreAction({ type: "popstate", role });
    assert.equal(back.conceal, true);
    assert.equal(back.revalidate, true);
    assert.equal(back.clearSession, false);

    const visible = protectedRestoreAction({ type: "pageshow", persisted: false, role });
    assert.equal(visible.conceal, false);
  }
});

test("exact listing coordinates stay withheld until the session check succeeds", () => {
  const exact = { id: "listing", lat: "1.292100", lng: "36.821900", pin_precision: "exact" };
  const approximate = { id: "listing", lat: "1.290000", lng: "36.820000", pin_precision: "approximate" };
  assert.deepEqual(listingProjectionForSession(exact, false), {
    id: "listing",
    lat: null,
    lng: null,
    pin_precision: "none",
  });
  assert.equal(listingProjectionForSession(exact, true), exact);
  assert.equal(listingProjectionForSession(approximate, false), approximate);
  assert.equal(listingProjectionForSession(null, false), null);
});

test("peer-tab logout conceals listing disclosure before the session flag is set", () => {
  assert.deepEqual(listingAuthChangeAction({ storedUserPresent: false, sessionConfirmed: false }), {
    conceal: true,
    reload: true,
    sessionConfirmed: false,
  });
  assert.deepEqual(listingAuthChangeAction({ storedUserPresent: false, sessionConfirmed: true }), {
    conceal: true,
    reload: true,
    sessionConfirmed: false,
  });
  assert.deepEqual(listingAuthChangeAction({ storedUserPresent: true, sessionConfirmed: false }), {
    conceal: false,
    reload: true,
    sessionConfirmed: true,
  });
  assert.deepEqual(listingAuthChangeAction({ storedUserPresent: true, sessionConfirmed: true }), {
    conceal: false,
    reload: false,
    sessionConfirmed: true,
  });
  assert.deepEqual(listingAuthChangeAction(), {
    conceal: true,
    reload: true,
    sessionConfirmed: false,
  });
});
