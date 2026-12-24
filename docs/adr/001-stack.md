# ADR-001: Django REST Framework, Next.js and PostgreSQL

**Status:** accepted, August 2026

## Context

One person builds and runs the project. It needs strict business rules, private
file handling, staff tools, and fast public pages.

## Decision

- **Django 5 with Django REST Framework** holds all rules and data. Its ORM,
  migrations, transactions and admin site cover much of the work.
- **PostgreSQL** is the only database, also in tests, because the rules rely on row
  locks and constraints.
- **Next.js with the App Router** renders the web app and sits between the browser
  and Django ([ADR-010](010-backend-for-frontend.md)).

## Consequences

- Two languages and two build systems to maintain.
- The API can later serve a mobile app without changes to the rules.
- Staff use pages in the web app. Django's admin site stays as a backup.
