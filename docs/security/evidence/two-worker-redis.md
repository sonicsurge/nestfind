# Two-worker Redis throttle exercise (NF-SEC-007)

LocMem rate limits do not hold across Gunicorn workers. Production and QEMU
rehearsal set `SECURITY_CACHE_URL` to Redis so DRF throttles share state.

## Command (do not commit credentials)

```bash
# 1) Redis reachable from the app workers (example: loopback guest Redis)
export SECURITY_CACHE_URL=redis://127.0.0.1:6379/0

# 2) Start at least two Gunicorn workers against the same settings
#    (systemd units already use multiple workers on QEMU; locally:)
cd backend
gunicorn config.wsgi:application \
  --bind 127.0.0.1:8000 \
  --workers 2 \
  --env DJANGO_SETTINGS_MODULE=config.production_settings

# 3) Drive login failures past the throttle from one client IP
#    Expect HTTP 429 before 2× the per-worker LocMem budget would fire.
for i in $(seq 1 20); do
  curl -s -o /dev/null -w "%{http_code}\n" \
    -H 'Content-Type: application/json' \
    -d '{"email":"missing@invalid.example","password":"x"}' \
    http://127.0.0.1:8000/api/v1/auth/login/
done

```

## Observed result

Recorded on the QEMU rehearsal guest on 2026-11-21 with two Gunicorn workers
and Redis: 33 rejected logins (400) followed by 7 throttled responses (429)
through the public BFF login path. See [guest-summary.txt](guest-summary.txt).
