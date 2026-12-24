# Architecture

Nestfind is a web app in two parts: a **Next.js** server that people's browsers talk
to, and a **Django** API that holds every rule and all data.

## The big picture

```mermaid
flowchart LR
    visitor["Visitors, seekers,<br/>students, landlords,<br/>scouts, staff"]
    guardian["Parent or guardian<br/>(link only, no account)"]
    subgraph server["Server"]
        nginx["Nginx<br/>HTTPS, headers"]
        next["Next.js<br/>pages and API proxy"]
        django["Django REST Framework<br/>rules and data"]
        pg[("PostgreSQL")]
        redis[("Redis<br/>rate limits")]
        files[("Private files<br/>IDs, chat, photos")]
        jobs["Scheduled jobs<br/>expiry, clean-up, backup"]
    end
    osm["OpenStreetMap<br/>map images"]
    mail["Email service"]

    visitor --> nginx
    guardian --> nginx
    nginx --> next
    next -- "adds the session token" --> django
    django --> pg
    django --> redis
    django --> files
    django --> mail
    jobs --> pg
    jobs --> files
    visitor -. "approximate area only" .-> osm
```

| Part | Job | Reachable from |
|---|---|---|
| Nginx | Ends HTTPS, adds security headers, limits request size | The internet |
| Next.js | Renders pages, keeps sessions in cookies, checks and forwards API calls | Nginx only |
| Django (Gunicorn) | Permissions, rules, validation, files | Next.js only |
| PostgreSQL, Redis | Data; shared counters for rate limits | Django only |

In the Docker demo, Nginx is left out and only Next.js is published.

## What happens when someone signs in

Page scripts never see a token ([ADR-010](adr/010-backend-for-frontend.md)).

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant N as Next.js
    participant D as Django
    participant R as Redis

    B->>N: email and password
    N->>D: forward, with the real client address
    D->>R: reserve one attempt for this account
    alt too many attempts
        D-->>B: 429, try again later
    else allowed
        D->>D: check the password
        D-->>N: access and refresh token, user
        N-->>B: user only, tokens in HttpOnly cookies
    end

    Note over B,D: later, on any request
    B->>N: request with cookies
    N->>D: request with Authorization header
    D->>D: is the token's session version still current?
    alt access token expired
        N->>D: renew once, shared by parallel requests
        D-->>N: new tokens, old refresh token is now useless
    end
    D-->>B: answer, never cached if private
```

Signing out or changing a password raises the account's session version. Every token
issued before that moment stops working on its next use.

## How a listing becomes public

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> PendingReview: verified landlord submits
    PendingReview --> Published: staff approve, text scan passed
    PendingReview --> Rejected: staff reject, with a reason
    Rejected --> PendingReview: landlord edits and resubmits
    Published --> Draft: landlord edits
    Published --> Archived: landlord takes it offline
    Archived --> Published: landlord restores
    Published --> Held: staff take it down
    Held --> Published: staff only

    note right of Held
        A hold blocks every route back
        that a landlord could use.
    end note
```

Every arrow into *Published* checks again, under a lock, that the landlord is still
verified. The public photo exists only while the listing is published
([ADR-012](adr/012-photo-publication.md), [ADR-014](adr/014-verified-landlords.md)).
In the database, a hold is a separate mark on an archived or draft listing.

## How a scouted search moves

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Brief: client submits
    Brief --> Scouting: staff assign a scout
    Scouting --> Viewings: scout adds a note
    Viewings --> Negotiation: at least one completed viewing
    Negotiation --> Documentation
    Documentation --> Completed
    Completed --> [*]
```

A viewing has its own steps: **scheduled**, **attended** (the scout reports), and
**completed** (the client confirms). Staff can record a fee only after a completed
viewing ([ADR-016](adr/016-viewings-and-fees.md)).

## Inside the code

```text
backend/
  config/            settings for development, tests and production
  apps/
    accounts/        users, sessions, rate limits, sign-in protection
    verification/    identity documents and staff decisions
    universities/    campuses
    listings/        homes, photos, reports, contact grants, demo content
    scouts/          briefs, stages, viewings, fees, chat, guardian links
    content/         editable site text
    lifecycle/       account deletion, expiry, clean-up of files
    core/            shared: upload checks, storage limits, headers, errors, logs
frontend/
  app/               pages, and the API proxy in app/api/[...path]
  lib/               proxy rules, session renewal, script protection, API calls
deploy/              Nginx, systemd, backup, and the rehearsal machine
e2e/                 browser tests
```

Three habits keep the backend predictable:

- **Views stay thin.** They check who is asking and shape the answer. Rules live in
  each app's `services.py`.
- **Money, trust and files change under a lock.** A service locks the rows it needs,
  checks the rule, writes, and records who did it, all in one transaction. The most
  important rules are database constraints too.
- **Only written texts reach people.** A service refuses a request with a `RuleError`,
  whose text is a sentence for the user. Any other error becomes a logged server error,
  and its text stays on the server.

## Known limits

- Pages are rendered for every request, because each needs its own script code.
- Shared session renewal works within one Next.js process.
- Chat asks for new messages at intervals instead of receiving them instantly.
- The distance filter looks at up to 500 homes and calculates distances in Python.
  A bigger site would use PostGIS.

**Next:** [data model](data-model.md) · [security](security.md) ·
[all decisions](adr/README.md)
