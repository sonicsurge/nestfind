#!/usr/bin/env bash
# Capture only redacted protocol/boundary evidence outside the repository.
# Do not feed app logs, browser traces, messages, media, coordinates, or reset
# links to this script. Those need a manually reviewed redacted excerpt.
set -euo pipefail

: "${NESTFIND_PUBLIC_URL:?Set the active public https URL.}"
readonly out_root="${NESTFIND_EVIDENCE_DIR:-$HOME/nestfind-pr10-evidence}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
readonly stamp
readonly out_dir="${out_root}/${stamp}"
mkdir -p "$out_dir"
chmod 0700 "$out_root" "$out_dir"
umask 077

python3 - "$NESTFIND_PUBLIC_URL" <<'PY'
import sys
from urllib.parse import urlparse
url = urlparse(sys.argv[1])
if url.scheme != "https" or not url.hostname or url.path not in ("", "/") or url.query or url.fragment:
    raise SystemExit("Use a canonical HTTPS origin with no path, query, or fragment.")
PY

sanitize_headers() {
  sed -E \
    -e '/^(set-cookie|cookie|authorization|cf-access-[^:]*):/Id' \
    -e 's#(https?://)[^ /?]+[^ ]*#\1[REDACTED]#g' \
    -e 's#([?&](token|uid|code|key|password|secret)=[^&[:space:]]+)#\1[REDACTED]#Ig'
}

curl --silent --show-error --max-time 20 --dump-header - --output /dev/null \
  "${NESTFIND_PUBLIC_URL%/}/" | sanitize_headers > "$out_dir/public-headers.txt"
curl --silent --show-error --max-time 20 --location --max-redirs 3 --dump-header - --output /dev/null \
  "${NESTFIND_PUBLIC_URL%/}/" | sanitize_headers > "$out_dir/canonical-and-redirects.txt"
curl --silent --show-error --max-time 20 --output /dev/null --write-out '%{http_code}\n' \
  "${NESTFIND_PUBLIC_URL%/}/media/private/not-a-file" > "$out_dir/private-media-status.txt"
ss -ltnH > "$out_dir/listeners.txt"
systemctl --no-pager --plain is-active nginx postgresql redis-server mailpit nestfind-backend nestfind-frontend \
  > "$out_dir/service-state.txt"
printf '%s\n' "Evidence written to $out_dir (review before sharing)."
