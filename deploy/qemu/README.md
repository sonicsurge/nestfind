# QEMU synthetic staging

`nestfind-pr10-rehearsal` is Nestfind's active synthetic staging environment.
It is disposable, contains no real data, and is not a production deployment or
replacement for the security review on a real server. The future direct-VPS templates remain in
[`../README.md`](../README.md). This staging environment creates the chain:

```text
Browser -> Cloudflare Quick Tunnel -> cloudflared in guest
        -> Nginx 127.0.0.1:8080 -> Next 127.0.0.1:3000
        -> Gunicorn 127.0.0.1:8000 -> PostgreSQL Unix socket / Redis loopback
```

There are no inbound router ports, public SSH, real users, identity media, or
payment credentials. Quick Tunnels end when `cloudflared` stops and receive a
new hostname on each start. The `--allowed-mail` PIN gate requires a recent
cloudflared release. An unprotected tunnel is permitted only with explicit
approval, synthetic data, private URL handling, and a recorded access-control gap.

## Launch it day to day

Once the guest bootstrap and `clean-os-hardened-v2-ssh` snapshot exist, this is the
normal operator workflow from the Fedora host:

```bash
./deploy/qemu/staging.sh start
# use the printed synthetic-test URL; anyone with it can open the guest
./deploy/qemu/staging.sh stop
```

`start` always reverts `nestfind-pr10-rehearsal` to the clean snapshot, uses the
current safe workspace bundle, seeds the README demo data, starts all services,
runs the local-boundary verification, and prints a fresh Quick Tunnel URL. The
default tunnel is **link-only**: anyone who obtains the URL can reach the
synthetic guest. Set `NESTFIND_ALLOWED_MAIL` only when you intentionally want
email-PIN protection. The SSH key passphrase and guest `sudo` password come from
the host-local file `~/.config/nestfind/qemu-operator.env` through
`deploy/qemu/operator-file.sh`. That file must be a regular non-symlink owned by
the invoking user with mode `0600`. It is parsed as data and is never sourced.
It contains only `NESTFIND_QEMU_GUEST_USER`, `NESTFIND_QEMU_SSH_PASSPHRASE`, and
`NESTFIND_QEMU_SUDO_PASSWORD`, each once. Values cannot contain `$`, backticks,
backslashes, or control characters. The launcher does not prompt. The operator
file stays outside git and outside release archives. `stop` gracefully powers
off the guest, revoking the temporary tunnel.

```bash
./deploy/qemu/staging.sh start
```

### Take the screenshots

With the guest running, this command signs in as every demo role, captures every
page, and writes [the gallery](../../docs/screenshots.md):

```bash
cd e2e && npm ci && npx playwright install chromium && npm run screenshots -- --vm
```

It reads the address and the demo logins that `start` saved in
`~/.config/nestfind/`. Stop the guest afterwards.

The remaining sections document one-time construction and the manual recovery
path. Use them only when diagnosing the automated launcher or rebuilding its
baseline.

### Required one-time SSH baseline setup

The snapshot selected by the launcher must already contain the staging **public
key** in the guest operator's `~/.ssh/authorized_keys`. The private key remains
only on the Fedora host. Before creating the clean snapshot, install and verify
the key once while password login is still available:

```bash
ssh-copy-id -i ~/.ssh/nestfind-qemu-staging.pub VM_USER@VM_ADDRESS
ssh -i ~/.ssh/nestfind-qemu-staging -o PasswordAuthentication=no \
  VM_USER@VM_ADDRESS 'hostname; id'
```

Preserve existing snapshots. Rebuild a new baseline with the reviewed bootstrap
after verifying the protected tunnel capability and key-only SSH. Each launch
installs the supported Node.js release when the baseline holds an older one. The normal launcher defaults to this new snapshot:

```bash
./deploy/qemu/staging.sh stop
NESTFIND_VM_SNAPSHOT=clean-os-hardened-v2 \
  ./deploy/qemu/host-snapshot.sh create
NESTFIND_QEMU_SNAPSHOT=clean-os-hardened-v2-ssh \
  NESTFIND_ALLOWED_MAIL='reviewer@example.com' ./deploy/qemu/staging.sh start
```

Create the `-ssh` child only after key-only authentication is confirmed. Never
delete or overwrite the original snapshots.

## 1. Build the clean guest

On the Fedora/libvirt host, use a supplied Ubuntu Server 26.04 ISO. This
helper creates a 3-vCPU, 3-GiB, 60-GiB qcow2 guest on libvirt's active
`default` NAT network and deliberately leaves Ubuntu account setup in the
installer, so secrets never appear in a command line or this repository.

```bash
deploy/qemu/host-create-vm.sh /absolute/path/to/ubuntu-26.04-live-server-amd64.iso
virsh -c qemu:///system console nestfind-pr10-rehearsal
```

After installing Ubuntu, copy this checked-out repository into the guest by a
local, operator-controlled method. Do not publish SSH through Cloudflare; a
temporary host-loopback SSH forward is optional. In the guest, run the
bootstrap as root, pinning the Mailpit version and checksum from its official
release checksums:

```bash
MAILPIT_VERSION='<pinned-version>' MAILPIT_SHA256='<published-sha256>' \
  NESTFIND_REPO_ROOT=/root/Nestfind deploy/qemu/vm-bootstrap.sh
```

Before installing any release or making any fixture, shut down the guest and
make the reusable baseline. The helper refuses to overwrite an existing
baseline. Revert to it before every later rehearsal; it requests a graceful
shutdown and refuses to force-stop a guest that has not shut down in 30 seconds.

```bash
sudo virsh shutdown nestfind-pr10-rehearsal
deploy/qemu/host-snapshot.sh create
# Each later rehearsal, from the host:
deploy/qemu/host-snapshot.sh revert
```

## 2. Transfer an approved release

Choose an explicitly reviewed revision from `origin/main` or the active
corrective PR. Make a host-side Git archive from that exact revision, hash it,
copy it privately into the guest, then verify the same hash inside the guest.
A Git archive contains no GitHub credential and is more reproducible than a
mutable checkout.

```bash
git fetch origin main
release_ref=origin/main
release_revision="$(git rev-parse "$release_ref")"
git archive --format=tar.gz --output "/tmp/nestfind-${release_revision}.tar.gz" "$release_ref"
sha256sum "/tmp/nestfind-${release_revision}.tar.gz"

# In the guest, after copying the archive to /root:
NESTFIND_RELEASE_ARCHIVE="/root/nestfind-${release_revision}.tar.gz" \
NESTFIND_RELEASE_SHA256='<host-output>' \
NESTFIND_RELEASE_REVISION="$release_revision" \
  deploy/qemu/install-release.sh
```

The installer creates a versioned release with its own virtualenv and makes
`/var/nestfind/current` a symlink only after locked Python dependencies and the
locked frontend build succeed. It does not create fixture accounts or start the
web app.

## 3. Open, bind, then expose the temporary URL

Start Nginx and cloudflared before the web services because the temporary
hostname does not exist yet. Run the tunnel in an unprivileged guest terminal
and record only its hostname in your restricted operator notes.

```bash
# In the guest as a non-root operator; it stays in the foreground.
NESTFIND_ALLOWED_MAIL='reviewer@example.com' deploy/qemu/start-quick-tunnel.sh
```

Copy the displayed `https://*.trycloudflare.com` origin exactly, then in a
second console as root generate fresh staging-only secrets and start the app:

```bash
NESTFIND_PUBLIC_URL='https://generated-name.trycloudflare.com' \
NESTFIND_ALLOWED_MAIL='reviewer@example.com' \
  deploy/qemu/configure-rehearsal-env.sh
deploy/qemu/verify-local-boundary.sh
```

Add `NESTFIND_QEMU_DEMO_SEED=1` to either configuration command when the
approved README demo accounts and listings are needed. This is independent of
the tunnel's access-control mode.

For an explicitly approved unprotected, synthetic-data-only staging session, omit
`NESTFIND_ALLOWED_MAIL` in both commands and set the exact one-shot flag when
configuring the guest. Keep the generated URL private: anyone with it can use
the app. The flag is intentionally not stored in any service environment file.

```bash
# As the unprivileged guest operator.
deploy/qemu/start-quick-tunnel.sh

# As root, after copying the generated URL.
NESTFIND_PUBLIC_URL='https://generated-name.trycloudflare.com' \
NESTFIND_UNPROTECTED_SYNTHETIC_TEST=1 \
NESTFIND_QEMU_DEMO_SEED=1 \
  deploy/qemu/configure-rehearsal-env.sh
deploy/qemu/verify-local-boundary.sh
```

`NESTFIND_QEMU_DEMO_SEED=1` is the only supported way to load the README demo
accounts and listings in QEMU staging. It runs `seed_demo` once with its
testing override scoped to that management command; neither flag is saved in a
service environment file. Use no demo seed on a direct VPS.

**Generated credentials.** `seed_demo` generates a unique random
password for every fixture on each run. No password is printed to stdout or
logs. After `staging.sh start` completes, read the generated credentials from
the host-local file `~/.config/nestfind/demo-credentials` (mode 0600, never
committed). To use staff access, sign in with the email and password from
`NESTFIND_DEMO_ADMIN_EMAIL` / `NESTFIND_DEMO_ADMIN_PASSWORD` in that file.
`seed_demo` refuses to run under `config.production_settings` unless a
root-owned rehearsal marker exists at `/etc/nestfind/rehearsal.marker`; that
file is created only by `deploy/qemu/vm-bootstrap.sh`, preventing seeding on a
real VPS via `NESTFIND_TESTING=1` alone. When staff fixtures are present,
consider enabling email-PIN (`NESTFIND_ALLOWED_MAIL`) to restrict URL access.

The adapter rejects a missing `CF-Connecting-IP`, deletes browser-supplied
forwarding headers, derives `X-Nestfind-Client-IP` only from Cloudflare's
header, and forces `X-Forwarded-Proto: https`. It does not use the direct-VPS
80/443 template, preventing a loopback HTTP-to-HTTPS redirect loop. Mailpit is
on guest loopback only (`127.0.0.1:1025` SMTP and `:8025` UI); inspect only
synthetic reset mail there.

## 4. Test, evidence, and teardown

Use [EVIDENCE-MATRIX.md](EVIDENCE-MATRIX.md) for the named
synthetic fixture and manual-browser work. Capture only safe protocol evidence:

```bash
NESTFIND_PUBLIC_URL='https://generated-name.trycloudflare.com' \
  deploy/qemu/capture-safe-evidence.sh
```

For synthetic backup/restore, use the existing
[`deploy/backup/RESTORE-DRILL.md`](../backup/RESTORE-DRILL.md) and keep its
off-host custody and 30-day lifecycle evidence separate. Stop cloudflared when
finished; the temporary URL must become unavailable. Shut down/revert the VM
before the next rehearsal instead of retaining accounts or media.

## Non-goals that remain open

Passing this QEMU staging run proves the protected public edge, browser behavior, VM
service boundary, and production-shaped app topology. It does **not** prove a
VPS's public-IP firewall or port scan, direct Nginx 80/443 behavior and origin
certificates, off-host encrypted-backup custody, production monitoring, or
real SMTP delivery. Those stay open until the review on a real server.
