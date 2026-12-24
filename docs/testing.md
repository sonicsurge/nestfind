# Testing

The tests answer three questions: do the rules hold, do they hold when many people act
at once, and does the whole app work for a real user?

| Layer | What it proves | How many | Time |
|---|---|---|---|
| Backend (pytest) | Rules, permissions, file handling, limits | 459 tests, 87% branch coverage | about 40 seconds |
| Frontend (Node test runner) | API proxy, session renewal, script protection, redirects | 38 tests | about 30 seconds |
| API contract | The published API reference matches real answers | every read endpoint | part of the backend tests |
| Browser (Playwright) | Five complete user journeys, and what people see when something is refused | 13 tests, desktop and phone | about 30 seconds |
| Server scripts | The rehearsal machine and backup scripts are safe | 2 suites | a few seconds |

CI runs all of them on every pull request, together with linting, type checks,
dependency audits, a secret scan of the full history, and a start of the documented
Docker demo. It fails if branch coverage drops below 84%.

## Tests worth reading

- **At the same moment.** Uploads race for the last free space, and sign-in attempts race
  past a limit. The tests use real threads and real PostgreSQL locks:
  [`test_quota_concurrency.py`](../backend/apps/core/tests/test_quota_concurrency.py),
  [`test_login_backoff_race.py`](../backend/apps/accounts/tests/test_login_backoff_race.py).
- **A month of attack in seconds.** A test moves the clock forward and counts how many
  password guesses get through:
  [`test_login_guess_budget.py`](../backend/apps/accounts/tests/test_login_guess_budget.py).
- **Documentation that cannot lie.** One test signs in as each role, uses the API, and
  compares every answer with the published reference:
  [`test_openapi_contract.py`](../backend/apps/core/tests/test_openapi_contract.py).
- **The main promise.** A browser test tries to record a fee too early and is refused,
  then completes the viewing and succeeds:
  [`scout-search.spec.ts`](../e2e/tests/scout-search.spec.ts).

## Run them

**Backend.** Tests refuse to run without a separate test database, so they can never
touch real data. Start a throwaway one:

```bash
docker run --rm --detach --name nestfind-test-db --publish 127.0.0.1:55432:5432 --env POSTGRES_USER=test --env POSTGRES_PASSWORD=test --env POSTGRES_DB=nestfind_test_local postgres:16
```

```bash
cd backend && NESTFIND_TEST_DATABASE_URL=postgres://test:test@127.0.0.1:55432/nestfind_test_local .venv/bin/python -m pytest -n auto --cov
```

```bash
docker stop nestfind-test-db
```

**Frontend.** The security tests need a production build:

```bash
cd frontend && npm run lint && npm run typecheck && NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL=privacy@example.com npm run build && npm run test:security
```

**Browser.** Start the [Docker demo](../README.md#run-it) first, then:

```bash
cd e2e && npm ci && npx playwright install chromium && npm test
```

These tests create data, and accounts have daily limits. After a few runs, start from
a fresh demo with `docker compose down -v`.

**Server scripts:**

```bash
bash deploy/qemu/tests/test-qemu-safety.sh && bash deploy/qemu/tests/test-backup-script.sh
```

## What is not covered

- Most frontend pages have no unit tests. The browser journeys cover the main paths.
- There are no load tests.
- Accessibility has been checked by using labels and roles in the browser tests, not
  by a full audit.
