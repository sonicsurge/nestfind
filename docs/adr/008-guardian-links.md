# ADR-008: Guardian links expire and carry no free text

**Status:** accepted, September 2026. Tightened in November 2026.

## Context

Parents often pay for student housing and want to follow the search without an
account. A link that opens without signing in works like a key: whoever holds it
can open the page. The first version also showed free text written by the scout,
which could contain names, numbers or payment instructions.

## Decision

- A link is random, expires after 30 days, and can be replaced or revoked.
- The database stores only a keyed digest of it, so a leaked database reveals no
  working links.
- The page shows progress from a **fixed list of messages**. It never shows free
  text, private notes, emails or fees.
- Unknown, expired and revoked links all give the same answer.
- Lookups are rate-limited, and web server logs leave these addresses out.

## Consequences

Scouts cannot write a personal message to a guardian.
