# ADR-010: The browser never holds a token

**Status:** accepted, October 2026. Extended until November 2026.

## Context

The first version kept its tokens in the browser's local storage. Any script on the
page could read them, so one injected script could take over an account for a week.

## Decision

The Next.js server acts as a **backend for the frontend**. Browsers talk only to it.

- It keeps both tokens in `HttpOnly` cookies, which page scripts cannot read, and
  adds the `Authorization` header itself when it calls Django.
- It passes on only the headers it knows. A browser cannot fake its own IP address
  or send its own token.
- Requests that change data must come from the same origin and carry a matching
  anti-forgery value.
- When several requests find an expired token at the same time, they share one
  renewal, because a refresh token works only once.
- Every page gets a **fresh random code** that its scripts must carry. The browser
  refuses any script without it.
- On a server, Django listens on a private address that only Next.js uses.

## Consequences

- Signing out in one tab reaches the others.
- Because each page needs its own code, pages are rendered on request. Public pages
  lose static caching.
- The shared renewal works within one Next.js process. Running several would need
  the same rule across processes.

Code: [`route.ts`](../../frontend/app/api/%5B...path%5D/route.ts),
[`bff-refresh.mjs`](../../frontend/lib/bff-refresh.mjs),
[`middleware.ts`](../../frontend/middleware.ts)
