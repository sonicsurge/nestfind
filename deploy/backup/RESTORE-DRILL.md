# Encrypted backup and isolated restore drill

This runbook is for the **authorized no-real-data staging** drill.
It does not authorize a production restore, real-user data, or copying a
production secret to another host.

## Streaming archive format

Each backup archive contains only ciphertext objects; no plaintext file is
written to disk at any point during backup creation:

| Object | Contents |
|---|---|
| `database.dump.age` | `pg_dump --format=custom` piped through `age` |
| `public-media.tar.age` | `tar` of `MEDIA_ROOT` piped through `age` |
| `private-media.tar.age` | `tar` of `PRIVATE_MEDIA_ROOT` piped through `age` |
| `tombstone-ledger.json.age` | JSON export encrypted on the data volume |
| `checksums.sha256.age` | SHA-256 of the four `.age` files above, then encrypted |

The `checksums.sha256` manifest lists hashes of the **ciphertext** objects, not
plaintext payloads.  The restore script verifies ciphertext integrity before
decrypting; a corrupted or tampered object is detected before any plaintext
lands on disk.

## Ownership and retention

- Assign a named backup owner and a different key-recovery approver before the
  first run. The backup operator can upload encrypted objects but must not hold
  the only recovery identity.
- Store the age recipient and its recovery identity in the approved secret
  manager, not in `/etc/nestfind/backup.env`, shell history, a ticket, or this
  repository. Test key rotation by restoring one retained synthetic archive
  with the new recovery process.
- Configure the off-host object-store lifecycle to expire every backup object,
  including media and tombstone ledger objects, after 30 days. Capture that
  policy and a post-expiry deletion result.
- `BACKUP_DESTINATION` must be an approved separate account/service. It is an
  rclone destination path, for example `approved-remote:nestfind-staging`; do
  not place credentials in the value.

## Backup creation

1. Create `/etc/nestfind/backup.env`, mode `0640`, owned by
   `root:nestfind`. It must hold: the approved remote name
   (`BACKUP_DESTINATION`), the public age recipient (`BACKUP_AGE_RECIPIENT`),
   the service-specific backup confirmation (`NESTFIND_BACKUP_CONFIRMED`), and
   the encrypted-volume base path (`NESTFIND_ENCRYPTED_DATA_VOL`; default
   `/var/nestfind/backups`, must be on the encrypted filesystem, never `/tmp`).
   Keep the decrypt identity outside the VPS.
2. Use the same service environment as Django plus
   `NESTFIND_BACKUP_CONFIRMED=synthetic-staging` (or the dated real-data value
   as described in [who holds the keys](../../docs/deployment.md#who-holds-the-keys)).
   Run `deploy/backup/backup.sh.template` only as the `nestfind` service user,
   or via the systemd timer `nestfind-backup.timer`.
3. Record the archive name, upload result, ciphertext checksum, and remote
   lifecycle policy. Never record database URLs, object credentials, account
   identifiers, or raw tombstone content in the evidence.

The backup template performs only new encrypted uploads. It does not delete
remote objects or enforce retention; the off-host lifecycle policy is the
required retention control.

## Restore drill

1. Provision an isolated PostgreSQL instance, empty public/private media
   roots, a new synthetic-only Django secret, and a network policy that blocks
   public ingress and mail/payment delivery. Its database name must satisfy the
   project disposable-test naming guard; it must never resolve to production.
2. Create an empty, mode-0700 restore staging directory. Set
   `NESTFIND_RESTORE_TARGET=isolated-synthetic`, `BACKUP_ARCHIVE`, and
   `RESTORE_STAGE_DIR`, then run `restore-stage.sh.template`. The script
   downloads `checksums.sha256.age` first, decrypts it to verify ciphertext
   hashes on all downloaded `.age` objects, then decrypts each payload.
   It verifies age authentication and checksums but performs no destructive
   action.
3. With a second operator present, replace only the isolated target database
   from `database.dump` using the local PostgreSQL procedure. Extract media
   archives only into the isolated roots. Record the exact target hostname and
   database name in the restricted drill record.
4. Before starting any media-serving worker, set a fresh opaque
   `NESTFIND_RESTORE_RUN_ID` and `NESTFIND_RESTORE_MODE=1`; then run:

   ```text
   python manage.py reconcile_restored_lifecycle --ledger /restricted/stage/tombstone-ledger.json --restore-run-id <fresh-id> --confirm-restore-reconciliation
   ```

   This replays erased subjects from the signed redacted ledger and creates the
   restore gate. A gate retained inside an old backup is insufficient.
5. Run migrations and synthetic smoke tests. Prove one pre-erased synthetic
   account remains erased, an active legal hold remains honored, private media
   has no web-server route, and public/private media checksums match the staged
   payload. Record failures and stop rather than opening the target publicly.
6. Have the two operators sign the restricted result, disable the target, and
   follow the approved disposal process for its temporary database/media. Do
   not turn a successful drill into a production admission decision.

Before real data is allowed, someone must review redacted evidence of this drill
and check the live remote retention policy. This runbook is preparation only.
