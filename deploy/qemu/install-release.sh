#!/usr/bin/env bash
# Install an immutable, host-verified release archive without giving the guest
# any GitHub credentials. Run as root in the VM after copying the archive in.
set -euo pipefail

: "${NESTFIND_RELEASE_ARCHIVE:?Set the absolute path to the git archive.}"
: "${NESTFIND_RELEASE_SHA256:?Set the archive SHA-256.}"
: "${NESTFIND_RELEASE_REVISION:?Set the 40-character release ID.}"
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
[[ "$NESTFIND_RELEASE_ARCHIVE" = /* && -r "$NESTFIND_RELEASE_ARCHIVE" ]] || {
  echo "Release archive must be a readable absolute path." >&2; exit 1;
}
[[ "$NESTFIND_RELEASE_REVISION" =~ ^[0-9a-f]{40}$ ]] || {
  echo "Release ID must be 40 lowercase hexadecimal characters." >&2; exit 1;
}
printf '%s  %s\n' "$NESTFIND_RELEASE_SHA256" "$NESTFIND_RELEASE_ARCHIVE" | sha256sum --check --status
tar -tzf "$NESTFIND_RELEASE_ARCHIVE" | grep -Eq '(^/|(^|/)\.\.(/|$))' && {
  echo "Archive has an unsafe member path." >&2; exit 1;
}

readonly release_dir="/var/nestfind/releases/${NESTFIND_RELEASE_REVISION}"
if [[ ! -f "$release_dir/.nestfind-release-ready" ]]; then
  [[ ! -e "$release_dir" ]] || {
    echo "Release path exists but is incomplete: $release_dir" >&2
    exit 1
  }
  stage_dir="$(mktemp -d /var/nestfind/releases/.stage.XXXXXX)"
  trap 'rm -rf -- "$stage_dir"' EXIT
  tar -xzf "$NESTFIND_RELEASE_ARCHIVE" -C "$stage_dir"
  [[ -f "$stage_dir/backend/requirements.lock" && -f "$stage_dir/frontend/package-lock.json" ]] || {
    echo "Archive is not the expected Nestfind release layout." >&2; exit 1;
  }
  chown -R nestfind:nestfind "$stage_dir"
  # The release contains no secrets. Keep its root traversable so the
  # unprivileged staging operator can run the tunnel/boundary helpers while
  # services retain ownership of the application tree.
  chmod 0755 "$stage_dir"
  runuser --user=nestfind -- node --version | grep -Eq '^v20\.' || {
    echo "The rehearsal guest must provide Node 20." >&2
    exit 1
  }
  runuser --user=nestfind -- npm --version >/dev/null || {
    echo "The rehearsal guest must provide npm." >&2
    exit 1
  }
  runuser --user=nestfind -- npm --prefix "$stage_dir/frontend" ci
  runuser --user=nestfind -- env NODE_ENV=production API_ORIGIN=http://127.0.0.1:8000 \
    NESTFIND_EDGE_CLIENT_IP_HEADER=X-Nestfind-Client-IP \
    NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL=privacy-rehearsal@example.invalid \
    npm --prefix "$stage_dir/frontend" run build
  mv "$stage_dir" "$release_dir"
  runuser --user=nestfind -- python3 -m venv "$release_dir/.venv"
  runuser --user=nestfind -- "$release_dir/.venv/bin/pip" install \
    --require-hashes --timeout 120 --retries 10 --resume-retries 5 \
    -r "$release_dir/backend/requirements.lock"
  touch "$release_dir/.nestfind-release-ready"
  chown nestfind:nestfind "$release_dir/.nestfind-release-ready"
  trap - EXIT
fi

install -m 0644 "$release_dir/deploy/qemu/systemd/nestfind-backend.service.template" \
  /etc/systemd/system/nestfind-backend.service
install -m 0644 "$release_dir/deploy/qemu/systemd/nestfind-frontend.service.template" \
  /etc/systemd/system/nestfind-frontend.service
for unit in nestfind-lifecycle nestfind-reservations; do
  install -m 0644 "$release_dir/deploy/qemu/systemd/$unit.service.template" "/etc/systemd/system/$unit.service"
  install -m 0644 "$release_dir/deploy/qemu/systemd/$unit.timer.template" "/etc/systemd/system/$unit.timer"
done
systemctl daemon-reload

ln -s "$release_dir" /var/nestfind/current.new
mv -Tf /var/nestfind/current.new /var/nestfind/current
echo "Installed release $NESTFIND_RELEASE_REVISION. Configure the temporary hostname before starting app services."
