# ADR-014: A listing stays public only while its landlord is verified

**Status:** accepted, October 2026. Extended in November 2026.

## Context

Verification was checked only when a listing was submitted. If staff later revoked
it, the landlord's listings stayed online. Two staff members deciding at the same
moment could also leave an account half verified.

## Decision

- Every step that can publish a listing checks the landlord's current status again,
  under a database lock.
- Revoking a verification takes that landlord's listings offline and sets the hold
  from [ADR-012](012-photo-publication.md).
- Student listings need a landlord with an approved university letter, or a written
  exception by staff for that one listing.
- Each decision is stored as its own record, which is never edited.
- Django's admin site can view these fields but cannot change them. All decisions go
  through the same code.

## Consequences

Correcting a mistake takes a new decision, not an edit.
