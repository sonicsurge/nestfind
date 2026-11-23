#!/usr/bin/env bash
# Print one value from the host-local QEMU operator file. Contains no secrets.
set -euo pipefail

readonly script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "${script_dir}/operator-file.sh"

readonly operator_file="${NESTFIND_QEMU_OPERATOR_FILE:-${HOME}/.config/nestfind/qemu-operator.env}"
readonly prompt="${1:-}"

if ! load_operator_file "$operator_file"; then
  exit 1
fi

key=""
case "$prompt" in
  *passphrase*|*Passphrase*|*SSH*)
    key="NESTFIND_QEMU_SSH_PASSPHRASE"
    ;;
  *sudo*|*Sudo*|*guest*)
    key="NESTFIND_QEMU_SUDO_PASSWORD"
    ;;
  NESTFIND_QEMU_SSH_PASSPHRASE|NESTFIND_QEMU_SUDO_PASSWORD|NESTFIND_QEMU_GUEST_USER)
    key="$prompt"
    ;;
  *)
    # SSH_ASKPASS receives the ssh-add prompt text; treat unknown prompts as
    # the key passphrase so BatchMode never falls through to a TTY.
    key="NESTFIND_QEMU_SSH_PASSPHRASE"
    ;;
esac

value=""
case "$key" in
  NESTFIND_QEMU_SSH_PASSPHRASE) value="${NESTFIND_QEMU_SSH_PASSPHRASE}" ;;
  NESTFIND_QEMU_SUDO_PASSWORD) value="${NESTFIND_QEMU_SUDO_PASSWORD}" ;;
  NESTFIND_QEMU_GUEST_USER) value="${NESTFIND_QEMU_GUEST_USER}" ;;
esac
if [[ -z "$value" ]]; then
  echo "Operator file is missing the requested value." >&2
  exit 1
fi
printf '%s\n' "$value"
