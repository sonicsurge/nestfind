# Nestfind data-flow inventory

Owner: Nestfind privacy support owner. Review this inventory whenever a sensitive field, storage backend, or third-party provider changes.

- Accounts and session cookies: PostgreSQL plus host-only BFF cookies; browser session/local storage holds only the short-lived client state required by the BFF. Password resets use one-time Django tokens; reset query credentials and guardian capability paths are no-store/no-referrer and redacted from configured request/error logs.
- Verification documents, chat attachments, and listing working media: private storage; verification reviewers and authorised staff only; lifecycle expiry/erasure controls apply. Verification media is retained for 90 days after final decision; deleted chat/listing media for 30 days.
- Published listing derivatives: normalized metadata-free images only, served while publication is active.
- Briefs, private chat, and guardian shares: guardian capability hash/prefix, expiry, and a narrow guardian-safe projection; never raw capability storage, contact, payment, chat, or internal notes. Private chat locations stay inside Nestfind and are rendered as text.
- Locations: public coarsened pins only may use OpenStreetMap tiles/embed and the browser sends no referrer. Exact pins require an active viewing grant and never render an external map. Nestfind does not use Nominatim for private chat or exact-location flows.
- Operational events: moderation, access, lifecycle, and financial events retain only fields required for operation. Audit events retain for two years; backups expire within 30 days. Password-confirmed authenticated erasure uses `/api/v1/auth/erasure/`, anonymised tombstones, and expiry-dated legal holds. Under ADR-017 (PR-9.40), erasure keeps reports, enforcement and moderation events, viewing records and scout audit events for two years after the erasure date, pseudonymised by the tombstone digest (the erased user's own free text, contact fields and media are removed; PR-9.72: scout stage-log notes, audit reasons and viewing evidence notes written by or naming the erased user are replaced with a fixed redaction label); `run_data_lifecycle` purges them when the period ends. PR-9.74 (NF-SEC-078, ADR-017 option b): reasons staff wrote on finance, override, assignment and lease audit events, `ViewingRecord.staff_override_reason`, enforcement and moderation reasons are organisational records kept for the same two years even when the staff account is erased.

The public privacy notice is engineering documentation, not legal certification. Production requires accountable `PRIVACY_SUPPORT_EMAIL` and `NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL`; development explicitly uses `privacy@nestfind.local` when the backend address is omitted. Doc placeholders such as `privacy@example.com` or `*.local` fail closed under `config.production_settings` (PR-9.25 / NF-SEC-046).

## Privacy-support mailbox smoke test (PR-9.25)

Operators must prove the configured privacy mailbox before admitting a staging host:

1. Set matching `PRIVACY_SUPPORT_EMAIL` (Django) and `NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL` (Next) to the same monitored inbox — not `example.com` / `.local` placeholders.
2. Open `/privacy` on the public origin and confirm the mailto link shows that address.
3. Send a short test message to the address (from an external account if possible).
4. Confirm delivery: production/staging IMAP or ticket queue; QEMU rehearsal uses Mailpit on the guest (`http://127.0.0.1:8025` inside the VM) and must show the message there.
5. Record pass/fail in the deployment evidence pack; do not commit the mailbox credentials or message bodies.
