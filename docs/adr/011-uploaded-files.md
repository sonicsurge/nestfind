# ADR-011: Every upload is checked, cleaned and counted

**Status:** accepted, October 2026. Extended until December 2026.

## Context

Uploads were checked only by the type that the browser claimed. Photos kept their
GPS position. Storage limits were checked before a file was saved, so many uploads
at the same moment could pass the check together.

## Decision

- **Check:** the app reads the real content. Identity documents must be a readable
  JPEG, PNG or PDF. Chat also accepts text and simple Office files, without macros
  or outside links.
- **Clean:** images lose their GPS position, camera data and comments *before* they
  are stored. This includes the private original.
- **Count:** each account has a storage limit. The app reserves the space under a
  database lock, stores the file, and then settles the reservation. If anything
  fails, both the file and the reservation are removed.
- **Protect the disk:** uploads stop when a drive has less than 512 MB free.
- **Earn it:** only verified landlords can upload listing photos.
- Files get random names, so a file name reveals nothing about a person.
- Scheduled jobs delete expired files and release forgotten reservations.

## Alternatives

Celery for the scheduled jobs. Rejected: two `systemd` timers do the same work with
no extra service to run.

## Consequences

- The face photo is an ordinary upload. The app never calls it proof that a person
  was present.
- The scheduled jobs are a required part of any deployment.

Code: [`media.py`](../../backend/apps/core/media.py),
[`reservations.py`](../../backend/apps/core/reservations.py)
