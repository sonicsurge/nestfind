#!/usr/bin/env bash
# Print one value from the host-local QEMU operator file. Contains no secrets.
set -euo pipefail

readonly operator_file="${NESTFIND_QEMU_OPERATOR_FILE:-${HOME}/.config/nestfind/qemu-operator.env}"
readonly prompt="${1:-}"

if [[ ! -r "$operator_file" ]]; then
  echo "Missing QEMU operator file: $operator_file" >&2
  exit 1
fi

# shellcheck disable=SC1090
source "$operator_file"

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

value="${!key-}"
if [[ -z "$value" ]]; then
  echo "Operator file is missing ${key}." >&2
  exit 1
fi
printf '%s\n' "$value"
