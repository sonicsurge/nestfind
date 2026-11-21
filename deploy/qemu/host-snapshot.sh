#!/usr/bin/env bash
# Create or revert the clean guest snapshot. This never deletes a VM disk.
set -euo pipefail

readonly action="${1:?usage: $0 create|revert}"
readonly vm_name="${NESTFIND_VM_NAME:-nestfind-pr10-rehearsal}"
readonly snapshot_name="${NESTFIND_VM_SNAPSHOT:-clean-os-hardened}"

case "$action" in
  create)
    [[ "$(virsh -c qemu:///system domstate "$vm_name")" == "shut off" ]] || {
      echo "Shut down $vm_name before creating its clean snapshot." >&2
      exit 1
    }
    if virsh -c qemu:///system snapshot-info "$vm_name" "$snapshot_name" >/dev/null 2>&1; then
      echo "Snapshot already exists: $snapshot_name" >&2
      exit 1
    fi
    virsh -c qemu:///system snapshot-create-as "$vm_name" "$snapshot_name" \
      --description "Clean OS-hardened PR-10 rehearsal baseline; no fixtures or tunnel URL" \
      --atomic
    ;;
  revert)
    if [[ "$(virsh -c qemu:///system domstate "$vm_name")" != "shut off" ]]; then
      virsh -c qemu:///system shutdown "$vm_name"
      for _ in $(seq 1 30); do
        [[ "$(virsh -c qemu:///system domstate "$vm_name")" == "shut off" ]] && break
        sleep 1
      done
      [[ "$(virsh -c qemu:///system domstate "$vm_name")" == "shut off" ]] || {
        echo "Guest did not shut down within 30 seconds; stop it deliberately, then retry." >&2
        exit 1
      }
    fi
    virsh -c qemu:///system snapshot-revert "$vm_name" "$snapshot_name"
    virsh -c qemu:///system start "$vm_name"
    ;;
  *)
    echo "Unknown action: $action" >&2
    exit 2
    ;;
esac
