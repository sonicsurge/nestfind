#!/usr/bin/env bash
# Root-only guest half of staging.sh. It receives no passwords and prints the
# temporary URL only to the invoking operator's terminal.
set -euo pipefail

: "${NESTFIND_RELEASE_ARCHIVE:?Set an absolute release archive path.}"
: "${NESTFIND_RELEASE_SHA256:?Set the archive SHA-256.}"
: "${NESTFIND_RELEASE_REVISION:?Set the 40-character release ID.}"
[[ $EUID -eq 0 ]] || { echo "Run through sudo as root." >&2; exit 1; }
[[ "$NESTFIND_RELEASE_ARCHIVE" = /* && -r "$NESTFIND_RELEASE_ARCHIVE" ]] || {
  echo "Release archive must be a readable absolute path." >&2
  exit 1
}
[[ "$NESTFIND_RELEASE_SHA256" =~ ^[0-9a-f]{64}$ ]] || {
  echo "Release SHA-256 must be 64 lowercase hexadecimal characters." >&2
  exit 1
}
[[ "$NESTFIND_RELEASE_REVISION" =~ ^[0-9a-f]{40}$ ]] || {
  echo "Release ID must be 40 lowercase hexadecimal characters." >&2
  exit 1
}

# seed_demo needs this file. Say so now instead of after a long build.
[[ -f /etc/nestfind/rehearsal.marker ]] || {
  echo "This snapshot was made before demo accounts were locked to rehearsal machines." >&2
  echo "Make a new one on the host: deploy/qemu/staging.sh baseline" >&2
  exit 1
}

readonly release_script_dir="$(dirname "${BASH_SOURCE[0]}")"
readonly tunnel_log="/var/nestfind/logs/cloudflared-staging.log"
readonly tunnel_pid_file="/var/nestfind/logs/cloudflared-staging.pid"
tunnel_pid=""
previous_release=""

if [[ -L /var/nestfind/current ]]; then
  previous_release="$(readlink -f /var/nestfind/current)"
fi

cleanup_failed_tunnel() {
  if [[ -n "$tunnel_pid" ]] && kill -0 "$tunnel_pid" 2>/dev/null; then
    kill "$tunnel_pid" || true
  fi
}
restore_previous_release() {
  cleanup_failed_tunnel
  if [[ -n "$previous_release" && -f "$previous_release/.nestfind-release-ready" ]]; then
    ln -s "$previous_release" /var/nestfind/current.rollback
    mv -Tf /var/nestfind/current.rollback /var/nestfind/current
    systemctl restart nestfind-backend nestfind-frontend || true
  else
    rm -f /var/nestfind/current
  fi
}
trap restore_previous_release ERR

"$release_script_dir/install-release.sh"
systemctl start nginx

if [[ -n "${NESTFIND_ALLOWED_MAIL:-}" && "${NESTFIND_UNPROTECTED_SYNTHETIC_TEST:-}" == "1" ]]; then
  echo "Choose either NESTFIND_ALLOWED_MAIL or the default link-only tunnel, not both." >&2
  exit 1
fi
# Default rehearsal mode is the link-only Quick Tunnel. Email-PIN is opt-in.

rm -f "$tunnel_log" "$tunnel_pid_file"
runuser --user=nestfind -- env \
  NESTFIND_ALLOWED_MAIL="${NESTFIND_ALLOWED_MAIL:-}" \
  NESTFIND_UNPROTECTED_SYNTHETIC_TEST="${NESTFIND_UNPROTECTED_SYNTHETIC_TEST:-}" \
  bash -c '
  nohup "$1" > "$2" 2>&1 < /dev/null &
  printf "%s\n" "$!" > "$3"
' bash \
  /var/nestfind/current/deploy/qemu/start-quick-tunnel.sh \
  "$tunnel_log" "$tunnel_pid_file"
tunnel_pid="$(cat "$tunnel_pid_file")"

public_url=""
for _ in $(seq 1 30); do
  public_url="$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$tunnel_log" | tail -n 1 || true)"
  [[ -n "$public_url" ]] && break
  kill -0 "$tunnel_pid" 2>/dev/null || {
    echo "Cloudflare tunnel exited before creating a URL:" >&2
    tail -n 80 "$tunnel_log" >&2
    exit 1
  }
  sleep 2
done
[[ -n "$public_url" ]] || { echo "Timed out waiting for Cloudflare tunnel URL." >&2; exit 1; }

for _ in $(seq 1 30); do
  grep -Fq 'Registered tunnel connection' "$tunnel_log" && break
  kill -0 "$tunnel_pid" 2>/dev/null || {
    echo "Cloudflare tunnel exited before registering its connection:" >&2
    tail -n 80 "$tunnel_log" >&2
    exit 1
  }
  sleep 2
done
grep -Fq 'Registered tunnel connection' "$tunnel_log" || {
  echo "Cloudflare tunnel did not register a connection within 60 seconds:" >&2
  tail -n 80 "$tunnel_log" >&2
  exit 1
}

if [[ -n "${NESTFIND_ALLOWED_MAIL:-}" ]]; then
  NESTFIND_PUBLIC_URL="$public_url" \
  NESTFIND_ALLOWED_MAIL="$NESTFIND_ALLOWED_MAIL" \
  NESTFIND_QEMU_DEMO_SEED=1 \
    /var/nestfind/current/deploy/qemu/configure-rehearsal-env.sh
else
  NESTFIND_PUBLIC_URL="$public_url" \
  NESTFIND_UNPROTECTED_SYNTHETIC_TEST=1 \
  NESTFIND_QEMU_DEMO_SEED=1 \
    /var/nestfind/current/deploy/qemu/configure-rehearsal-env.sh
fi
/var/nestfind/current/deploy/qemu/verify-local-boundary.sh

# The host performs the external public-URL check. A guest can have a healthy
# outbound Cloudflare connection while being unable to hairpin through its own
# temporary hostname.
trap - ERR
echo "QEMU synthetic staging is locally ready: $public_url"
if [[ -n "${NESTFIND_ALLOWED_MAIL:-}" ]]; then
  echo "Protected access: Cloudflare email-PIN gate is configured for the approved operator email."
else
  echo "Access-control gap: this unprotected URL is for private synthetic testing only."
fi
