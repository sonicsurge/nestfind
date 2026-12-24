import assert from "node:assert/strict";
import { test } from "node:test";

import {
  applyForwardingHeaders,
  createRefreshDeduper,
  refreshUpstream,
} from "../lib/bff-refresh.mjs";

const ORIGIN = "http://127.0.0.1:8000";

function recordingFetch(respond) {
  const calls = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, init });
    return respond(calls.length);
  };
  return { calls, fetchImpl };
}

test("refresh upstream request carries the same forwarding headers as the proxy path", async () => {
  const forwarding = { forwardedProto: "https", clientIp: "203.0.113.9" };
  const { calls, fetchImpl } = recordingFetch(
    () => new Response(JSON.stringify({ access: "a2", refresh: "r2" }), { status: 200 }),
  );
  const result = await refreshUpstream({ fetchImpl, apiOrigin: ORIGIN, refresh: "r1", forwarding });
  assert.equal(result.status, "ok");
  assert.deepEqual(result.payload, { access: "a2", refresh: "r2" });
  const sent = new Headers(calls[0].init.headers);
  assert.equal(sent.get("x-forwarded-proto"), "https");
  assert.equal(sent.get("x-nestfind-client-ip"), "203.0.113.9");
  assert.equal(calls[0].url, `${ORIGIN}/api/v1/auth/refresh/`);
  assert.equal(calls[0].init.redirect, "manual");

  const shared = applyForwardingHeaders(new Headers(), forwarding);
  assert.equal(shared.get("x-forwarded-proto"), sent.get("x-forwarded-proto"));
  assert.equal(shared.get("x-nestfind-client-ip"), sent.get("x-nestfind-client-ip"));
});

test("missing forwarding values add no headers", () => {
  const headers = applyForwardingHeaders(new Headers(), { forwardedProto: null, clientIp: null });
  assert.equal(headers.get("x-forwarded-proto"), null);
  assert.equal(headers.get("x-nestfind-client-ip"), null);
});

test("a 3xx from refresh is a misconfiguration, logged once without token values", async () => {
  const logged = [];
  const { fetchImpl } = recordingFetch(
    () => new Response(null, { status: 301, headers: { location: "https://x.invalid/" } }),
  );
  const result = await refreshUpstream({
    fetchImpl,
    apiOrigin: ORIGIN,
    refresh: "secret-refresh-token",
    forwarding: {},
    log: (message) => logged.push(message),
  });
  assert.equal(result.status, "misconfigured");
  assert.equal(logged.length, 1);
  assert.ok(!logged[0].includes("secret-refresh-token"));
  assert.ok(logged[0].includes("301"));
});

test("a 401 from refresh is a failed session, not a misconfiguration", async () => {
  const { fetchImpl } = recordingFetch(() => new Response("{}", { status: 401 }));
  const result = await refreshUpstream({
    fetchImpl,
    apiOrigin: ORIGIN,
    refresh: "r",
    forwarding: {},
  });
  assert.equal(result.status, "failed");
});

test("five parallel refreshes of one session share one upstream rotation", async () => {
  const deduper = createRefreshDeduper();
  let rotations = 0;
  const rotate = async () => {
    rotations += 1;
    await new Promise((resolve) => setTimeout(resolve, 20));
    return { status: "ok", payload: { access: "a2", refresh: "r2" } };
  };
  const results = await Promise.all(
    Array.from({ length: 5 }, () => deduper.run("same-refresh-cookie", rotate)),
  );
  assert.equal(rotations, 1);
  for (const result of results) assert.equal(result.status, "ok");
  assert.equal(deduper.size(), 0);

  await deduper.run("same-refresh-cookie", rotate);
  assert.equal(rotations, 2);
});

test("different sessions do not share a refresh", async () => {
  const deduper = createRefreshDeduper();
  let rotations = 0;
  const rotate = async () => {
    rotations += 1;
    await new Promise((resolve) => setTimeout(resolve, 5));
    return { status: "failed" };
  };
  await Promise.all([deduper.run("a", rotate), deduper.run("b", rotate)]);
  assert.equal(rotations, 2);
});

test("a rejected refresh clears the in-flight entry", async () => {
  const deduper = createRefreshDeduper();
  await assert.rejects(deduper.run("k", async () => Promise.reject(new Error("boom"))));
  assert.equal(deduper.size(), 0);
});
