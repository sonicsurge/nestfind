#!/usr/bin/env bash
# Install the supported Node.js release from its vendor repository, rather than
# accepting Ubuntu's changing default. Run as root inside the guest. It does
# nothing when that release is present, and upgrades guests from older snapshots.
set -euo pipefail

readonly node_major=24

[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
if command -v node >/dev/null && node --version | grep -q "^v${node_major}\."; then
  exit 0
fi

export DEBIAN_FRONTEND=noninteractive
readonly keyring=/etc/apt/keyrings/nodesource.gpg
readonly source_list=/etc/apt/sources.list.d/nodesource.list

install -d -m 0755 /etc/apt/keyrings
curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
  | gpg --batch --yes --dearmor -o "$keyring"
printf 'deb [signed-by=%s] https://deb.nodesource.com/node_%s.x nodistro main\n' \
  "$keyring" "$node_major" > "$source_list"
rm -f /etc/apt/preferences.d/nodesource-node20
cat > /etc/apt/preferences.d/nodesource <<'EOF'
Package: nodejs
Pin: origin deb.nodesource.com
Pin-Priority: 1001
EOF

# A freshly started guest may still be running its own package checks.
for attempt in 1 2 3 4 5 6; do
  apt-get update -qq && break
  [[ "$attempt" != 6 ]] || { echo "Could not refresh the package lists." >&2; exit 1; }
  sleep 10
done
apt-get install -y -qq -o DPkg::Lock::Timeout=120 --allow-downgrades \
  --no-install-recommends nodejs

node --version | grep -q "^v${node_major}\." || {
  echo "Node ${node_major} installation did not take effect." >&2
  exit 1
}
npm --version >/dev/null
