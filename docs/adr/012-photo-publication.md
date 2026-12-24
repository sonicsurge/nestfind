# ADR-012: A photo is public only while its listing is

**Status:** accepted, October 2026. Replaces part of
[ADR-007](007-property-types.md). Extended in November 2026.

## Context

Listing photos sat in a public folder from the moment of upload. Anyone who had the
address could open a photo of a draft, a rejected listing, or one that staff had
taken down. A landlord could also publish a listing again after staff removed it.

## Decision

- New photos start in private storage. Approval creates a separate public copy.
- The public photo address checks **on every request** that the listing is still
  published. The web server never serves photos from disk.
- Withdrawing, rejecting or taking down a listing removes the public copy at once.
- A staff take-down sets a **hold** that only staff can clear. While it is set, the
  landlord cannot republish, and the listing cannot escape by being withdrawn and
  submitted again.
- Take-down and republishing lock rows in the same order, so two people acting at
  the same moment cannot block each other or leave a mixed state.

## Alternatives

Work out the hold from past events instead of storing it. Rejected: one stored field
can be checked under a single lock.

## Consequences

Every photo request reaches the application, which costs more than serving a file
from disk.

Code: [`services.py`](../../backend/apps/listings/services.py). Test:
[`test_moderation_hold.py`](../../backend/apps/listings/tests/test_moderation_hold.py)
