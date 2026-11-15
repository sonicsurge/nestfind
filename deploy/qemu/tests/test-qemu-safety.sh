#!/usr/bin/env bash
# Fast, local regression checks for shell helpers. No VM, network, or secrets.
set -euo pipefail

readonly repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$repo_root"

source deploy/qemu/capture-safe-evidence.sh

headers="$(printf '%s\n' \
  'Location: /password-reset/confirm?uid=user123&token=secret456#fragment' \
  'Location: https://example.invalid/api/v1/public/brief-share/guardian-secret?token=secret456' \
  'Authorization: Bearer never-print' \
  'Set-Cookie: session=never-print' \
  | sanitize_headers)"

for secret in user123 secret456 guardian-secret never-print; do
  if grep -Fq "$secret" <<<"$headers"; then
    echo "redaction retained sentinel: $secret" >&2
    exit 1
  fi
done
grep -Fq 'Location: /password-reset/confirm?[REDACTED]#[REDACTED]' <<<"$headers"
grep -Fq 'Location: https://[REDACTED]' <<<"$headers"

readonly sentinel="deploy/qemu/.archive-sentinel-$$"
readonly tunnel_gate_output="/tmp/nestfind-tunnel-gate-$$"
trap 'rm -f -- "$sentinel" "$tunnel_gate_output"' EXIT
printf '%s\n' 'synthetic only' > "$sentinel"
manifest="$(deploy/qemu/staging.sh archive)"
if grep -Fqx "$sentinel" <<<"$manifest"; then
  echo "archive included untracked sentinel" >&2
  exit 1
fi
grep -Fqx 'deploy/qemu/staging.sh' <<<"$manifest"
grep -Fq 'systemctl daemon-reload' deploy/qemu/install-release.sh
grep -Fq '/var/nestfind/current/.venv/bin/gunicorn' \
  deploy/qemu/systemd/nestfind-backend.service.template
grep -Fq 'Service did not become active' deploy/qemu/configure-rehearsal-env.sh
grep -Fq 'python3 -m venv "$release_dir/.venv"' deploy/qemu/install-release.sh

if env -u NESTFIND_ALLOWED_MAIL -u NESTFIND_UNPROTECTED_SYNTHETIC_TEST \
  bash deploy/qemu/start-quick-tunnel.sh >"$tunnel_gate_output" 2>&1; then
  echo "quick-tunnel helper allowed an implicit unprotected mode" >&2
  exit 1
fi
grep -Fq 'Set NESTFIND_ALLOWED_MAIL for protected rehearsal access.' \
  "$tunnel_gate_output"

printf '%s\n' 'QEMU safety helpers passed.'
