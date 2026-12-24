# Nestfind

Student housing near Kenyan universities. Monorepo: Django REST API + Next.js + PostgreSQL.

## Run it with Docker

The only requirement is Docker with Compose.

```bash
docker compose up --build
```

The first build takes a few minutes. When the log shows `Ready`, open
[http://localhost:3000](http://localhost:3000). To see the demo logins, which are
generated on your computer, run this in a second terminal:

```bash
docker compose exec backend cat /var/lib/nestfind/demo-credentials
```

- Sign in with Chrome, Edge, or Firefox. Session cookies are marked `Secure`, and
  some browsers, such as Safari, reject those on plain `http://localhost`.
- Port 3000 in use? Run `NESTFIND_PORT=3100 docker compose up --build` instead.
- Emails, such as password reset links, appear in `docker compose logs backend`.
- `docker compose down -v` stops everything and erases the demo data.

As in production, only the web app is reachable from outside. Django, PostgreSQL,
and Redis stay on a private network.

## Run it for development

You need Python 3.14, Node.js 20 or newer, and Docker with Compose.

Start the complete local development stack from the repository root:

```bash
./scripts/local.sh start
```

It creates missing local dependencies and `.env`, starts Docker PostgreSQL and
Redis, migrates, seeds the Nairobi/Kiambu demo data, then starts Django and
Next.js. Visit [http://localhost:3000](http://localhost:3000).

Stop it without deleting your local database volume:

```bash
./scripts/local.sh stop
```

Inspect its process and Docker state, including the log directory, with:

```bash
./scripts/local.sh status
```

The first start creates the demo accounts with random passwords and saves them to
a private file. They stay valid until the local database is erased. To read them:

```bash
cat "${XDG_CONFIG_HOME:-$HOME/.config}/nestfind/local-demo-credentials"
```

The demo has these accounts:

| Account | What you will see |
|---|---|
| `demo.seeker@nestfind.local` | A search in progress: viewings, scout notes and a chat |
| `demo.student@nestfind.local` | A new housing brief, waiting for a scout |
| `demo.poster@nestfind.local` | A verified landlord with 34 homes, from draft to published |
| `demo.scout@nestfind.local` | Five assigned searches, one at each stage |
| `demo.admin@nestfind.local` | Listings and ID documents to review, a report, and fees |
| `demo.poster.pending@nestfind.local` | A landlord whose ID check is still waiting |
| `demo.poster.letter@nestfind.local` | The same, with a university letter |

The same file holds a guardian link, which opens without an account. All homes and
people are invented. The photos are public domain, and
[each one is credited](backend/apps/listings/demo/photos/CREDITS.md).

- API health: [http://127.0.0.1:8000/api/v1/health/](http://127.0.0.1:8000/api/v1/health/) → `{"status":"ok"}`
- App: [http://localhost:3000](http://localhost:3000)
- Browse (student): [http://localhost:3000/browse/student](http://localhost:3000/browse/student)
- Browse (general): [http://localhost:3000/browse/general](http://localhost:3000/browse/general)
- Register: [http://localhost:3000/register](http://localhost:3000/register)
- Login: [http://localhost:3000/login](http://localhost:3000/login)
- Django Admin: [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/) — `demo.admin@nestfind.local`

The browser talks to the Next.js app only. App Router handlers under `/api` and `/media` proxy to Django (`NEXT_PUBLIC_API_URL`, default `http://127.0.0.1:8000`). The launcher keeps Django running while you use browse.

```bash
curl -s http://127.0.0.1:8000/api/v1/health/
```

## Run the disposable QEMU staging VM

Use this from the Fedora host when you need the production-shaped, public
synthetic staging environment rather than localhost. It resets the named VM to
its clean snapshot, packages the current safe workspace files, deploys them,
loads the README demo seed, verifies the guest boundary, and prints a newly
generated Cloudflare URL.

```bash
./deploy/qemu/staging.sh start
```

The command may prompt for the SSH key passphrase and then the guest `sudo`
password. They are interactive only and are never written to the repository or
the launcher. Its public URL is deliberately **unprotected** for this approved
synthetic-data-only test path: keep it private and do not use it with real data.
The chosen QEMU clean snapshot must already contain the staging public SSH key;
the one-time setup and safe new-snapshot procedure are in
[`deploy/qemu/README.md`](deploy/qemu/README.md#required-one-time-ssh-baseline-setup).

When you are finished, shut the guest down and revoke the temporary tunnel:

```bash
./deploy/qemu/staging.sh stop
```

After a laptop restart, run these commands before `start`:

```bash
eval "$(ssh-agent -s)"
ssh-add ~/.ssh/nestfind-qemu-staging
./deploy/qemu/staging.sh start
```

See
[`deploy/qemu/README.md`](deploy/qemu/README.md) for prerequisites, manual
recovery, and the protected-tunnel alternative. Direct public-VPS templates are
intentionally deferred and documented in [`deploy/README.md`](deploy/README.md).

### Auth (PR-01)

| Method | Path | Notes |
|--------|------|--------|
| POST | `/api/v1/auth/register/` | Roles: `seeker`, `student`, `poster` only |
| POST | `/api/v1/auth/login/` | Returns JWT access + refresh |
| POST | `/api/v1/auth/refresh/` | Refresh access token |
| POST | `/api/v1/auth/logout/` | Blacklist refresh (Bearer required) |
| POST | `/api/v1/auth/password-reset/` | Emails reset link (console in local) |
| GET | `/api/v1/auth/me/` | Current user (Bearer required) |

### Verification (PR-02)

| Method | Path | Notes |
|--------|------|--------|
| POST | `/api/v1/poster/verification/apply/` | Poster JWT, multipart (`id_front`, `id_back`, `selfie`, optional `approval_letter`) |
| GET | `/api/v1/poster/verification/status/` | Latest application + badge flags |

ID documents are stored under `PRIVATE_MEDIA_ROOT` (default `backend/private_media/`) and are **not** publicly URL-reachable. Staff review and approve/reject in Django Admin (`/admin/` → Verification applications). Poster UI: [/dashboard/poster/verification](http://localhost:3000/dashboard/poster/verification).

Listing submit is gated on Verified Poster (`is_verified_poster`). Poster UI: [/dashboard/poster/listings](http://localhost:3000/dashboard/poster/listings).

### Universities & listings (PR-03)

| Method | Path | Notes |
|--------|------|--------|
| GET | `/api/v1/universities/` | Active universities (public) |
| POST/PATCH | `/api/v1/admin/universities/` | Staff JWT |
| GET | `/api/v1/property-types/` | System + custom types (public) |
| GET | `/api/v1/listings/` | **Published only** — filters: `mode`, `university_id`, `location`, `budget_*`, `property_type`, `bedrooms`, `furnished`, `utilities`, `verification_badge`, `max_distance_km`, `page` |
| GET | `/api/v1/listings/{id}/` | Public detail (move-in fields + `pin_precision`; no phones) |
| GET | `/api/v1/listings/{id}/contact/` | Poster (+ caretaker) — JWT required (ADR-004 amended; exact pin still viewing-gated) |
| POST | `/api/v1/listings/{id}/report/` | Report listing — JWT; reasons include `pay_before_viewing` |
| GET/POST | `/api/v1/poster/listings/` | Poster JWT — list / create draft |
| PATCH | `/api/v1/poster/listings/{id}/` | Update draft/rejected; published/archived may PATCH `viewing_scheduled_at` and `status` (`published`/`archived`/`draft`) |
| POST | `/api/v1/poster/listings/{id}/photos/` | Multipart `image` (max 10) |
| POST | `/api/v1/poster/listings/{id}/submit/` | Requires Verified Poster |
| GET | `/api/v1/admin/listings/pending/` | Staff moderation queue |
| POST | `/api/v1/admin/listings/{id}/approve/` | Publish |
| POST | `/api/v1/admin/listings/{id}/reject/` | Body: `{ "reason": "..." }` |

### Scout pipeline (PR-06)

| Method | Path | Notes |
|--------|------|--------|
| GET/POST | `/api/v1/seeker/briefs/` | Seeker/student JWT — list own / submit brief |
| GET | `/api/v1/seeker/briefs/{id}/` | Client tracker payload + stage logs |
| GET | `/api/v1/scout/briefs/` | Scout JWT — assigned briefs (`?stage=`) |
| PATCH | `/api/v1/scout/briefs/{id}/stage/` | Advance stage / add notes; fee-paid blocked before viewings |
| GET | `/api/v1/admin/briefs/` | Staff — all briefs |
| GET | `/api/v1/admin/briefs/unassigned/` | Staff — brief-stage queue |
| GET | `/api/v1/admin/briefs/scouts/` | Staff — scout dropdown |
| POST | `/api/v1/admin/briefs/{id}/assign-scout/` | Body: `{ "scout_id": "…" }` → stage `scouting` |
| PATCH | `/api/v1/admin/briefs/{id}/` | Quote/fee/lease flags (fee paid only at viewings+) |

UI: [/dashboard/seeker](http://localhost:3000/dashboard/seeker) (or student) brief form + tracker, [/dashboard/scout](http://localhost:3000/dashboard/scout), [/dashboard/admin](http://localhost:3000/dashboard/admin).

Listing photos live under `MEDIA_ROOT` (default `backend/media/`) and are served at `MEDIA_URL` in DEBUG. ID documents remain under `PRIVATE_MEDIA_ROOT` and are never public.

Set `NEXT_PUBLIC_API_URL` and `CORS_ORIGINS` in `.env` (see `.env.example`).

**Scout / Admin:** do not self-register. Create via Django admin or:

```bash
cd backend && source .venv/bin/activate
python manage.py createsuperuser
```

If you already ran PR-00 migrations against an empty custom-user DB, a normal `migrate` is enough. If you previously migrated with Django’s default `User` and then pull PR-01, reset local Postgres (`docker compose down -v && docker compose up -d`) and migrate again — custom `AUTH_USER_MODEL` cannot be bolted onto an existing default-user schema.

## Project layout

| Path | Role |
|------|------|
| `backend/` | Django 5 + DRF (`config/`, `apps/core`, `apps/accounts`, `apps/verification`, `apps/universities`, `apps/listings`, `apps/scouts`) |
| `frontend/` | Next.js App Router (TypeScript + Tailwind) |
| `deploy/` | Nginx, systemd, backup, and QEMU rehearsal scripts, plus their runbooks |
| `scripts/local.sh` | Host start, stop, and status |
| `docker-compose.yml` | The whole app with demo data, in Docker |
| `docker-compose.dev.yml` | PostgreSQL 16 and Redis for `scripts/local.sh` |
| `docs/sdlc/DECISIONS.md` | Architecture decision records |
| `docs/security/` | Data-flow inventory, finding map, and rehearsal evidence |

## Tests & lint

```bash
# Backend
cd backend && source .venv/bin/activate
ruff check .
pytest -n auto --cov

# Frontend
cd frontend
npm run lint
npm run typecheck

# Browser tests, against the running Docker demo
cd e2e
npm ci
npx playwright install chromium
npm test
```

The browser tests follow real journeys: browsing as a visitor, registering,
publishing a listing through staff review, a scouted search up to its fee, and a
guardian link. They create data, and accounts have daily limits, so start from a
fresh demo (`docker compose down -v`) after a few runs.

CI runs the same checks on push via `.github/workflows/ci.yml`.

## Docs

The [API reference](docs/api/openapi.yaml) covers every endpoint. CI regenerates it
and compares it with real responses, so it cannot fall behind the code. After you
change an endpoint, update `backend/config/openapi.py` and run this in `backend/`:

```bash
python manage.py spectacular --settings=config.openapi_settings --validate --fail-on-warn --file ../docs/api/openapi.yaml
```

Start with the [architecture decisions](docs/sdlc/DECISIONS.md) and the [data-flow inventory](docs/security/data-flow-inventory.md).

## Safe backend tests

Backend tests require a disposable PostgreSQL database and never read the
repository `.env` file. Start an empty local database named with the required
`nestfind_test_` prefix, then run:

```bash
NESTFIND_TEST_DATABASE_URL=postgres://nestfind:nestfind@127.0.0.1:55439/nestfind_test_local \
  backend/.venv/bin/pytest backend
```

The test configuration creates and removes its own public/private media roots,
uses in-memory email/cache, and rejects any other database host or name.
