# Local development

To only *try* the app, use the [Docker demo](../README.md#run-it). This page is for
changing the code.

## What you need

- Python 3.14
- Node.js 24, the version that CI and Docker use
- Docker with Compose, for PostgreSQL and Redis

## Start and stop

```bash
./scripts/local.sh start
```

The first start installs everything, creates `.env` from
[`.env.example`](../.env.example), and loads the demo. Then open
[http://localhost:3000](http://localhost:3000). Code changes appear without a restart.

```bash
./scripts/local.sh status
```

```bash
./scripts/local.sh stop
```

**Demo logins.** Each database gets its own random passwords:

```bash
cat "${XDG_CONFIG_HOME:-$HOME/.config}/nestfind/local-demo-credentials"
```

Django's admin site is at [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/),
with the `demo.admin` account. Emails appear in the backend log, whose folder is shown
by `status`.

**Start over with an empty database:**

```bash
docker compose -f docker-compose.dev.yml down -v
```

## Before you commit

```bash
backend/.venv/bin/pip install pre-commit && backend/.venv/bin/pre-commit install
```

The hooks check formatting, Ruff, ESLint and leaked secrets. For the test suites, see
[testing](testing.md).

## Common tasks

**Change a model:**

```bash
cd backend && .venv/bin/python manage.py makemigrations
```

**Change an API endpoint.** Describe it in
[`config/openapi.py`](../backend/config/openapi.py), then rebuild the reference. A test
fails if you forget:

```bash
cd backend && .venv/bin/python manage.py spectacular --settings=config.openapi_settings --validate --fail-on-warn --file ../docs/api/openapi.yaml
```

**Change a Python package.** Edit `requirements.in`, then rebuild `requirements.txt`,
which locks every version. For Django, also update `REVIEWED_DJANGO_RELEASE` after
reading the release notes:

```bash
cd backend && .venv/bin/pip install pip-tools && .venv/bin/pip-compile --generate-hashes --output-file requirements.txt requirements.in
```

## If something goes wrong

| What you see | What to do |
|---|---|
| Port 3000, 5432, 6379 or 8000 is in use | Stop the other program, or use the Docker demo, which needs only one port |
| "No saved demo logins found" | The database is older than the saved file. Start over with an empty database |
| Too many requests (429) when signing in | Wait a minute. Sign-in is limited to 20 attempts a minute |
| Sign-in does nothing in Safari with the Docker demo | Use Chrome, Edge or Firefox. Safari may refuse secure cookies on plain `http://localhost` |
