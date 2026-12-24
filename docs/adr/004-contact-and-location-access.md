# ADR-004: Contact details and exact locations need a personal grant

**Status:** accepted, August 2026. Tightened in October, November and December 2026.

## Context

The first version showed a landlord's phone number to any signed-in user. Since
anyone can register, one account could collect every number on the site. Exact map
pins had the same problem, and the public distance filter still used exact
coordinates, so repeated searches could reveal a hidden address
([NF-SEC-001, 002, 003](../security/findings.md)).

## Decision

- Public pages and the public API never include phone numbers.
- Map pins are moved to a grid of about 400 metres. The distance filter uses the
  same rounded position, so it reveals nothing more than the map does.
- After confirming an accompanied viewing, staff issue a **grant** to one named
  seeker and one named scout. It lasts seven days and can be revoked with a reason.
- The seeker and the scout hold **separate** grants. Replacing a scout ends only the
  scout's access, at once.
- Every attempt to read contact details is rate-limited and recorded, including
  refused ones.
- Titles, descriptions and areas are scanned for phone numbers, emails, links and
  payment instructions before a listing is published.

## Consequences

- Staff must act before contact details are shared.
- Two homes in the same grid cell look the same to the public distance filter.
- Exact pins are never sent to an outside map provider.
