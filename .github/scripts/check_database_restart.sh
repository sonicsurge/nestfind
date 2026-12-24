#!/usr/bin/env bash
# Restart the demo's database, as a server update does, and check that no later
# visitor gets an error page from a connection that was lost.
set -euo pipefail

base="${NESTFIND_URL:-http://localhost:3000}"
address="$base/api/v1/listings/?mode=general"
ask() { curl --silent --output /dev/null --write-out '%{http_code}\n' "$address"; }

# Give every server thread a database connection to lose.
for _ in $(seq 16); do ask >/dev/null & done
wait

docker compose restart db >/dev/null 2>&1
until docker compose exec -T db pg_isready -U nestfind -d nestfind >/dev/null 2>&1; do sleep 0.5; done
sleep 1

answers="$(for _ in $(seq 16); do ask; done | sort | uniq -c)"
echo "$answers"
[[ "$(awk '{print $2}' <<< "$answers")" == "200" ]]
