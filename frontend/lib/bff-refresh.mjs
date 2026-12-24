/**
 * BFF upstream helpers shared by the proxy path and the token refresh call
 * (PR-9.39, FE-03). Pure and dependency-free so node --test can import it.
 */

/** One place that sets the validated forwarding headers, so refresh cannot drift. */
export function applyForwardingHeaders(headers, { forwardedProto, clientIp } = {}) {
  if (forwardedProto) headers.set("x-forwarded-proto", forwardedProto);
  if (clientIp) headers.set("x-nestfind-client-ip", clientIp);
  return headers;
}

/**
 * Call Django's refresh endpoint. Result status:
 *  - "ok": rotated tokens in payload
 *  - "failed": Django rejected the refresh token (end the session)
 *  - "misconfigured": any 3xx (e.g. SSL redirect); keep the session, report 502
 */
export async function refreshUpstream({
  fetchImpl = fetch,
  apiOrigin,
  refresh,
  forwarding,
  log = (message) => console.error(message),
}) {
  const headers = applyForwardingHeaders(
    new Headers({ "content-type": "application/json" }),
    forwarding,
  );
  const response = await fetchImpl(`${apiOrigin}/api/v1/auth/refresh/`, {
    method: "POST",
    headers,
    body: JSON.stringify({ refresh }),
    redirect: "manual",
  });
  if (response.status >= 300 && response.status < 400) {
    log(
      `BFF refresh upstream answered ${response.status}; check forwarding headers and SECURE_SSL_REDIRECT.`,
    );
    return { status: "misconfigured" };
  }
  if (!response.ok) return { status: "failed" };
  try {
    const payload = await response.json();
    return payload.access && payload.refresh ? { status: "ok", payload } : { status: "failed" };
  } catch {
    return { status: "failed" };
  }
}

/**
 * Share one in-flight refresh per key (callers pass a digest of the refresh
 * cookie). Process-local: multi-process Next needs the same rule or a grace
 * window server-side (ADR-010).
 */
export function createRefreshDeduper() {
  const pending = new Map();
  return {
    size: () => pending.size,
    run(key, work) {
      const existing = pending.get(key);
      if (existing) return existing;
      const promise = (async () => {
        try {
          return await work();
        } finally {
          pending.delete(key);
        }
      })();
      pending.set(key, promise);
      return promise;
    },
  };
}
