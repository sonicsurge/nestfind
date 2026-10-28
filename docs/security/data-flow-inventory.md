# Nestfind data-flow inventory

Owner: Nestfind privacy support owner. Review this inventory whenever a sensitive field, storage backend, or third-party provider changes.

- Accounts and session cookies: PostgreSQL plus host-only BFF cookies; password resets use one-time Django tokens.
- Verification documents, chat attachments, and listing working media: private storage; staff-only authenticated access; lifecycle expiry/erasure controls apply.
- Published listing derivatives: normalized metadata-free images only, served while publication is active.
- Briefs and guardian shares: capability hash/prefix, expiry, and a narrow guardian-safe projection; never raw capability storage, contact, payment, chat, or internal notes.
- Locations: public coarsened pins; exact pins require an active viewing grant. OpenStreetMap tiles and Nominatim search receive only user-entered public search terms and approved precision.
- Operational events: moderation, access, lifecycle, and financial events retain only the fields required for operation and are subject to documented retention.

The public privacy notice is engineering documentation, not legal certification. Production support contact is `PRIVACY_SUPPORT_EMAIL` / `NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL`.
