# ADR-016: No fee before a viewing that both sides confirm

**Status:** accepted, November 2026

## Context

Nestfind promises that nobody pays before a real, accompanied viewing. In the first
version a search counted as "viewed" as soon as it *entered* the viewing stage, and
a scout could mark a viewing as complete alone. The promise was text on a page.

## Decision

A viewing moves through fixed steps:

1. The scout **schedules** it for a published listing.
2. The scout records that they **attended**, with a short note.
3. The client **confirms** it. If the client cannot, staff can confirm instead, with
   a written reason that is never edited.

Only then can staff record a fee as paid. The app works this out from the viewing
itself, never from the name of the stage. The money steps also have a fixed order:
a lease must be confirmed before a commission is entered, and an amount must exist
before it is marked as paid. Each step is a separate action with a reason, kept in an
audit log. The database refuses the combinations that must never exist.

## Consequences

- Staff take more clicks than with one edit form.
- The app records payments that happen elsewhere. It moves no money
  ([ADR-003](003-first-version-scope.md)).

Code: [`services.py`](../../backend/apps/scouts/services.py). Test:
[`test_viewing_finance.py`](../../backend/apps/scouts/tests/test_viewing_finance.py)
