#!/usr/bin/env bash
# Keep this foreground process under an operator's console while its generated
# hostname is copied into configure-rehearsal-env.sh. Set NESTFIND_ALLOWED_MAIL
# for email-PIN protection; set the exact unprotected override only for an
# approved synthetic-data test. Stopping it revokes the temporary public URL
# and any PIN sessions.
set -euo pipefail

[[ $EUID -ne 0 ]] || { echo "Run as an unprivileged operator, not root." >&2; exit 1; }
if [[ -n "${NESTFIND_ALLOWED_MAIL:-}" && "${NESTFIND_UNPROTECTED_SYNTHETIC_TEST:-}" == "1" ]]; then
  echo "Choose protected NESTFIND_ALLOWED_MAIL or unprotected synthetic mode, not both." >&2
  exit 1
fi
if [[ -z "${NESTFIND_ALLOWED_MAIL:-}" && "${NESTFIND_UNPROTECTED_SYNTHETIC_TEST:-}" != "1" ]]; then
  echo "Set NESTFIND_ALLOWED_MAIL for protected rehearsal access." >&2
  exit 1
fi
if [[ -n "${NESTFIND_UNPROTECTED_SYNTHETIC_TEST:-}" && "${NESTFIND_UNPROTECTED_SYNTHETIC_TEST:-}" != "1" ]]; then
  echo "NESTFIND_UNPROTECTED_SYNTHETIC_TEST must be exactly 1 when set." >&2
  exit 1
fi
if curl --silent --output /dev/null --write-out '%{http_code}' --max-time 3 \
  http://127.0.0.1:8080/ | grep -qx '400'; then
  :
else
  echo "Nginx adapter is not ready on 127.0.0.1:8080." >&2; exit 1;
fi

args=()
if [[ -n "${NESTFIND_ALLOWED_MAIL:-}" ]]; then
  cloudflared tunnel --help | grep -q -- '--allowed-mail' || {
    echo "cloudflared lacks protected Quick Tunnel support; upgrade it first." >&2; exit 1;
  }
  IFS=',' read -r -a mails <<< "$NESTFIND_ALLOWED_MAIL"
  for mail in "${mails[@]}"; do
    mail="${mail//[[:space:]]/}"
    [[ -n "$mail" ]] && args+=(--allowed-mail "$mail")
  done
  (( ${#args[@]} > 0 )) || { echo "No allowed email addresses supplied." >&2; exit 1; }
fi
# The libvirt rehearsal network is IPv4-only.  Avoid Cloudflare endpoint IPv6
# attempts timing out during the protected Quick Tunnel authorization callback.
exec cloudflared tunnel --no-autoupdate --edge-ip-version 4 --url http://127.0.0.1:8080 "${args[@]}"
