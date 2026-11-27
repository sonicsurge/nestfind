# Direct VPS deployment templates

The active synthetic staging target is the persistent QEMU guest documented in
[`qemu/README.md`](qemu/README.md). From the Fedora host, use
`./deploy/qemu/staging.sh start` to launch it with approved synthetic demo data
and a temporary test URL, then `./deploy/qemu/staging.sh stop` to revoke it.

This directory's templates instead prepare a future **direct-public VPS**.
They are not a production admission decision and remain inert until an operator
replaces placeholders, installs certificates, provisions secret files, and
performs the PR-10 re-audit.

## Trust boundary

`Nginx (public :443)` → `Next.js BFF (127.0.0.1:3000)` →
`Gunicorn/Django (127.0.0.1:8000)`.

Nginx overwrites `X-Nestfind-Client-IP` and `X-Forwarded-Proto`; the Next BFF
forwards these restricted values to Django. Do not publish ports 3000 or 8000,
and do not permit a second proxy to send these headers unless the design and
`TRUSTED_BFF_IPS` have been reviewed.

## Deferred direct-VPS operator steps

1. Create a non-login `nestfind` service user and the `/var/nestfind` layout.
   Make `/var/nestfind/media/private` readable only by that user; create a
   distinct `/var/nestfind/static` root; never create a Nginx `alias` for
   private media.
2. Install locked backend dependencies, including Gunicorn, from
   `backend/requirements.lock`; build the frontend with its lockfile. Copy the
   systemd templates to `/etc/systemd/system/` without the `.template` suffix.
   Also install and enable the scheduled jobs (PR-9.43): copy
   `nestfind-lifecycle.{service,timer}.template` (hourly `run_data_lifecycle`)
   and `nestfind-reservations.{service,timer}.template` (every 15 minutes
   `reconcile_byte_reservations`) the same way, then
   `systemctl enable --now nestfind-lifecycle.timer nestfind-reservations.timer`
   and check `systemctl list-timers 'nestfind-*'`. Runs are oneshot, serialised
   by `flock` (an overlapping run is skipped), and stderr alerts reach the
   journal at error priority. Without them ID documents outlive the 90-day
   retention limit and open byte reservations are never released.
3. Create `/etc/nestfind/backend.env` and `/etc/nestfind/frontend.env` from
   `.env.production.example`, owned `root:nestfind` and mode `0640`. Keep all
   database, Redis, and mail credentials out of the repository and shell
   history. `API_ORIGIN` and `NESTFIND_EDGE_CLIENT_IP_HEADER` belong only in
   the frontend file; Django settings belong in the backend file.

   **BFF upstream host rule (ADR-010 / FE-12):** `API_ORIGIN` in
   `frontend.env` must use the public hostname (the same value as
   `ALLOWED_HOSTS`), not `127.0.0.1`. Django's production settings reject any
   request whose `Host` header is not in `ALLOWED_HOSTS`; a loopback origin
   causes every BFF request to return 400. After writing `frontend.env`, add a
   loopback mapping so TCP still stays on the same server:

   ```
   echo "127.0.0.1 <hostname>  # nestfind-bff-upstream" >> /etc/hosts
   ```

   Verify before starting services:

   ```bash
   curl -s -o /dev/null -w "%{http_code}" \
     -H "Host: <hostname>" http://127.0.0.1:8000/api/v1/health/
   # Must print 200
   ```

4. Replace `__STAGING_HOSTNAME__` in the Nginx template, obtain the
   certificate, run `nginx -t`, then enable the site. Bind PostgreSQL and Redis
   to private service networks/loopback only; Nginx is the sole public app
   listener.
5. Start both services, run migrations and `collectstatic` as the service user,
   then prove two Gunicorn workers use the shared Redis throttle. Do not run
   `seed_demo` on a direct VPS. PR-10 supplies the authorized test matrix and
   the evidence contract.

The Nginx template serves `/static/` from disk and returns 404 for `/media/`.
Public listing photos are released only through state-checked Nestfind API
responses (ADR-012). Verify that during PR-10; a successful config test does
not prove an object is authorized for public delivery.

## Backup timer (PR-9.51 / PR-9.55)

The backup script (`deploy/backup/backup.sh.template`) writes no plaintext to
disk at any point; `pg_dump` and `tar` pipe directly through `age`.

### Install

The service unit (`deploy/systemd/nestfind-backup.service.template`) runs the
script from a fixed installed path, **not** from the release tree.  Install it
once (and after every update to the script) as root:

```bash
install -d -o root -g root -m 0755 /usr/local/lib/nestfind
install -o root -g root -m 0755 \
  /var/nestfind/current/deploy/backup/backup.sh.template \
  /usr/local/lib/nestfind/backup.sh
```

### Configuration

Create `/etc/nestfind/backup.env` from `deploy/backup/backup.env.example`,
owned `root:nestfind`, mode `0640`.  The required keys are:

| Key | VPS default | Notes |
|---|---|---|
| `BACKUP_AGE_RECIPIENT` | — | age public key; see §7.4 key-custody runbook |
| `BACKUP_DESTINATION` | — | rclone remote:bucket/path |
| `NESTFIND_BACKUP_CONFIRMED` | — | `synthetic-staging` or `real-data-approved-YYYY-MM-DD` |
| `NESTFIND_PYTHON` | `/var/nestfind/venv/bin/python` | Override only on non-VPS layouts |
| `NESTFIND_BACKEND_DIR` | `/var/nestfind/backend` | Override only on non-VPS layouts |

Both `NESTFIND_PYTHON` and `NESTFIND_BACKEND_DIR` must be absolute paths to
existing files or directories; the script exits non-zero and names the variable
if either check fails.

See `docs/sdlc/10-Deployment-Operations.md` §7 for the full key-custody
runbook and first-run PR-10 evidence requirement.
