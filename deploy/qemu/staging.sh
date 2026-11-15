#!/usr/bin/env bash
# Launch or stop the disposable QEMU synthetic-staging environment from the
# Fedora host. It never reads, writes, or accepts passwords in source control.
set -euo pipefail

readonly action="${1:-}"
readonly repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
readonly vm_name="${NESTFIND_QEMU_VM:-nestfind-pr10-rehearsal}"
readonly snapshot_name="${NESTFIND_QEMU_SNAPSHOT:-clean-os-hardened-v2-ssh}"
readonly guest_user="${NESTFIND_QEMU_GUEST_USER:-sonic}"
readonly host_user="$(id -un)"
readonly host_home="$(getent passwd "$host_user" | cut -d: -f6)"
readonly ssh_key="${NESTFIND_QEMU_SSH_KEY:-${host_home}/.ssh/nestfind-qemu-staging}"
readonly sudo_askpass="${NESTFIND_QEMU_SUDO_ASKPASS:-/usr/bin/ksshaskpass}"

archive=""
archive_dir=""
release_archive_hash=""
known_hosts=""
launch_output=""
agent_started=0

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
Usage: deploy/qemu/staging.sh start|stop|archive

start: revert the disposable VM to the selected clean snapshot, deploy the
       current safe workspace bundle, seed demo data, start a protected
       synthetic tunnel, verify boundaries, and print its new private URL.
stop:  gracefully stop the VM, which also revokes the temporary tunnel.
archive: print the verified tracked-file release manifest without starting a VM.

Optional overrides: NESTFIND_QEMU_VM, NESTFIND_QEMU_SNAPSHOT,
NESTFIND_QEMU_GUEST_USER, NESTFIND_QEMU_SSH_KEY, and NESTFIND_ALLOWED_MAIL.
Set NESTFIND_UNPROTECTED_SYNTHETIC_TEST=1 only for explicitly approved,
private synthetic testing; it cannot provide closure evidence.
EOF
}

require_host_tools() {
  for command in curl git tar gzip sha256sum virsh ssh scp ssh-add ssh-agent tee; do
    command -v "$command" >/dev/null || {
      echo "Missing host command: $command" >&2
      exit 1
    }
  done
  [[ -r "$ssh_key" ]] || {
    echo "SSH key not found: $ssh_key" >&2
    exit 1
  }
  [[ -x "$sudo_askpass" ]] || {
    echo "Guest sudo askpass program is not executable: $sudo_askpass" >&2
    exit 1
  }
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
  # Prompts only on the host terminal when the key is passphrase-protected.
  ssh-add "$ssh_key" >/dev/null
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
    echo "Choose protected NESTFIND_ALLOWED_MAIL or unprotected synthetic mode, not both." >&2
    exit 1
  fi
  if [[ -z "$allowed_mail" && "$unprotected" != "1" ]]; then
    echo "Set NESTFIND_ALLOWED_MAIL for protected rehearsal access." >&2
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
}

stop_vm() {
  local state
  state="$(virsh -c qemu:///system domstate "$vm_name")"
  if [[ "$state" == "shut off" ]]; then
    echo "$vm_name is already shut off."
    return 0
  fi
  virsh -c qemu:///system shutdown "$vm_name"
  for _ in $(seq 1 30); do
    [[ "$(virsh -c qemu:///system domstate "$vm_name")" == "shut off" ]] && {
      echo "$vm_name stopped; its temporary tunnel is revoked."
      return 0
    }
    sleep 1
  done
  echo "$vm_name did not shut down within 30 seconds; refusing to force-stop it." >&2
  exit 1
}

start_vm() {
  local archive_hash release_id ip remote_archive remote_tools public_url tunnel_env
  require_tunnel_mode
  build_archive
  archive_hash="$release_archive_hash"
  # This is a content-addressed workspace bundle ID, not necessarily a Git
  # commit: the launcher deliberately stages the user's current tracked edits.
  release_id="${archive_hash:0:40}"

  NESTFIND_VM_NAME="$vm_name" NESTFIND_VM_SNAPSHOT="$snapshot_name" \
    "$repo_root/deploy/qemu/host-snapshot.sh" revert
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
  echo "A graphical prompt will request the guest sudo password; it is never stored."
  if ! "$sudo_askpass" "Nestfind QEMU guest sudo password:" \
    | ssh -tt "${ssh_options[@]}" "${guest_user}@${ip}" \
      "sudo -S -p '' env ${tunnel_env} NESTFIND_RELEASE_ARCHIVE='${remote_archive}' NESTFIND_RELEASE_SHA256='${archive_hash}' NESTFIND_RELEASE_REVISION='${release_id}' /bin/bash '${remote_tools}/deploy/qemu/guest-stage-launch.sh'" \
    | tee "$launch_output"; then
    exit 1
  fi
  public_url="$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$launch_output" | tail -n 1 || true)"
  [[ -n "$public_url" ]] || {
    echo "Guest finished without reporting a temporary Cloudflare URL." >&2
    exit 1
  }
  for _ in $(seq 1 15); do
    if curl --fail --silent --show-error --max-time 10 "$public_url/" >/dev/null; then
      echo "QEMU synthetic staging is publicly ready: $public_url"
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
