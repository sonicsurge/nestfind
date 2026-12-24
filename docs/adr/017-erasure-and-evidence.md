# ADR-017: Deleting an account keeps safety evidence

**Status:** accepted, November 2026. Extended in December 2026.

## Context

People have a right to have their data deleted. But deleting an account also deleted
the reports against it, so a dishonest landlord could erase the evidence by leaving.
In other cases the deletion simply crashed.

## Decision

- Deletion removes the person's email, phone, documents, photos and their own texts,
  and takes their listings offline for good.
- **Reports, moderation decisions, viewings and fee records stay for two years**, with
  the person replaced by an anonymous reference. A scheduled job then removes them.
- One person's deletion never removes a record that belongs to someone else.
- Text that others wrote is kept. If it names the deleted person's email in a search
  they took part in, that text is replaced.
- Staff can delete their own account too, but the reasons they gave for official
  actions stay for the two years.
- Deletion either completes or gives a clear answer. It never crashes.
- Restoring a backup applies all past deletions again.

## Alternatives

- *Block deletion while a report is open.* Rejected: someone else's report should not
  take away a person's right.
- *Keep a scrambled copy of the email to recognise returning offenders.* Rejected: it
  could be traced back to the person.
- *Stop staff from deleting their accounts*, or *delete their reasons as well.*
  Rejected: the first takes away a right, the second would let staff remove the
  reasons for money decisions.

## Consequences

The privacy page must say that safety records are kept for two years.

Code: [`lifecycle/services.py`](../../backend/apps/lifecycle/services.py). Test:
[`test_erasure_evidence.py`](../../backend/apps/lifecycle/tests/test_erasure_evidence.py)
