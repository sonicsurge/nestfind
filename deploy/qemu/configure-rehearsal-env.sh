#!/usr/bin/env bash
# Generate fresh, VM-only settings after cloudflared prints its random HTTPS
# hostname. Run as root; it deliberately refuses a stable/custom hostname.
set -euo pipefail

: "${NESTFIND_PUBLIC_URL:?Set https://<generated>.trycloudflare.com}"
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }

if [[ -n "${NESTFIND_ALLOWED_MAIL:-}" && "${NESTFIND_UNPROTECTED_SYNTHETIC_TEST:-}" == "1" ]]; then
  echo "Choose either NESTFIND_ALLOWED_MAIL or the default link-only tunnel, not both." >&2
  exit 1
fi
if [[ -z "${NESTFIND_ALLOWED_MAIL:-}" ]]; then
  echo "WARNING: configuring a link-only Quick Tunnel; anyone with the URL can reach this synthetic guest." >&2
fi
if [[ -n "${NESTFIND_QEMU_DEMO_SEED:-}" && "${NESTFIND_QEMU_DEMO_SEED}" != "1" ]]; then
  echo "NESTFIND_QEMU_DEMO_SEED must be exactly 1 when set." >&2
  exit 1
fi

python3 - "$NESTFIND_PUBLIC_URL" "${NESTFIND_ALLOWED_MAIL:-}" <<'PY'
import re
import sys
from urllib.parse import urlparse

url = urlparse(sys.argv[1])
if url.scheme != "https" or not url.hostname or not url.hostname.endswith(".trycloudflare.com") or url.path not in ("", "/") or url.query or url.fragment:
    raise SystemExit("NESTFIND_PUBLIC_URL must be the generated canonical https trycloudflare origin.")
emails = [email.strip() for email in sys.argv[2].split(",") if email.strip()]
if emails and any(not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) for email in emails):
    raise SystemExit("NESTFIND_ALLOWED_MAIL must be one or more comma-separated email addresses.")
PY

readonly hostname="${NESTFIND_PUBLIC_URL#https://}"
secret_key="$(openssl rand -base64 48 | tr -d '\n')"
readonly secret_key
umask 027
cat > /etc/nestfind/backend.env <<EOF
DJANGO_SETTINGS_MODULE=config.production_settings
DEBUG=false
SECRET_KEY=${secret_key}
ALLOWED_HOSTS=${hostname}
DATABASE_URL=postgresql:///nestfind?host=/var/run/postgresql
FRONTEND_URL=https://${hostname}
CORS_ORIGINS=https://${hostname}
TRUSTED_BFF_IPS=127.0.0.1
SECURITY_CACHE_URL=redis://127.0.0.1:6379/0
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=127.0.0.1
EMAIL_PORT=1025
EMAIL_USE_TLS=false
DEFAULT_FROM_EMAIL=nestfind-rehearsal@invalid.example
PRIVACY_SUPPORT_EMAIL=privacy-rehearsal@invalid.example
MEDIA_ROOT=/var/nestfind/media/public
PRIVATE_MEDIA_ROOT=/var/nestfind/media/private
STATIC_ROOT=/var/nestfind/static
MEDIA_URL=/media/
EOF
cat > /etc/nestfind/frontend.env <<EOF
NODE_ENV=production
# The BFF resolves this generated hostname locally to preserve Django's public
# Host validation while never sending the request through the public tunnel.
API_ORIGIN=http://${hostname}:8000
NESTFIND_EDGE_CLIENT_IP_HEADER=X-Nestfind-Client-IP
NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL=privacy-rehearsal@invalid.example
EOF
chown root:nestfind /etc/nestfind/backend.env /etc/nestfind/frontend.env
chmod 0640 /etc/nestfind/backend.env /etc/nestfind/frontend.env

# Keep the generated tunnel hostname on the private loopback backend for this
# one disposable staging session. The marker makes later tunnel runs replace
# rather than accumulate mappings.
sed -i '/# nestfind-qemu-upstream$/d' /etc/hosts
printf '127.0.0.1 %s # nestfind-qemu-upstream\n' "$hostname" >> /etc/hosts

# The management commands run before systemd reads EnvironmentFile=, so load
# the just-written settings explicitly.  This keeps deploy checks, migrations,
# and static collection on the same production-shaped database/cache/origin
# configuration that the service units will receive.
set -a
. /etc/nestfind/backend.env
set +a

runuser --user=nestfind -- /var/nestfind/current/.venv/bin/python /var/nestfind/current/backend/manage.py check --deploy
runuser --user=nestfind -- /var/nestfind/current/.venv/bin/python /var/nestfind/current/backend/manage.py migrate --noinput
if [[ "${NESTFIND_QEMU_DEMO_SEED:-}" == "1" ]]; then
  echo "Seeding approved synthetic QEMU staging demo data; the testing flag is scoped to this command." >&2
  # --credentials-out receives a 0600 file written by seed_demo itself.
  # The host reads it via scp after the guest finishes; it is never printed to
  # stdout or logged. mode 0600 is set by seed_demo; chown reinforces it.
  runuser --user=nestfind -- env NESTFIND_TESTING=1 \
    /var/nestfind/current/.venv/bin/python /var/nestfind/current/backend/manage.py seed_demo \
    --credentials-out /var/nestfind/demo-credentials
  chown nestfind:nestfind /var/nestfind/demo-credentials
  chmod 0600 /var/nestfind/demo-credentials
fi
runuser --user=nestfind -- /var/nestfind/current/.venv/bin/python /var/nestfind/current/backend/manage.py collectstatic --noinput
systemctl restart nestfind-backend nestfind-frontend
# Scheduled jobs: enable after migrations so the first run sees the schema.
systemctl enable --now nestfind-lifecycle.timer nestfind-reservations.timer
for service in nestfind-backend nestfind-frontend; do
  for _ in $(seq 1 30); do
    systemctl is-active --quiet "$service" && break
    sleep 1
  done
  if ! systemctl is-active --quiet "$service"; then
    echo "Service did not become active: $service" >&2
    systemctl --no-pager --full status "$service" >&2 || true
    exit 1
  fi
done
# BFF upstream health probe (ADR-010): verify that Django
# accepts requests from the BFF using the public hostname via the /etc/hosts
# loopback mapping.  A 400 here means the mapping above did not take effect.
# The BFF also passes on that the visitor used HTTPS; without it Django answers
# with a redirect to HTTPS (301).
bff_status="$(curl -s -o /dev/null -w "%{http_code}" \
  -H "Host: ${hostname}" -H "X-Forwarded-Proto: https" \
  http://127.0.0.1:8000/api/v1/health/)"
if [[ "${bff_status}" != "200" ]]; then
  echo "BFF health probe failed: http://127.0.0.1:8000/api/v1/health/ returned ${bff_status}" >&2
  echo "Ensure /etc/hosts maps ${hostname} to 127.0.0.1 and API_ORIGIN matches." >&2
  exit 1
fi
echo "BFF health probe: 200 OK (${hostname} -> 127.0.0.1:8000)"
echo "Configured ${hostname}. QEMU demo data is not persisted as a service setting."
