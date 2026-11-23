#!/usr/bin/env bash
# Parse the host-local QEMU operator file as data. Do not source it or execute its values.
# shellcheck shell=bash

operator_file_metadata_ok() {
  local uid="$1" mode="$2" filetype="$3" symlink="$4" expected_uid="$5"
  [[ "$symlink" == "0" ]] || return 1
  [[ "$filetype" == "regular file" || "$filetype" == "regular empty file" ]] || return 1
  [[ "$mode" == "600" ]] || return 1
  [[ "$uid" == "$expected_uid" ]] || return 1
}

operator_file_fail() {
  echo "QEMU operator file was rejected. It must be a regular, non-symlink file owned by the invoking user with mode 0600, and contain only the three documented keys with plain values." >&2
  return 1
}

operator_value_ok() {
  local key="$1" value="$2"
  [[ -n "$value" && ${#value} -le 512 ]] || return 1
  [[ "$value" != *$'\n'* && "$value" != *$'\r'* && "$value" != *$'\t'* ]] || return 1
  [[ "$value" != *'$'* && "$value" != *'`'* && "$value" != *'\'* ]] || return 1
  if [[ "$value" =~ [[:cntrl:]] ]]; then
    return 1
  fi
  if [[ "$key" == "NESTFIND_QEMU_GUEST_USER" ]]; then
    [[ "$value" =~ ^[a-z_][a-z0-9_-]*$ ]] || return 1
  fi
}

load_operator_file() {
  local file="$1"
  local uid="" mode="" filetype="" size="" line="" key="" value="" seen=" "
  unset NESTFIND_QEMU_GUEST_USER NESTFIND_QEMU_SSH_PASSPHRASE NESTFIND_QEMU_SUDO_PASSWORD
  [[ -n "$file" ]] || { operator_file_fail; return 1; }
  case "$file" in
    /dev/stdin|/dev/fd/*|/proc/self/fd/*) operator_file_fail; return 1 ;;
  esac
  if [[ -L "$file" ]]; then
    operator_file_fail
    return 1
  fi
  [[ -e "$file" ]] || { operator_file_fail; return 1; }
  uid="$(stat -c %u -- "$file")"
  mode="$(stat -c %a -- "$file")"
  filetype="$(stat -c %F -- "$file")"
  size="$(stat -c %s -- "$file")"
  operator_file_metadata_ok "$uid" "$mode" "$filetype" 0 "$(id -u)" || {
    operator_file_fail
    return 1
  }
  [[ "$size" -le 4096 ]] || { operator_file_fail; return 1; }
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ "$line" =~ ^([A-Z][A-Z0-9_]*)=(.*)$ ]] || { operator_file_fail; return 1; }
    key="${BASH_REMATCH[1]}"
    value="${BASH_REMATCH[2]}"
    case "$key" in
      NESTFIND_QEMU_GUEST_USER|NESTFIND_QEMU_SSH_PASSPHRASE|NESTFIND_QEMU_SUDO_PASSWORD) ;;
      *) operator_file_fail; return 1 ;;
    esac
    [[ "$seen" != *" $key "* ]] || { operator_file_fail; return 1; }
    seen+="$key "
    operator_value_ok "$key" "$value" || { operator_file_fail; return 1; }
    case "$key" in
      NESTFIND_QEMU_GUEST_USER) NESTFIND_QEMU_GUEST_USER=$value ;;
      NESTFIND_QEMU_SSH_PASSPHRASE) NESTFIND_QEMU_SSH_PASSPHRASE=$value ;;
      NESTFIND_QEMU_SUDO_PASSWORD) NESTFIND_QEMU_SUDO_PASSWORD=$value ;;
    esac
  done < "$file"
  [[ -n "${NESTFIND_QEMU_GUEST_USER:-}" \
    && -n "${NESTFIND_QEMU_SSH_PASSPHRASE:-}" \
    && -n "${NESTFIND_QEMU_SUDO_PASSWORD:-}" ]] || { operator_file_fail; return 1; }
}
