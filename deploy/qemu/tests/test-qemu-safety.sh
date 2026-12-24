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
readonly operator_link="/tmp/nestfind-operator-link-$$"
readonly operator_fifo="/tmp/nestfind-operator-fifo-$$"
readonly operator_exec_sentinel="/tmp/nestfind-operator-exec-$$"
trap 'rm -f -- "$sentinel" "$symlink_sentinel" "$tunnel_gate_output" "$askpass_output" "$fake_operator" "$operator_link" "$operator_exec_sentinel"; rm -f -- "$operator_fifo"' EXIT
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
# The guest, CI and Docker must build with the same Node.js release.
node_major="$(sed -n 's/^readonly node_major=//p' deploy/qemu/install-node.sh)"
grep -Fq "node-version: \"${node_major}\"" .github/workflows/ci.yml
grep -Fq "node-version: \"${node_major}\"" .github/workflows/docker.yml
[[ "$(grep -c "^FROM node:${node_major}-" frontend/Dockerfile)" == 2 ]]
for script in vm-bootstrap install-release; do
  grep -Fq 'deploy/qemu/install-node.sh' "deploy/qemu/${script}.sh"
done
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

source deploy/qemu/operator-file.sh
if operator_file_metadata_ok 1 600 "regular file" 0 "$(id -u)"; then
  echo "wrong owner metadata was accepted" >&2
  exit 1
fi
if operator_file_metadata_ok "$(id -u)" 644 "regular file" 0 "$(id -u)"; then
  echo "mode 0644 metadata was accepted" >&2
  exit 1
fi
if operator_file_metadata_ok "$(id -u)" 600 "fifo" 0 "$(id -u)"; then
  echo "fifo metadata was accepted" >&2
  exit 1
fi
if operator_file_metadata_ok "$(id -u)" 600 "regular file" 1 "$(id -u)"; then
  echo "symlink metadata was accepted" >&2
  exit 1
fi

write_operator() {
  local mode="$1"
  shift
  printf '%s\n' "$@" > "$fake_operator"
  chmod "$mode" "$fake_operator"
}

expect_operator_reject() {
  if NESTFIND_QEMU_OPERATOR_FILE="$1" \
    deploy/qemu/operator-askpass.sh 'Enter passphrase for /tmp/key:' >"$askpass_output" 2>"${askpass_output}.err"; then
    echo "operator file was accepted: $2" >&2
    exit 1
  fi
  if grep -Fq 'fake-passphrase' "$askpass_output" "${askpass_output}.err"; then
    echo "rejected operator file leaked a value: $2" >&2
    exit 1
  fi
}

write_operator 600 \
  'NESTFIND_QEMU_GUEST_USER=tester' \
  'NESTFIND_QEMU_SSH_PASSPHRASE=fake-passphrase' \
  'NESTFIND_QEMU_SUDO_PASSWORD=fake-sudo'
NESTFIND_QEMU_OPERATOR_FILE="$fake_operator" \
  deploy/qemu/operator-askpass.sh 'Enter passphrase for /tmp/key:' >"$askpass_output"
grep -Fxq 'fake-passphrase' "$askpass_output"
NESTFIND_QEMU_OPERATOR_FILE="$fake_operator" \
  deploy/qemu/operator-askpass.sh 'Nestfind QEMU guest sudo password:' >"$askpass_output"
grep -Fxq 'fake-sudo' "$askpass_output"
if grep -En 'source[[:space:]]+.*(\$file|\$\{?operator_file)' \
  deploy/qemu/operator-askpass.sh deploy/qemu/staging.sh deploy/qemu/operator-file.sh; then
  echo "operator file is still sourced" >&2
  exit 1
fi
if grep -En '(^|[^[:alnum:]_])eval[[:space:]]' \
  deploy/qemu/operator-file.sh deploy/qemu/operator-askpass.sh; then
  echo "operator parser uses eval" >&2
  exit 1
fi

write_operator 644 \
  'NESTFIND_QEMU_GUEST_USER=tester' \
  'NESTFIND_QEMU_SSH_PASSPHRASE=fake-passphrase' \
  'NESTFIND_QEMU_SUDO_PASSWORD=fake-sudo'
expect_operator_reject "$fake_operator" "mode 0644"

write_operator 660 \
  'NESTFIND_QEMU_GUEST_USER=tester' \
  'NESTFIND_QEMU_SSH_PASSPHRASE=fake-passphrase' \
  'NESTFIND_QEMU_SUDO_PASSWORD=fake-sudo'
expect_operator_reject "$fake_operator" "group writable"

write_operator 600 \
  'NESTFIND_QEMU_GUEST_USER=tester' \
  'NESTFIND_QEMU_SSH_PASSPHRASE=fake-passphrase' \
  'NESTFIND_QEMU_SUDO_PASSWORD=fake-sudo'
ln -sfn "$fake_operator" "$operator_link"
expect_operator_reject "$operator_link" "symlink"

rm -f -- "$operator_fifo"
mkfifo -m 600 "$operator_fifo"
expect_operator_reject "$operator_fifo" "fifo"

rm -f -- "$operator_exec_sentinel"
printf '%s\n' \
  'NESTFIND_QEMU_GUEST_USER=tester' \
  "NESTFIND_QEMU_SSH_PASSPHRASE=\$(touch ${operator_exec_sentinel})" \
  'NESTFIND_QEMU_SUDO_PASSWORD=fake-sudo' \
  'echo UNSAFE_SOURCE_EXECUTED' \
  > "$fake_operator"
chmod 600 "$fake_operator"
expect_operator_reject "$fake_operator" "command substitution"
if [[ -e "$operator_exec_sentinel" ]]; then
  echo "operator file executed a command substitution" >&2
  exit 1
fi

write_operator 600 \
  'NESTFIND_QEMU_GUEST_USER=tester' \
  'NESTFIND_QEMU_SSH_PASSPHRASE=fake-passphrase' \
  'NESTFIND_QEMU_SSH_PASSPHRASE=other' \
  'NESTFIND_QEMU_SUDO_PASSWORD=fake-sudo'
expect_operator_reject "$fake_operator" "duplicate key"

write_operator 600 \
  'NESTFIND_QEMU_GUEST_USER=tester' \
  'NESTFIND_QEMU_SSH_PASSPHRASE=fake-passphrase' \
  'NESTFIND_QEMU_SUDO_PASSWORD=fake-sudo' \
  'UNSAFE_KEY=value'
expect_operator_reject "$fake_operator" "unknown key"

write_operator 600 \
  'NESTFIND_QEMU_GUEST_USER=tester' \
  'NESTFIND_QEMU_SSH_PASSPHRASE=' \
  'NESTFIND_QEMU_SUDO_PASSWORD=fake-sudo'
expect_operator_reject "$fake_operator" "empty value"

printf '%s\n' \
  'NESTFIND_QEMU_GUEST_USER=tester' \
  'NESTFIND_QEMU_SSH_PASSPHRASE=fake-passphrase' \
  'NESTFIND_QEMU_SUDO_PASSWORD=fake-sudo' \
  | NESTFIND_QEMU_OPERATOR_FILE=/dev/stdin \
    deploy/qemu/operator-askpass.sh 'Enter passphrase for /tmp/key:' >"$askpass_output" 2>"${askpass_output}.err" \
  && { echo "stdin operator file was accepted" >&2; exit 1; }
if grep -Fq 'fake-passphrase' "$askpass_output" "${askpass_output}.err"; then
  echo "stdin operator file leaked a value" >&2
  exit 1
fi


# Lifecycle and reservation jobs must be scheduled.
for dir in deploy/systemd deploy/qemu/systemd; do
  for job in lifecycle:run_data_lifecycle:hourly reservations:reconcile_byte_reservations:'*:0/15'; do
    name="${job%%:*}"; rest="${job#*:}"; cmd="${rest%%:*}"; cal="${rest#*:}"
    svc="$dir/nestfind-$name.service.template"; tmr="$dir/nestfind-$name.timer.template"
    [[ -f "$svc" && -f "$tmr" ]] || { echo "missing $name unit templates in $dir" >&2; exit 1; }
    grep -Fq "manage.py $cmd" "$svc"
    grep -Fq 'Type=oneshot' "$svc"
    grep -Fq 'User=nestfind' "$svc"
    grep -Fq 'EnvironmentFile=/etc/nestfind/backend.env' "$svc"
    grep -Fq 'flock -n' "$svc"
    grep -Fq 'systemd-cat' "$svc"
    grep -Fq 'NoNewPrivileges=true' "$svc"
    grep -Fq 'ProtectSystem=strict' "$svc"
    grep -Fq 'Persistent=true' "$tmr"
    grep -Fxq "OnCalendar=$cal" "$tmr"
  done
done
for script in deploy/qemu/vm-bootstrap.sh deploy/qemu/install-release.sh; do
  for unit in lifecycle reservations; do
    grep -Fq "nestfind-$unit" "$script"
    grep -Fq ".timer.template" "$script"
  done
done

# Rehearsal marker created by vm-bootstrap.sh; seed_demo refuses
# production settings without it; credentials file mode rules.

# 1. vm-bootstrap.sh must create /etc/nestfind/rehearsal.marker.
grep -Fq '/etc/nestfind/rehearsal.marker' deploy/qemu/vm-bootstrap.sh

# Only the bootstrap may create it; the launcher checks for it before building.
[[ "$(git grep -lF 'install -m 0444 -o root -g nestfind /dev/null /etc/nestfind/rehearsal.marker')" == "$(printf '%s\n' deploy/qemu/tests/test-qemu-safety.sh deploy/qemu/vm-bootstrap.sh)" ]]
grep -Fq '[[ -f /etc/nestfind/rehearsal.marker ]]' deploy/qemu/guest-stage-launch.sh

# 2. seed_demo.py must not contain any hardcoded fixture password literals.
for literal in DemoAdmin123 DemoPoster123 DemoScout123 DemoSeeker123 DemoStudent123 DemoPending123 DemoLetter123; do
  if grep -Fq "$literal" backend/apps/listings/management/commands/seed_demo.py; then
    echo "Hardcoded password literal ${literal} found in seed_demo.py" >&2
    exit 1
  fi
done

# 3. seed_demo.py must check for the rehearsal marker under production settings.
grep -Fq 'rehearsal marker' backend/apps/listings/management/commands/seed_demo.py \
  || grep -Fq 'rehearsal.marker' backend/apps/listings/management/commands/seed_demo.py

# 4. configure-rehearsal-env.sh must pass --credentials-out when seeding.
grep -Fq 'credentials-out' deploy/qemu/configure-rehearsal-env.sh

# 5. After seeding, configure-rehearsal-env.sh must enforce mode 0600 on the
#    credentials file.
grep -Eq 'chmod (0?600)' deploy/qemu/configure-rehearsal-env.sh

# 6. staging.sh must retrieve the credentials file and chmod 0600 on the host.
grep -Fq 'demo-credentials' deploy/qemu/staging.sh
grep -Eq 'chmod (0?600)' deploy/qemu/staging.sh
# The temporary address is private too, and it goes away when the guest stops.
grep -Fq '(umask 077; printf' deploy/qemu/staging.sh
[[ "$(grep -Fc 'rm -f -- "$url_file"' deploy/qemu/staging.sh)" == 2 ]]

printf '%s\n' 'QEMU safety helpers passed.'
