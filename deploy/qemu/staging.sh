#!/usr/bin/env bash
# Launch or stop the disposable QEMU synthetic-staging environment from the
# Fedora host. Source control never stores operator secrets; those live only in
# the host-local operator file used by deploy/qemu/operator-askpass.sh.
set -euo pipefail

readonly action="${1:-}"
readonly repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
readonly vm_name="${NESTFIND_QEMU_VM:-nestfind-pr10-rehearsal}"
readonly snapshot_name="${NESTFIND_QEMU_SNAPSHOT:-clean-os-hardened-v3-ssh}"
readonly host_user="$(id -un)"
readonly host_home="$(getent passwd "$host_user" | cut -d: -f6)"
readonly operator_file="${NESTFIND_QEMU_OPERATOR_FILE:-${host_home}/.config/nestfind/qemu-operator.env}"
readonly askpass="${repo_root}/deploy/qemu/operator-askpass.sh"
readonly url_file="${host_home}/.config/nestfind/staging-url"
readonly ssh_key="${NESTFIND_QEMU_SSH_KEY:-${host_home}/.ssh/nestfind-qemu-staging}"

archive=""
archive_dir=""
release_archive_hash=""
known_hosts=""
ssh_options=()
ip=""
launch_output=""
agent_started=0
guest_user="${NESTFIND_QEMU_GUEST_USER:-sonic}"

cleanup() {
  [[ -n "$archive_dir" ]] && rm -rf -- "$archive_dir"
  [[ -n "$known_hosts" ]] && rm -f -- "$known_hosts"
  [[ -n "$launch_output" ]] && rm -f -- "$launch_output"
  if [[ "$agent_started" == "1" ]]; then
    kill "${SSH_AGENT_PID:?}" 2>/dev/null || true
  fi
}
trap cleanup EXIT

usage() {
  cat <<'EOF'
Usage: deploy/qemu/staging.sh start|stop|logs|archive|baseline

start: revert the disposable VM to the selected clean snapshot, deploy the
       current safe workspace bundle, seed demo data, start a link-only
       Cloudflare Quick Tunnel, verify boundaries, and print its URL.
stop:  gracefully stop the VM, which also revokes the temporary tunnel.
logs:  print the latest log lines of the app, database and cache.
archive: print the verified tracked-file release manifest without starting a VM.
baseline: run the current vm-bootstrap.sh on a clean snapshot and save the
       result as a new snapshot. Existing snapshots stay as they are. Needs
       NESTFIND_QEMU_NEW_SNAPSHOT, MAILPIT_VERSION and MAILPIT_SHA256.

Optional overrides: NESTFIND_QEMU_VM, NESTFIND_QEMU_SNAPSHOT,
NESTFIND_QEMU_GUEST_USER, NESTFIND_QEMU_SSH_KEY, NESTFIND_QEMU_OPERATOR_FILE,
and NESTFIND_ALLOWED_MAIL. The default tunnel is link-only: anyone who has the
generated URL can open the synthetic guest. Set NESTFIND_ALLOWED_MAIL only when
you intentionally want email-PIN protection.
EOF
}

load_operator_guest_user() {
  # shellcheck disable=SC1091
  source "${repo_root}/deploy/qemu/operator-file.sh"
  load_operator_file "$operator_file"
  guest_user="${NESTFIND_QEMU_GUEST_USER}"
}

require_host_tools() {
  local node_major
  for command in curl git tar gzip sha256sum virsh ssh scp ssh-add ssh-agent tee node npm; do
    command -v "$command" >/dev/null || {
      echo "Missing host command: $command" >&2
      exit 1
    }
  done
  node_major="$(node -p "process.versions.node.split('.')[0]")"
  if [[ ! "$node_major" =~ ^[0-9]+$ ]] || (( node_major < 20 )); then
    echo "Host Node major version must be 20 or newer; found $(node -v)." >&2
    exit 1
  fi
  [[ -r "$ssh_key" ]] || {
    echo "SSH key not found: $ssh_key" >&2
    exit 1
  }
  [[ -x "$askpass" ]] || {
    echo "Operator askpass helper is not executable: $askpass" >&2
    exit 1
  }
  [[ -r "$operator_file" ]] || {
    echo "Missing QEMU operator file: $operator_file" >&2
    echo "Create it with mode 0600 outside the repository before starting QEMU." >&2
    exit 1
  }
  load_operator_guest_user
  [[ "$guest_user" =~ ^[a-z_][a-z0-9_-]*$ ]] || {
    echo "NESTFIND_QEMU_GUEST_USER must be a simple Unix username." >&2
    exit 1
  }
}

ensure_ssh_agent() {
  if [[ -z "${SSH_AUTH_SOCK:-}" ]] || ! ssh-add -l >/dev/null 2>&1; then
    eval "$(ssh-agent -s)" >/dev/null
    agent_started=1
  fi
  if ssh-add -l 2>/dev/null | grep -Fq "$ssh_key"; then
    return 0
  fi
  # Force the askpass helper so ssh-add never opens a TTY or GUI prompt.
  DISPLAY="${DISPLAY:-:0}" \
    SSH_ASKPASS="$askpass" \
    SSH_ASKPASS_REQUIRE=force \
    NESTFIND_QEMU_OPERATOR_FILE="$operator_file" \
    ssh-add "$ssh_key" </dev/null >/dev/null
}

guest_ip() {
  virsh -c qemu:///system domifaddr "$vm_name" --source lease \
    | awk '$3 == "ipv4" {sub(/\/.*/, "", $4); print $4; exit}'
}

wait_for_guest() {
  local ip="" last_ip=""
  for _ in $(seq 1 90); do
    ip="$(guest_ip || true)"
    if [[ -n "$ip" ]]; then
      last_ip="$ip"
      if ssh "${ssh_options[@]}" "${guest_user}@${ip}" true 2>/dev/null; then
        printf '%s\n' "$ip"
        return 0
      fi
    fi
    sleep 2
  done
  if [[ -n "$last_ip" ]]; then
    cat >&2 <<EOF
VM received DHCP address ${last_ip}, but SSH key authentication did not succeed.
The selected clean snapshot must include the staging public key for ${guest_user}.
Boot this VM once, use ssh-copy-id to install the existing public key, verify
key-only SSH, then create a new clean snapshot and set NESTFIND_QEMU_SNAPSHOT
to that snapshot name before retrying.
EOF
  else
    echo "VM did not obtain a DHCP lease within 180 seconds." >&2
  fi
  exit 1
}

build_archive() {
  local archive_tar
  archive_dir="$(mktemp -d /tmp/nestfind-qemu-stage.XXXXXX)"
  archive_tar="${archive_dir}/release.tar"
  archive="${archive_dir}/release.tar.gz"

  # Include only regular tracked files from one NUL-delimited manifest. This
  # deliberately excludes ambient secrets, media, Git metadata and arbitrary
  # untracked content, including future files beneath deploy/qemu.
  (
    cd "$repo_root"
    while IFS= read -r -d '' path; do
      [[ "$path" != /* && ! "$path" =~ (^|/)\.\.(/|$) ]] || {
        echo "Unsafe tracked archive path: $path" >&2
        exit 1
      }
      [[ -f "$path" && ! -L "$path" ]] || {
        echo "Release archives require regular tracked files: $path" >&2
        exit 1
      }
    done < <(git ls-files -z -- . ':(exclude).env' ':(exclude).env/**' \
      ':(exclude)docs/credentials.txt' ':(exclude)backend/media/**' \
      ':(exclude)backend/private_media/**')
    git ls-files -z -- . ':(exclude).env' ':(exclude).env/**' \
      ':(exclude)docs/credentials.txt' ':(exclude)backend/media/**' \
      ':(exclude)backend/private_media/**' \
      | tar --null --verbatim-files-from --no-recursion --files-from=- -cf "$archive_tar"
  )
  gzip -n -f "$archive_tar"
  release_archive_hash="$(sha256sum "$archive" | awk '{print $1}')"
}

require_tunnel_mode() {
  local allowed_mail="${NESTFIND_ALLOWED_MAIL:-}"
  local unprotected="${NESTFIND_UNPROTECTED_SYNTHETIC_TEST:-}"
  if [[ -n "$allowed_mail" && "$unprotected" == "1" ]]; then
    echo "Choose protected NESTFIND_ALLOWED_MAIL or the default link-only tunnel, not both." >&2
    exit 1
  fi
  if [[ -n "$allowed_mail" && ! "$allowed_mail" =~ ^[A-Za-z0-9@._,+-]+$ ]]; then
    echo "NESTFIND_ALLOWED_MAIL contains unsupported characters." >&2
    exit 1
  fi
  if [[ -n "$unprotected" && "$unprotected" != "1" ]]; then
    echo "NESTFIND_UNPROTECTED_SYNTHETIC_TEST must be exactly 1 when set." >&2
    exit 1
  fi
  # Default is the existing link-only Quick Tunnel. The override remains accepted
  # for callers that already export it; omitting both variables means the same.
}

stop_vm() {
  local state
  rm -f -- "$url_file"
  state="$(virsh -c qemu:///system domstate "$vm_name")"
  if [[ "$state" == "shut off" ]]; then
    echo "$vm_name is already shut off."
    return 0
  fi
  virsh -c qemu:///system shutdown "$vm_name"
  # A guest that is installing its updates finishes them first.
  for _ in $(seq 1 180); do
    [[ "$(virsh -c qemu:///system domstate "$vm_name")" == "shut off" ]] && {
      echo "$vm_name stopped; its temporary tunnel is revoked."
      return 0
    }
    sleep 1
  done
  echo "$vm_name did not shut down within three minutes; refusing to force-stop it." >&2
  echo "Its temporary address may still work. Check: virsh -c qemu:///system domstate $vm_name" >&2
  exit 1
}

# Reach the running guest; sets ip and ssh_options.
connect_guest() {
  known_hosts="$(mktemp /tmp/nestfind-qemu-known-hosts.XXXXXX)"
  ssh_options=(
    -o BatchMode=yes
    -o PasswordAuthentication=no
    -o ServerAliveInterval=30
    -o ServerAliveCountMax=20
    -o StrictHostKeyChecking=accept-new
    -o UserKnownHostsFile="$known_hosts"
    -i "$ssh_key"
  )
  ip="$(wait_for_guest)"
}

boot_guest() {
  NESTFIND_VM_NAME="$vm_name" NESTFIND_VM_SNAPSHOT="$snapshot_name" \
    "$repo_root/deploy/qemu/host-snapshot.sh" revert
  connect_guest
}

# The services write redacted log lines, so these are safe to read on the host.
show_logs() {
  [[ "$(virsh -c qemu:///system domstate "$vm_name")" == "running" ]] || {
    echo "$vm_name is not running." >&2
    exit 1
  }
  connect_guest
  NESTFIND_QEMU_OPERATOR_FILE="$operator_file" "$askpass" "Nestfind QEMU guest sudo password:" \
    | ssh -T "${ssh_options[@]}" "${guest_user}@${ip}" \
      "sudo -S -p '' journalctl --no-pager --output=short-iso --lines=400 --unit=nestfind-backend --unit=nestfind-frontend --unit=postgresql* --unit=redis-server"
}

make_baseline() {
  local new_snapshot="${NESTFIND_QEMU_NEW_SNAPSHOT:?Set a name for the new snapshot.}"
  local mailpit_version="${MAILPIT_VERSION:?Set a pinned Mailpit release version.}"
  local mailpit_sha256="${MAILPIT_SHA256:?Set its published SHA-256 checksum.}"
  local remote_tree remote_archive
  [[ "$new_snapshot" =~ ^[a-z0-9][a-z0-9-]*$ && "$mailpit_version" =~ ^[0-9.]+$ \
    && "$mailpit_sha256" =~ ^[0-9a-f]{64}$ ]] || {
    echo "The snapshot name, version or checksum has an unexpected form." >&2
    exit 1
  }
  if virsh -c qemu:///system snapshot-info "$vm_name" "$new_snapshot" >/dev/null 2>&1; then
    echo "Snapshot already exists: $new_snapshot" >&2
    exit 1
  fi
  build_archive
  boot_guest
  remote_tree="/home/${guest_user}/.nestfind-baseline"
  remote_archive="${remote_tree}.tar.gz"
  scp "${ssh_options[@]}" "$archive" "${guest_user}@${ip}:${remote_archive}"
  ssh "${ssh_options[@]}" "${guest_user}@${ip}" \
    "umask 077; echo '${release_archive_hash}  ${remote_archive}' | sha256sum --check --status && rm -rf '${remote_tree}' && mkdir '${remote_tree}' && tar -xzf '${remote_archive}' -C '${remote_tree}'"
  NESTFIND_QEMU_OPERATOR_FILE="$operator_file" "$askpass" "Nestfind QEMU guest sudo password:" \
    | ssh -T "${ssh_options[@]}" "${guest_user}@${ip}" \
      "sudo -S -p '' env MAILPIT_VERSION='${mailpit_version}' MAILPIT_SHA256='${mailpit_sha256}' NESTFIND_REPO_ROOT='${remote_tree}' /bin/bash '${remote_tree}/deploy/qemu/vm-bootstrap.sh'"
  ssh "${ssh_options[@]}" "${guest_user}@${ip}" "rm -rf '${remote_tree}' '${remote_archive}'"
  stop_vm
  NESTFIND_VM_NAME="$vm_name" NESTFIND_VM_SNAPSHOT="$new_snapshot" \
    "$repo_root/deploy/qemu/host-snapshot.sh" create
  echo "New clean snapshot: $new_snapshot"
}

start_vm() {
  local archive_hash release_id remote_archive remote_tools public_url tunnel_env
  require_tunnel_mode
  build_archive
  archive_hash="$release_archive_hash"
  # This is a content-addressed workspace bundle ID, not necessarily a Git
  # commit: the launcher deliberately stages the user's current tracked edits.
  release_id="${archive_hash:0:40}"

  boot_guest
  remote_archive="/home/${guest_user}/nestfind-qemu-${release_id}.tar.gz"
  remote_tools="/home/${guest_user}/.nestfind-qemu-launch"
  launch_output="$(mktemp /tmp/nestfind-qemu-launch-output.XXXXXX)"

  scp "${ssh_options[@]}" "$archive" "${guest_user}@${ip}:${remote_archive}"
  ssh "${ssh_options[@]}" "${guest_user}@${ip}" \
    "sha256sum '${remote_archive}' | grep -Fq '${archive_hash}  ${remote_archive}'"
  ssh "${ssh_options[@]}" "${guest_user}@${ip}" \
    "umask 077; rm -rf '${remote_tools}'; mkdir -p '${remote_tools}'; tar -xzf '${remote_archive}' -C '${remote_tools}' deploy/qemu/guest-stage-launch.sh deploy/qemu/install-release.sh; chmod 700 '${remote_tools}/deploy/qemu/'*.sh"

  if [[ -n "${NESTFIND_ALLOWED_MAIL:-}" ]]; then
    tunnel_env="NESTFIND_ALLOWED_MAIL=$(printf '%q' "$NESTFIND_ALLOWED_MAIL")"
  else
    tunnel_env="NESTFIND_UNPROTECTED_SYNTHETIC_TEST=1"
  fi
  echo "Using the host-local operator file for guest sudo; no interactive prompt."
  # No TTY: sudo -S must not echo the operator password back into the log.
  if ! NESTFIND_QEMU_OPERATOR_FILE="$operator_file" "$askpass" "Nestfind QEMU guest sudo password:" \
    | ssh -T "${ssh_options[@]}" "${guest_user}@${ip}" \
      "sudo -S -p '' env ${tunnel_env} NESTFIND_RELEASE_ARCHIVE='${remote_archive}' NESTFIND_RELEASE_SHA256='${archive_hash}' NESTFIND_RELEASE_REVISION='${release_id}' /bin/bash '${remote_tools}/deploy/qemu/guest-stage-launch.sh'" \
    | tee "$launch_output"; then
    exit 1
  fi
  public_url="$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$launch_output" | tail -n 1 || true)"
  [[ -n "$public_url" ]] || {
    echo "Guest finished without reporting a temporary Cloudflare URL." >&2
    exit 1
  }

  # Fetch the generated demo credentials from the guest to a host-local 0600
  # file. The guest file is 0600 / nestfind-owned; we use sudo to read it.
  # The host-local file never enters source control.
  local host_creds_dir="${host_home}/.config/nestfind"
  local host_creds="${host_creds_dir}/demo-credentials"
  mkdir -p "$host_creds_dir"
  # The screenshot script reads the temporary address from here.
  rm -f -- "$url_file"
  (umask 077; printf '%s\n' "$public_url" > "$url_file")
  if NESTFIND_QEMU_OPERATOR_FILE="$operator_file" "$askpass" "Nestfind QEMU guest sudo password:" \
    | ssh -T "${ssh_options[@]}" "${guest_user}@${ip}" \
      "sudo -S -p '' sh -c 'test -f /var/nestfind/demo-credentials && cat /var/nestfind/demo-credentials'" \
    > "$host_creds"; then
    chmod 0600 "$host_creds"
    echo "Demo credentials written to: ${host_creds} (mode 0600, host-only)"
  else
    echo "Warning: could not fetch demo credentials from guest (demo seeding may not have run)." >&2
    rm -f "$host_creds"
  fi

  for _ in $(seq 1 15); do
    if curl --fail --silent --show-error --max-time 10 "$public_url/" >/dev/null; then
      echo "QEMU synthetic staging is publicly ready: $public_url"
      echo "WARNING: link-only Quick Tunnel; anyone with this URL can reach the synthetic guest."
      return 0
    fi
    sleep 2
  done
  echo "Guest services are ready, but the Fedora host could not reach ${public_url}. Keep the URL private and check it in a browser before relying on it." >&2
  exit 1
}

case "$action" in
  start)
    require_host_tools
    ensure_ssh_agent
    start_vm
    ;;
  logs)
    require_host_tools
    ensure_ssh_agent
    show_logs
    ;;
  baseline)
    require_host_tools
    ensure_ssh_agent
    make_baseline
    ;;
  archive)
    command -v git >/dev/null || { echo "Missing host command: git" >&2; exit 1; }
    command -v tar >/dev/null || { echo "Missing host command: tar" >&2; exit 1; }
    command -v gzip >/dev/null || { echo "Missing host command: gzip" >&2; exit 1; }
    build_archive
    tar -tzf "$archive"
    ;;
  stop)
    command -v virsh >/dev/null || { echo "Missing host command: virsh" >&2; exit 1; }
    stop_vm
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
