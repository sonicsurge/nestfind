#!/usr/bin/env bash
# Run once as root inside a newly installed disposable Ubuntu guest. It creates
# service boundaries but does not install an app release, create fixtures, or
# start a tunnel. MAILPIT_VERSION and MAILPIT_SHA256 must be pinned by the
# operator from Mailpit's published release checksums.
set -euo pipefail

: "${MAILPIT_VERSION:?Set a pinned Mailpit release version.}"
: "${MAILPIT_SHA256:?Set its published SHA-256 checksum.}"

[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
command -v curl >/dev/null || { echo "curl is required." >&2; exit 1; }

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
  age ca-certificates curl gnupg nginx postgresql redis-server rclone \
  python3 python3-venv python3-dev build-essential libpq-dev

# Node 20 is intentionally installed from its vendor repository, rather than
# accepting Ubuntu's changing default Node release.
install -d -m 0755 /etc/apt/keyrings
curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
  | gpg --batch --yes --dearmor -o /etc/apt/keyrings/nodesource.gpg
printf '%s\n' 'deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_20.x nodistro main' \
  > /etc/apt/sources.list.d/nodesource.list
cat > /etc/apt/preferences.d/nodesource-node20 <<'EOF'
Package: nodejs
Pin: origin deb.nodesource.com
Pin-Priority: 1001
EOF

# cloudflared must be recent enough to support --allowed-mail. Its repository
# key is scoped to this one package source.
curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg \
  | gpg --batch --yes --dearmor -o /etc/apt/keyrings/cloudflare-main.gpg
printf '%s\n' 'deb [signed-by=/etc/apt/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main' \
  > /etc/apt/sources.list.d/cloudflared.list
apt-get update
apt-get install -y --allow-downgrades --no-install-recommends nodejs cloudflared
node --version | grep -Eq '^v20\.' || {
  echo "NodeSource Node 20 installation did not take effect." >&2
  exit 1
}
npm --version >/dev/null
cloudflared tunnel --help | grep -q -- '--allowed-mail' || {
  echo "Installed cloudflared does not support protected Quick Tunnels." >&2
  exit 1
}

mailpit_url="https://github.com/axllent/mailpit/releases/download/v${MAILPIT_VERSION}/mailpit-linux-amd64.tar.gz"
mailpit_archive="$(mktemp)"
trap 'rm -f "$mailpit_archive"' EXIT
curl --fail --location --proto '=https' --tlsv1.2 --output "$mailpit_archive" "$mailpit_url"
printf '%s  %s\n' "$MAILPIT_SHA256" "$mailpit_archive" | sha256sum --check --status
tar -xzf "$mailpit_archive" -C /usr/local/bin mailpit
chmod 0755 /usr/local/bin/mailpit

id -u nestfind >/dev/null 2>&1 || useradd --system --home /var/nestfind --create-home --shell /usr/sbin/nologin nestfind
install -d -o nestfind -g nestfind -m 0750 \
  /var/nestfind/{logs,mailpit,releases,media,static}
install -d -o nestfind -g nestfind -m 0750 /var/nestfind/media/public
install -d -o nestfind -g nestfind -m 0700 /var/nestfind/media/private
install -d -o root -g nestfind -m 0750 /etc/nestfind
# Rehearsal marker: seed_demo refuses production_settings without this file.
# It is root-owned and readable only inside the guest. Creating it here (and
# only here) means it cannot be pre-created on a real VPS by setting an env var.
install -m 0444 -o root -g nestfind /dev/null /etc/nestfind/rehearsal.marker

# Unix-socket peer authentication means the service has no PostgreSQL password
# to place in an env file. PostgreSQL remains local-only by its packaged
# default; Redis is explicitly loopback-only below.
runuser --user=postgres -- psql -v ON_ERROR_STOP=1 <<'SQL'
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'nestfind') THEN
    CREATE ROLE nestfind LOGIN;
  END IF;
END $$;
SELECT 'CREATE DATABASE nestfind OWNER nestfind'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'nestfind')\gexec
SQL

redis_conf=/etc/redis/redis.conf
sed -ri 's/^bind .*/bind 127.0.0.1 ::1/' "$redis_conf"
sed -ri 's/^protected-mode .*/protected-mode yes/' "$redis_conf"

repo_root="${NESTFIND_REPO_ROOT:-/root/Nestfind}"
[[ -d "$repo_root/deploy/qemu" ]] || {
  echo "Set NESTFIND_REPO_ROOT to a checked-out Nestfind source tree." >&2
  exit 1
}
install -m 0644 "$repo_root/deploy/qemu/nginx/nestfind-quick-tunnel.conf.template" \
  /etc/nginx/sites-available/nestfind-quick-tunnel.conf
ln -sfn /etc/nginx/sites-available/nestfind-quick-tunnel.conf /etc/nginx/sites-enabled/nestfind-quick-tunnel.conf
rm -f /etc/nginx/sites-enabled/default
install -m 0644 "$repo_root/deploy/qemu/systemd/mailpit.service.template" /etc/systemd/system/mailpit.service
install -m 0644 "$repo_root/deploy/qemu/systemd/nestfind-backend.service.template" /etc/systemd/system/nestfind-backend.service
install -m 0644 "$repo_root/deploy/qemu/systemd/nestfind-frontend.service.template" /etc/systemd/system/nestfind-frontend.service
for unit in nestfind-lifecycle nestfind-reservations; do
  install -m 0644 "$repo_root/deploy/qemu/systemd/$unit.service.template" "/etc/systemd/system/$unit.service"
  install -m 0644 "$repo_root/deploy/qemu/systemd/$unit.timer.template" "/etc/systemd/system/$unit.timer"
done

nginx -t
systemctl daemon-reload
systemctl enable --now postgresql redis-server nginx mailpit
systemctl enable nestfind-backend nestfind-frontend
# Timers start after a release and migrations exist (configure-rehearsal-env.sh).
systemctl enable nestfind-lifecycle.timer nestfind-reservations.timer
echo "Bootstrap complete. Install a verified release, then configure a tunnel URL."
