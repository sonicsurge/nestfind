#!/usr/bin/env bash
# Read-only pre-exposure boundary checks, run inside the guest as an operator.
set -euo pipefail

units=(nginx postgresql redis-server mailpit nestfind-backend nestfind-frontend)
ports=(3000 8000 6379 5432 8025 1025)

has_loopback_listener() {
  local port="$1" listeners
  listeners="$(ss -ltnH)"
  awk -v port="$port" '
    $4 ~ (":" port "$") {
      found = 1
      if ($4 !~ /^(127\.0\.0\.1|\[::1\]):/) bad = 1
    }
    END { exit !(found && !bad) }
  ' <<< "$listeners"
}

services_and_listeners_ready() {
  local unit port listeners
  for unit in "${units[@]}"; do
    systemctl is-active --quiet "$unit" || return 1
  done
  for port in "${ports[@]}"; do
    has_loopback_listener "$port" || return 1
  done
  listeners="$(ss -ltnH)"
  grep -Eq '127\.0\.0\.1:8080' <<< "$listeners"
}

# `systemctl restart` returns as soon as Next.js is executing, before it has
# necessarily bound port 3000. Give production startup a bounded readiness
# window rather than reporting a false boundary failure.
for _ in $(seq 1 30); do
  services_and_listeners_ready && break
  sleep 1
done

if ! services_and_listeners_ready; then
  for unit in "${units[@]}"; do
    systemctl is-active --quiet "$unit" || echo "inactive service: $unit" >&2
  done
  for port in "${ports[@]}"; do
    has_loopback_listener "$port" || echo "missing or non-loopback listener on port ${port}" >&2
  done
  ss -ltnH | grep -Eq '127\.0\.0\.1:8080' || {
    echo "Nginx adapter is not bound to 127.0.0.1:8080" >&2
  }
  echo "Recent nestfind-frontend service log:" >&2
  journalctl --no-pager --lines=40 --unit=nestfind-frontend >&2 || true
  exit 1
fi

nginx -t

# No CF identity header means the adapter must not proxy a browser-like request.
if curl --silent --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8080/ | grep -qx '400'; then
  :
else
  echo "adapter accepted a loopback request without CF-Connecting-IP" >&2
  exit 1
fi

private_status="$(curl --silent --output /dev/null --write-out '%{http_code}' \
  --header 'CF-Connecting-IP: 192.0.2.10' http://127.0.0.1:8080/media/private/not-a-file)"
[[ "$private_status" == "404" ]] || { echo "private media denial failed: $private_status" >&2; exit 1; }

# PR-9.50 — edge-header parity checks.
# Verify that all application routes carry the full security-header set,
# that the /static/ location does not silently drop server-level headers
# (nginx inheritance bug — FE-14), and that the script-src no longer
# contains 'unsafe-inline'.

check_security_headers() {
  local url="$1" label="$2"
  local headers
  headers="$(curl --silent --head --header 'CF-Connecting-IP: 192.0.2.10' "$url" 2>/dev/null)"

  for hdr in \
    "strict-transport-security" \
    "x-content-type-options" \
    "x-frame-options" \
    "referrer-policy" \
    "cross-origin-opener-policy" \
    "permissions-policy"; do
    if ! echo "$headers" | grep -qi "^${hdr}:"; then
      echo "${label}: missing security header: ${hdr}" >&2
      return 1
    fi
  done

  # script-src must not contain 'unsafe-inline' anywhere in the response.
  if echo "$headers" | grep -qi "content-security-policy" &&
     echo "$headers" | grep -i "content-security-policy" | grep -qi "script-src.*'unsafe-inline'"; then
    echo "${label}: 'unsafe-inline' found in script-src CSP" >&2
    return 1
  fi

  return 0
}

check_security_headers "http://127.0.0.1:8080/" "home route" || exit 1
check_security_headers "http://127.0.0.1:8080/_next/static/nonexistent.js" "/static/ location" || exit 1

echo "Local listener, forwarding-boundary, private-media, and security-header checks passed."
