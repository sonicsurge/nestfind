#!/usr/bin/env bash
# Create the disposable PR-10 rehearsal guest. The Ubuntu installer remains
# interactive by design: no account password, SSH key, or secret is accepted
# by this host-side helper.
set -euo pipefail

readonly vm_name="${NESTFIND_VM_NAME:-nestfind-pr10-rehearsal}"
readonly iso_path="${1:?usage: $0 /absolute/path/to/ubuntu-server.iso}"
readonly disk_path="/var/lib/libvirt/images/${vm_name}.qcow2"

[[ "$iso_path" = /* && -r "$iso_path" ]] || {
  echo "ISO must be a readable absolute path" >&2
  exit 2
}
command -v virsh >/dev/null
command -v virt-install >/dev/null || {
  echo "virt-install is required (install virtinst on the host)." >&2
  exit 2
}
virsh -c qemu:///system net-info default >/dev/null
if virsh -c qemu:///system dominfo "$vm_name" >/dev/null 2>&1; then
  echo "Refusing to replace existing domain: $vm_name" >&2
  exit 1
fi
[[ ! -e "$disk_path" ]] || {
  echo "Refusing to replace existing disk: $disk_path" >&2
  exit 1
}

exec virt-install \
  --connect qemu:///system \
  --name "$vm_name" \
  --memory 3072 \
  --vcpus 3 \
  --disk "path=$disk_path,size=60,format=qcow2,bus=virtio" \
  --cdrom "$iso_path" \
  --network network=default,model=virtio \
  --graphics none \
  --console pty,target.type=serial \
  --osinfo detect=on,require=off \
  --noautoconsole
