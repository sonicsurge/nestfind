# Nestfind

**Rentals you can trust: verified landlords, scouts who view homes with you, and no
payment before a viewing.**

[![CI](https://github.com/sonicsurge/nestfind/actions/workflows/ci.yml/badge.svg)](https://github.com/sonicsurge/nestfind/actions/workflows/ci.yml)
[![Docker demo and browser tests](https://github.com/sonicsurge/nestfind/actions/workflows/docker.yml/badge.svg)](https://github.com/sonicsurge/nestfind/actions/workflows/docker.yml)
[![Coverage](https://raw.githubusercontent.com/sonicsurge/nestfind/badges/coverage.svg)](docs/testing.md)

A full-stack web app for finding homes and student housing in Kenya. Django REST
Framework and PostgreSQL hold the rules, and Next.js serves the pages.

[Run it](#run-it) · [Screenshots](docs/screenshots.md) · [How it works](#how-it-works) ·
[Documentation](docs/README.md) · [How I built this](docs/how-i-built-this.md)

[![Search results with prices on a map](docs/screenshots/browse-homes.webp)](docs/screenshots.md)

## The problem

Fake adverts and "viewing fees" for homes that do not exist are common in Kenya, and new
students are easy targets. Nestfind answers with three promises, enforced by the code:

- Every public home comes from a **landlord whose ID staff have checked**.
- **Nobody pays before a viewing** that both the scout and the client confirm.
- **Contact details and exact addresses** are shared with one person, for seven days.

## A quick tour

| | |
|---|---|
| [![A home with its photos](docs/screenshots/tour/listing.webp)](docs/screenshots/listing.webp)<br>**A home.** Visitors see the costs and an approximate area. Contact details stay private. | [![A search with its stages and viewings](docs/screenshots/tour/seeker-brief.webp)](docs/screenshots/seeker-brief.webp)<br>**A search with a scout.** The client follows every stage, viewing and note. |
| [![A scout's page for one search](docs/screenshots/tour/scout-search.webp)](docs/screenshots/scout-search.webp)<br>**The scout.** Books viewings and moves the search forward, one stage at a time. | [![Homes waiting for review](docs/screenshots/tour/admin-listings.webp)](docs/screenshots/admin-listings.webp)<br>**Staff review.** Every home waits here until a person has checked it. |

[See all 58 screenshots](docs/screenshots.md), for every role, on desktop and phone.

## Engineering highlights

| What | Why it is interesting | Code and test |
|---|---|---|
| **The browser never holds a token** | Next.js keeps sessions in `HttpOnly` cookies and calls the API itself. Parallel requests share one session renewal | [code](frontend/lib/bff-refresh.mjs) · [test](frontend/tests/bff-refresh.test.mjs) · [why](docs/adr/010-backend-for-frontend.md) |
| **Rules that cannot be skipped** | A fee needs a confirmed viewing. The service checks it under a lock, and the database refuses it too | [code](backend/apps/scouts/services.py) · [test](backend/apps/scouts/tests/test_viewing_finance.py) · [why](docs/adr/016-viewings-and-fees.md) |
| **Limits that hold under pressure** | Uploads reserve their space before they are stored, so parallel uploads cannot pass the limit together | [code](backend/apps/core/reservations.py) · [test](backend/apps/core/tests/test_quota_concurrency.py) · [why](docs/adr/011-uploaded-files.md) |
| **Sign-in that resists attack, without locking out the owner** | At most 26 password guesses a day and 55 a month, measured by a test that simulates the attack | [code](backend/apps/accounts/throttles.py) · [test](backend/apps/accounts/tests/test_login_guess_budget.py) · [why](docs/adr/018-account-lockout.md) |
| **Deletion that keeps evidence** | Personal data goes, and reports about a dishonest landlord stay, without the name | [code](backend/apps/lifecycle/services.py) · [test](backend/apps/lifecycle/tests/test_erasure_evidence.py) · [why](docs/adr/017-erasure-and-evidence.md) |
| **API docs that cannot fall behind** | A test uses the API as every role and compares each answer with the reference | [code](backend/config/openapi.py) · [test](backend/apps/core/tests/test_openapi_contract.py) · [reference](https://sonicsurge.github.io/nestfind/) |

## How it works

```mermaid
flowchart LR
    browser["Browser"] -- "cookies only" --> next["Next.js<br/>pages and API proxy"]
    next -- "session token" --> django["Django REST Framework<br/>rules and data"]
    django --> pg[("PostgreSQL")]
    django --> redis[("Redis<br/>rate limits")]
    django --> files[("Private files")]
```

- **Backend:** Python 3.14, Django 5.2, Django REST Framework, PostgreSQL 16, Redis
- **Frontend:** Next.js 15, React 19, TypeScript, Tailwind CSS 4, Leaflet
- **Quality:** pytest, Playwright, Ruff, ESLint, GitHub Actions
- **Operations:** Docker, Nginx, systemd, a rehearsal server in QEMU

More: [architecture](docs/architecture.md) · [data model](docs/data-model.md) ·
[API reference](https://sonicsurge.github.io/nestfind/) ·
[18 decisions](docs/adr/README.md)

## Run it

You need only [Docker](https://docs.docker.com/get-started/get-docker/) with Compose.

```bash
docker compose up --build
```

The first build takes a few minutes. When the log shows `frontend-1 | ✓ Ready`, open
[http://localhost:3000](http://localhost:3000). The demo logins are created on your
computer. To see them, run this in a second terminal:

```bash
docker compose exec backend cat /var/lib/nestfind/demo-credentials
```

| Sign in as | What you will see |
|---|---|
| `demo.seeker@nestfind.local` | A search in progress, with viewings, notes and a chat |
| `demo.poster@nestfind.local` | A verified landlord with 34 homes |
| `demo.scout@nestfind.local` | Five searches, one at each stage |
| `demo.admin@nestfind.local` | Listings and IDs to review, a report, and fees |
| `demo.student@nestfind.local` | A new request, waiting for a scout |

The file also has a guardian link, which opens without an account. Homes and people are
invented, and [the photos](backend/apps/listings/demo/photos/CREDITS.md) are public
domain.

<details>
<summary>If something does not work</summary>

- **Sign-in does nothing in Safari:** use Chrome, Edge or Firefox. Safari may refuse secure
  cookies on plain `http://localhost`.
- **Port 3000 is in use:** run `NESTFIND_PORT=3100 docker compose up --build`.
- **Looking for an email,** such as a password reset: run `docker compose logs backend`.
- **Start again from zero:** run `docker compose down -v`. It erases the demo data.

</details>

To change the code, see [local development](docs/local-development.md).

## Tests

Every pull request runs 438 backend tests (86% branch coverage), 38 frontend tests, five
user journeys in a real browser, dependency audits and a secret scan. The backend tests
use real PostgreSQL locks and real threads. [What is tested, and what is
not](docs/testing.md).

## Status

**Built and rehearsed, not deployed.** The app has run on a virtual machine that is set up
like a real server. Before real people can use it, [eight checks on a public
server](docs/security.md#still-open) must pass. It holds invented data only.

**Next steps:** a public server · M-Pesa payments · two-factor sign-in
([roadmap](https://github.com/sonicsurge/nestfind/labels/roadmap) ·
[changelog](CHANGELOG.md))

## About me

I am **Micaiah Nzue**, a computer science student in Kenya. I decided what Nestfind should
do and how it should be built, tested it, and merged every change. AI tools wrote the
code. [How I built this](docs/how-i-built-this.md) explains exactly how that worked.

**I am looking for remote full-stack roles and freelance projects.**

[LinkedIn](https://www.linkedin.com/in/micaiah-nzue-12aa24312/) · [GitHub](https://github.com/sonicsurge)

## License

You may read this code and run it on your own computer to evaluate it.
[All other rights are reserved](LICENSE).
