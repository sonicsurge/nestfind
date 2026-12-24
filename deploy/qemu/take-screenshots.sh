#!/usr/bin/env bash
# Start the rehearsal guest, capture every page as every demo role, and stop the
# guest again, also after an error. The temporary address lives only that long.
# Options such as --only home,listing go to the capture script.
set -euo pipefail

readonly repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
[[ -d "$repo_root/frontend/node_modules/sharp" ]] || {
  echo "Install the frontend packages first: cd frontend && npm ci" >&2
  exit 1
}
CHROMIUM_PATH="${CHROMIUM_PATH:-$(command -v chromium-browser || command -v chromium || true)}"
export CHROMIUM_PATH

trap '"$repo_root/deploy/qemu/staging.sh" stop' EXIT
"$repo_root/deploy/qemu/staging.sh" start
cd "$repo_root/e2e"
[[ -d node_modules ]] || npm ci
npm run screenshots -- --vm "$@"
