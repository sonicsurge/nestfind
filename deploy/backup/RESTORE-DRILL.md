# Encrypted backup and isolated restore drill

This runbook is for the **authorized no-real-data staging** drill in PR-10.
It does not authorize a production restore, real-user data, or copying a
production secret to another host.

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
  policy and a post-expiry deletion result for PR-10.
- `BACKUP_DESTINATION` must be an approved separate account/service. It is an
  rclone destination path, for example `approved-remote:nestfind-staging`; do
  not place credentials in the value.

## Backup creation

1. Create `/etc/nestfind/backup.env`, mode `0640`, owned by
   `root:nestfind`. It must hold only the approved remote name, the public age
   recipient, and the service-specific backup confirmation. Keep the decrypt
   identity outside the VPS.
2. Use the same service environment as Django plus
   `NESTFIND_BACKUP_CONFIRMED=synthetic-staging`. Run
   `deploy/backup/backup.sh.template` only as the `nestfind` service user.
3. Record the archive name, upload result, encrypted-object checksum result,
   and remote lifecycle policy. Never record database URLs, object credentials,
   account identifiers, or raw tombstone content in the evidence.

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
   `RESTORE_STAGE_DIR`, then run `restore-stage.sh.template`. It verifies age
   authentication and checksums but performs no destructive action.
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

PR-10 must attach redacted evidence of this drill and verify the live remote
retention policy. This runbook is preparation only.
