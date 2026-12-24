# ADR-005: Identity documents live in a private vault

**Status:** accepted, August 2026. Staff review moved to the web app in October 2026.

## Context

Landlords send photos of their national ID and a face photo. Student housing also
needs a university letter. A leak of these files would do lasting harm.

## Decision

- Documents go to a separate private folder that no public address maps to.
- Staff open a document only through the API, after a staff check. Responses are
  never cached and there are no shareable links.
- Every attempt to open a document is recorded. It counts as "served" only after
  the file has really been opened.
- An account can have only one waiting application, enforced by the database.
- Documents are deleted 90 days after the final decision.

## Consequences

- Reviewing is slower than with direct links, on purpose.
- Encryption of the disk itself depends on the server
  ([deployment](../deployment.md)).
