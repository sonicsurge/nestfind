#!/usr/bin/env bash
# Start, stop, or inspect Nestfind's local development stack from the project
# root. Runtime state and logs live outside the repository.
set -euo pipefail

readonly action="${1:-}"
readonly repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
readonly runtime_base="${XDG_RUNTIME_DIR:-/tmp}"
readonly runtime_dir="${runtime_base}/nestfind-local-${UID}"
readonly backend_pid_file="${runtime_dir}/backend.pid"
readonly frontend_pid_file="${runtime_dir}/frontend.pid"
# Demo passwords live as long as the database volume, so keep them outside the
# runtime directory, which is cleared at logout.
readonly credentials_file="${XDG_CONFIG_HOME:-$HOME/.config}/nestfind/local-demo-credentials"
readonly backend_log="${runtime_dir}/backend.log"
readonly frontend_log="${runtime_dir}/frontend.log"

usage() {
  cat <<'EOF'
Usage: scripts/local.sh start|stop|status

start: prepare missing local dependencies, start PostgreSQL/Redis, migrate, seed
       demo data on first use, then start Django and Next.js development servers.
stop:  stop launcher's Django/Next.js processes and this project's Docker services
       without deleting the local database volume.
status: show tracked process state, Docker service state, and local log paths.
EOF
}

require_command() {
  command -v "$1" >/dev/null || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

prepare_runtime_dir() {
  mkdir -p "$runtime_dir"
  chmod 700 "$runtime_dir"
}

tracked_pid() {
  local pid_file="$1" expected_fragment="$2" pid command_line
  [[ -r "$pid_file" ]] || return 1
  pid="$(<"$pid_file")"
  [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null || return 1
  command_line="$(ps -p "$pid" -o args= 2>/dev/null || true)"
  [[ "$command_line" == *"$expected_fragment"* ]]
}

stop_tracked_process() {
  local pid_file="$1" expected_fragment="$2" label="$3" pid
  if tracked_pid "$pid_file" "$expected_fragment"; then
    pid="$(<"$pid_file")"
    kill "$pid"
    for _ in $(seq 1 10); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 1
    done
    if kill -0 "$pid" 2>/dev/null; then
      echo "${label} did not stop within 10 seconds; leaving it for manual inspection." >&2
      return 1
    fi
    echo "Stopped ${label}."
  fi
  rm -f -- "$pid_file"
}

wait_for_url() {
  local url="$1" label="$2"
  for _ in $(seq 1 30); do
    if curl --fail --silent --show-error --max-time 2 "$url" >/dev/null; then
      return 0
    fi
    sleep 1
  done
  echo "${label} did not become ready: ${url}" >&2
  return 1
}

show_log() {
  local log_file="$1"
  [[ -f "$log_file" ]] || return 0
  echo "Recent log output from ${log_file}:" >&2
  tail -n 30 "$log_file" >&2
}

ensure_local_prerequisites() {
  if [[ ! -f "$repo_root/.env" ]]; then
    cp "$repo_root/.env.example" "$repo_root/.env"
    echo "Created .env from .env.example for local development."
  fi

  if [[ ! -x "$repo_root/backend/.venv/bin/python" ]]; then
    python3 -m venv "$repo_root/backend/.venv"
  fi
  # Check for Django itself, so an install that was interrupted runs again.
  if ! "$repo_root/backend/.venv/bin/python" -c 'import django' 2>/dev/null; then
    "$repo_root/backend/.venv/bin/pip" install --require-hashes \
      -r "$repo_root/backend/requirements.lock"
    "$repo_root/backend/.venv/bin/pip" install -r "$repo_root/backend/requirements-dev.txt"
  fi

  if [[ ! -d "$repo_root/frontend/node_modules" ]]; then
    npm --prefix "$repo_root/frontend" ci
  fi
}

# seed_demo refuses a database that already holds demo accounts, so seed only a
# fresh one. Exit code 3 means "no demo accounts"; anything else is an error.
seed_once() {
  local seeded=0
  "$repo_root/backend/.venv/bin/python" backend/manage.py shell -c '
import sys
from django.contrib.auth import get_user_model
from apps.listings.management.commands.seed_demo import RESERVED_DEMO_EMAILS
found = get_user_model().objects.filter(email__in=RESERVED_DEMO_EMAILS).exists()
sys.exit(0 if found else 3)
' || seeded=$?

  case "$seeded" in
    0) echo "Demo data is already loaded; keeping it." ;;
    3)
      mkdir -p -m 700 "$(dirname "$credentials_file")"
      "$repo_root/backend/.venv/bin/python" backend/manage.py seed_demo \
        --credentials-out "$credentials_file"
      ;;
    *)
      echo "Could not check for existing demo data." >&2
      return 1
      ;;
  esac
}

start_backend() {
  if tracked_pid "$backend_pid_file" "manage.py runserver"; then
    echo "Django is already running."
    return 0
  fi
  rm -f -- "$backend_pid_file"
  (
    cd "$repo_root/backend"
    nohup "$repo_root/backend/.venv/bin/python" manage.py runserver 127.0.0.1:8000 \
      >"$backend_log" 2>&1 < /dev/null &
    printf '%s\n' "$!" > "$backend_pid_file"
  )
}

start_frontend() {
  if tracked_pid "$frontend_pid_file" "next dev"; then
    echo "Next.js is already running."
    return 0
  fi
  rm -f -- "$frontend_pid_file"
  (
    cd "$repo_root/frontend"
    # Run Next.js directly: the PID must belong to "next dev" for stop to find it.
    nohup "$repo_root/frontend/node_modules/.bin/next" dev --turbopack \
      --hostname 127.0.0.1 --port 3000 \
      >"$frontend_log" 2>&1 < /dev/null &
    printf '%s\n' "$!" > "$frontend_pid_file"
  )
}

start_local() {
  for command in docker python3 npm curl ps; do
    require_command "$command"
  done
  prepare_runtime_dir
  ensure_local_prerequisites

  (
    cd "$repo_root"
    docker compose up -d
    for _ in $(seq 1 30); do
      docker compose exec -T db pg_isready -U nestfind -d nestfind >/dev/null 2>&1 && break
      sleep 1
    done
    docker compose exec -T db pg_isready -U nestfind -d nestfind >/dev/null
    "$repo_root/backend/.venv/bin/python" backend/manage.py migrate --noinput
    seed_once
  )

  start_backend
  if ! wait_for_url "http://127.0.0.1:8000/api/v1/health/" "Django"; then
    show_log "$backend_log"
    exit 1
  fi

  start_frontend
  if ! wait_for_url "http://127.0.0.1:3000/" "Next.js"; then
    show_log "$frontend_log"
    exit 1
  fi

  echo "Nestfind local development is ready: http://localhost:3000"
  if [[ -r "$credentials_file" ]]; then
    echo "Demo logins: ${credentials_file}"
  else
    echo "No saved demo logins found for this database. To generate new ones,"
    echo "erase the local database with 'docker compose down -v', then start again."
  fi
  echo "Logs: ${runtime_dir}"
}

stop_local() {
  prepare_runtime_dir
  stop_tracked_process "$frontend_pid_file" "next dev" "Next.js"
  stop_tracked_process "$backend_pid_file" "manage.py runserver" "Django"
  (
    cd "$repo_root"
    docker compose stop
  )
  echo "Nestfind local development services stopped; the Docker database volume was kept."
}

status_local() {
  prepare_runtime_dir
  if tracked_pid "$backend_pid_file" "manage.py runserver"; then
    echo "Django: running (PID $(<"$backend_pid_file"))"
  else
    echo "Django: not tracked as running"
  fi
  if tracked_pid "$frontend_pid_file" "next dev"; then
    echo "Next.js: running (PID $(<"$frontend_pid_file"))"
  else
    echo "Next.js: not tracked as running"
  fi
  (
    cd "$repo_root"
    docker compose ps
  )
  echo "Logs: ${runtime_dir}"
}

case "$action" in
  start) start_local ;;
  stop) stop_local ;;
  status) status_local ;;
  *)
    usage >&2
    exit 2
    ;;
esac
