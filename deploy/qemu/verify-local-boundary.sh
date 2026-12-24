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

# PR-9.52 — CSP nonce hydration check.
# Every inline <script> in the served /login HTML must carry a nonce=
# attribute whose value matches the nonce in the Content-Security-Policy
# response header. A mismatch or any nonce-less inline script indicates
# that the middleware did not set the CSP on the *request* headers, so
# Next.js never read the nonce and left its bootstrap scripts untagged
# (NF-SEC-058).
check_csp_nonce_hydration() {
  local url="http://127.0.0.1:8080/login"
  local response csp nonce inline_count nonce_count

  # Fetch the full response (headers + body) using -D to capture headers.
  response="$(curl --silent --include --header 'CF-Connecting-IP: 192.0.2.10' "$url" 2>/dev/null)"

  # Extract the CSP nonce from the response headers.
  csp="$(echo "$response" | grep -i '^content-security-policy:' | head -1)"
  if [[ -z "$csp" ]]; then
    echo "csp-nonce-hydration: Content-Security-Policy header missing from /login response" >&2
    return 1
  fi

  # Extract the nonce value from 'nonce-<value>' in script-src.
  nonce="$(echo "$csp" | grep -oP "nonce-[A-Za-z0-9+/_-]+=*" | head -1 | sed 's/^nonce-//')"
  if [[ -z "$nonce" ]]; then
    echo "csp-nonce-hydration: no nonce token found in script-src of CSP: $csp" >&2
    return 1
  fi

  # Separate the HTML body (everything after the blank header/body separator).
  local body
  body="$(echo "$response" | awk '/^\r?$/{found=1; next} found{print}')"

  # Count inline <script> tags (those without a src= attribute).
  inline_count="$(echo "$body" | grep -o '<script\b[^>]*>' | grep -vc 'src=' || true)"
  if [[ "$inline_count" -eq 0 ]]; then
    echo "csp-nonce-hydration: no inline <script> tags found in /login — Next.js hydration scripts are missing" >&2
    return 1
  fi

  # Count how many inline scripts carry the expected nonce attribute.
  nonce_count="$(echo "$body" | grep -o '<script\b[^>]*>' | grep -v 'src=' | grep -c "nonce=\"${nonce}\"" || true)"
  if [[ "$nonce_count" -ne "$inline_count" ]]; then
    echo "csp-nonce-hydration: $inline_count inline <script> tags but only $nonce_count carry the response nonce (NF-SEC-058)" >&2
    return 1
  fi

  echo "csp-nonce-hydration: $nonce_count/$inline_count inline scripts carry nonce"
}

check_csp_nonce_hydration || exit 1

echo "Local listener, forwarding-boundary, private-media, security-header, and CSP nonce hydration checks passed."
