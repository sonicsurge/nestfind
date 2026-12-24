# Deployment

**Nestfind is not deployed yet.** The setup has been rehearsed in a virtual machine
that is built like a real server. This page explains the plan, how the rehearsal works,
and what must happen before real people use it.

## Plan for one server

```mermaid
flowchart LR
    internet((Internet)) -- "443" --> nginx["Nginx<br/>HTTPS, headers, size limits"]
    subgraph vps["One Linux server"]
        nginx -- "127.0.0.1:3000" --> next["Next.js"]
        next -- "127.0.0.1:8000" --> gunicorn["Gunicorn, 2 processes<br/>Django"]
        gunicorn --> pg[("PostgreSQL")]
        gunicorn --> redis[("Redis")]
        timers["systemd timers"] --> pg
    end
    timers -- "encrypted" --> store[("Storage elsewhere")]
```

| File | What it sets up |
|---|---|
| [`deploy/nginx/`](../deploy/nginx) | HTTPS, redirects, security headers, size limits, no logs for secret links |
| [`deploy/systemd/`](../deploy/systemd) | Next.js and Django as services with few rights; three timers |
| [`deploy/backup/`](../deploy/backup) | Encrypted backup and restore |
| [`.env.production.example`](../.env.production.example) | Every required setting |

Three timers are a required part of the setup: expiry and deletion of old data every
hour, release of forgotten upload space every 15 minutes, and a backup every day.

The step-by-step guide is in [`deploy/README.md`](../deploy/README.md).

## The rehearsal machine

One command resets a local virtual machine to a clean state, installs the app the way
a server would, loads the demo, and opens a temporary public address:

```bash
./deploy/qemu/staging.sh start
```

It found problems that no unit test could: a Python environment that broke when a
release was moved into place, checks that ran before the services were ready, service
files left over from an older release, and error pages after an update had restarted
the database. All [screenshots](screenshots.md) come from this machine. The full guide is in
[`deploy/qemu/README.md`](../deploy/qemu/README.md), and
[ADR-015](adr/015-rehearsal-server.md) explains why it exists.

## Backups

The backup job encrypts the database and files *while* reading them, so no readable
copy ever touches the disk. It uses [age](https://age-encryption.org), and only the
public key is on the server. Archives are kept for 30 days in storage outside the
server. [`RESTORE-DRILL.md`](../deploy/backup/RESTORE-DRILL.md) describes how to
practise a restore, which also applies all past account deletions again.

### Who holds the keys

Set this up before the first backup of real data.

1. **Create the key pair** with `age-keygen` on a computer other than the server. Put
   only the public key on the server, as `BACKUP_AGE_RECIPIENT` in
   `/etc/nestfind/backup.env`.
2. **Store the private key** in a password manager or secret manager. Never keep it on
   the server or in this repository. It is needed only for a restore.
3. **Name two people:** one runs the backups, and another can get the private key.
4. **Change the key** once a year, and whenever it may have leaked. Test the new key
   with a restore.
5. **If the private key is lost,** old backups cannot be opened. Create a new key and
   make a new backup at once.

Install the script outside the release folder, so an update cannot remove it:

```bash
sudo install -D -o root -g root -m 0755 deploy/backup/backup.sh.template /usr/local/lib/nestfind/backup.sh
```

After the first run, `systemctl status nestfind-backup.service` must show
`status=0/SUCCESS`.

## Before real people use it

The eight checks are listed under [Security: still open](security.md#still-open).
Until they pass on the real server, the app may hold invented data only.
