#!/usr/bin/env bash
# Fast, local regression checks for shell helpers. No VM, network, or secrets.
set -euo pipefail

readonly repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$repo_root"

source deploy/qemu/capture-safe-evidence.sh

headers="$(printf '%s\n' \
  'Location: /password-reset/confirm?uid=user123&token=secret456#fragment' \
  'Location: /password-reset/confirm?UID=user123&ToKeN=secret456' \
  'Location: /password-reset/confirm?uid=user123&uid=user123&token=secret456' \
  'Location: https://example.invalid/api/v1/public/brief-share/guardian-secret?token=secret456' \
  'Location: /api/v1/public/brief-share/guardian-secret/extra' \
  'Authorization: Bearer never-print' \
  'authorization: bearer never-print' \
  'Cookie: session=never-print' \
  'Set-Cookie: session=never-print' \
  'X-Path: /vault/bearer/never-print' \
  | sanitize_headers)"

for secret in user123 secret456 guardian-secret never-print; do
  if grep -Fq "$secret" <<<"$headers"; then
    echo "redaction retained sentinel: $secret" >&2
    echo "$headers" >&2
    exit 1
  fi
done
grep -Fq 'Location: /password-reset/confirm?uid=%5BREDACTED%5D&token=%5BREDACTED%5D#[REDACTED]' <<<"$headers"
grep -Fq 'Location: /password-reset/confirm?UID=%5BREDACTED%5D&ToKeN=%5BREDACTED%5D' <<<"$headers"
grep -Fq 'Location: https://[REDACTED]' <<<"$headers"
grep -Fq 'Location: /api/v1/public/brief-share/[REDACTED]/extra' <<<"$headers"
grep -Fq 'X-Path: /vault/bearer/[REDACTED]' <<<"$headers"

readonly sentinel="deploy/qemu/.archive-sentinel-$$"
readonly symlink_sentinel="deploy/qemu/.archive-symlink-$$"
readonly tunnel_gate_output="/tmp/nestfind-tunnel-gate-$$"
readonly askpass_output="/tmp/nestfind-askpass-$$"
readonly fake_operator="/tmp/nestfind-fake-operator-$$"
trap 'rm -f -- "$sentinel" "$symlink_sentinel" "$tunnel_gate_output" "$askpass_output" "$fake_operator"' EXIT
printf '%s\n' 'synthetic only' > "$sentinel"
ln -s "$sentinel" "$symlink_sentinel"
manifest="$(deploy/qemu/staging.sh archive)"
if grep -Fqx "$sentinel" <<<"$manifest"; then
  echo "archive included untracked sentinel" >&2
  exit 1
fi
if grep -Fqx "$symlink_sentinel" <<<"$manifest"; then
  echo "archive included untracked symlink sentinel" >&2
  exit 1
fi
if grep -Fq 'qemu-operator.env' <<<"$manifest"; then
  echo "archive included operator file path" >&2
  exit 1
fi
grep -Fqx 'deploy/qemu/staging.sh' <<<"$manifest"
grep -Fqx 'deploy/qemu/operator-askpass.sh' <<<"$manifest"
grep -Fq 'systemctl daemon-reload' deploy/qemu/install-release.sh
grep -Fq '/var/nestfind/current/.venv/bin/gunicorn' \
  deploy/qemu/systemd/nestfind-backend.service.template
grep -Fq 'Service did not become active' deploy/qemu/configure-rehearsal-env.sh
grep -Fq 'python3 -m venv "$release_dir/.venv"' deploy/qemu/install-release.sh
grep -Fq 'tee node npm' deploy/qemu/staging.sh
grep -Fq 'SSH_ASKPASS_REQUIRE=force' deploy/qemu/staging.sh
grep -Fq 'Host Node major version must be 20 or newer' deploy/qemu/staging.sh
# Public photos are application-gated; Nginx must not alias /media/ from disk.
grep -Fq 'location ^~ /media/ { return 404; }' deploy/nginx/nestfind.conf.template
grep -Fq 'location ^~ /media/ { return 404; }' deploy/qemu/nginx/nestfind-quick-tunnel.conf.template
if grep -Fq 'alias /var/nestfind/media/public/' deploy/nginx/nestfind.conf.template \
  || grep -Fq 'alias /var/nestfind/media/public/' deploy/qemu/nginx/nestfind-quick-tunnel.conf.template; then
  echo "nginx still aliases public media from disk" >&2
  exit 1
fi

# Default start-quick-tunnel path is link-only; missing override must no longer
# hard-fail before Nginx readiness. With Nginx down it fails on readiness.
if env -u NESTFIND_ALLOWED_MAIL -u NESTFIND_UNPROTECTED_SYNTHETIC_TEST \
  bash deploy/qemu/start-quick-tunnel.sh >"$tunnel_gate_output" 2>&1; then
  echo "quick-tunnel helper started without Nginx readiness" >&2
  exit 1
fi
grep -Fq 'Nginx adapter is not ready' "$tunnel_gate_output"

printf '%s\n' \
  'NESTFIND_QEMU_GUEST_USER=tester' \
  'NESTFIND_QEMU_SSH_PASSPHRASE=fake-passphrase' \
  'NESTFIND_QEMU_SUDO_PASSWORD=fake-sudo' \
  > "$fake_operator"
NESTFIND_QEMU_OPERATOR_FILE="$fake_operator" \
  deploy/qemu/operator-askpass.sh 'Enter passphrase for /tmp/key:' >"$askpass_output"
grep -Fxq 'fake-passphrase' "$askpass_output"
NESTFIND_QEMU_OPERATOR_FILE="$fake_operator" \
  deploy/qemu/operator-askpass.sh 'Nestfind QEMU guest sudo password:' >"$askpass_output"
grep -Fxq 'fake-sudo' "$askpass_output"

printf '%s\n' 'QEMU safety helpers passed.'
