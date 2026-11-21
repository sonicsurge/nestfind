#!/usr/bin/env bash
# Capture only redacted protocol/boundary evidence outside the repository.
# Do not feed app logs, browser traces, messages, media, coordinates, or reset
# links to this script. Those need a manually reviewed redacted excerpt.
set -euo pipefail

sanitize_headers() {
  python3 -c '
import re
import sys
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

SENSITIVE_HEADER = re.compile(r"^(set-cookie|cookie|authorization|cf-access-[^:]*):", re.I)
CAPABILITY_PATH = re.compile(r"(/(?:api/v1/)?(?:public/)?brief-share/)[^/?#]+", re.I)
BEARER_PATH = re.compile(r"(/(?:bearer|token|reset|key)/)[^/?#]+", re.I)
URL_TOKEN = re.compile(r"https?://[^\s<>\"'"'"']+|/[^\s<>\"'"'"']+")

def redact_url(raw: str) -> str:
    parsed = urlsplit(raw)
    path = CAPABILITY_PATH.sub(r"\1[REDACTED]", parsed.path)
    path = BEARER_PATH.sub(r"\1[REDACTED]", path)
    if parsed.scheme and parsed.netloc:
        # A generated hostname, userinfo, path and every query value are all
        # unnecessary for the evidence matrix.
        return f"{parsed.scheme}://[REDACTED]"
    query = ""
    if parsed.query:
        # Replace every parameter value, including repeated and mixed-case names.
        pairs = parse_qsl(parsed.query, keep_blank_values=True)
        query = urlencode([(name, "[REDACTED]") for name, _ in pairs]) or "[REDACTED]"
    fragment = "[REDACTED]" if parsed.fragment else ""
    return urlunsplit(("", "", path, query, fragment))

def redact_value(value: str) -> str:
    return URL_TOKEN.sub(lambda match: redact_url(match.group(0)), value)

for raw_line in sys.stdin:
    line = raw_line.rstrip("\n")
    if SENSITIVE_HEADER.match(line):
        continue
    if ":" in line:
        name, value = line.split(":", 1)
        print(f"{name}:{redact_value(value)}")
    else:
        print(redact_value(line))
'
}

main() {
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
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
