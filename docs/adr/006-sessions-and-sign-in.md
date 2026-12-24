# ADR-006: Short sessions that can be ended at once

**Status:** accepted, August 2026. Extended until December 2026.

## Context

The API uses signed tokens (JWT). Such a token normally stays valid until it
expires, even after a password change. Sign-in and registration pages also tend to
reveal which emails have accounts.

## Decision

- Access tokens last 15 minutes. Refresh tokens last 7 days and work once.
- Each account has a **session version**. It is part of every token and is checked
  on every request. Signing out, resetting a password, or a password change by
  staff raises the version, which ends every session of that account immediately.
- Registering gives the same answer for new and existing emails, and never signs
  the person in.
- Failed sign-ins are limited per IP address and per account. The limiter reserves
  an attempt *before* it checks the password, so many requests sent at the same
  moment cannot slip past it.
- "Is an administrator" and "is staff" must always agree. The code and the database
  both enforce it.

## Consequences

- Every request with a token costs one database read.
- If the shared cache is down, sign-in is refused instead of being unprotected.
- [ADR-018](018-account-lockout.md) covers how the owner of an attacked account gets
  back in.
