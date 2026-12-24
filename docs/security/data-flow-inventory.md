# Data-flow inventory

What personal data the app stores, who can see it, and how long it stays. Update this
page whenever a sensitive field, a storage location or an outside service changes.

| Data | Where it is stored | Who can see it | How long |
|---|---|---|---|
| Email, phone, role | PostgreSQL | The person and staff. An assigned scout and their client see each other's email | Until the account is deleted |
| Sessions | `HttpOnly` cookies in the browser; page scripts cannot read them | Next.js server only | 7 days, or until sign-out |
| Identity documents | Private files | Staff who review them; every opening is recorded | 90 days after the decision |
| Listing photos | Private originals without hidden data; a public copy while published | Everyone, while published | Files are deleted as soon as the photo is removed |
| Contact details of a listing | PostgreSQL | Landlord, staff, and people with a personal grant; every attempt is recorded | A grant lasts 7 days |
| Exact position of a home | PostgreSQL | The same people. Everyone else sees a point moved to a grid of about 400 m | With the listing |
| Briefs and stage notes | PostgreSQL | Client, assigned scout, staff | With the account |
| Chat and attachments | PostgreSQL and private files | Client and assigned scout | With the search or the account |
| Guardian links | Only a digest of the link | Anyone with the link, as fixed progress messages | 30 days, or until revoked |
| Reports, decisions, viewings, audit records | PostgreSQL | Staff | 2 years after the account is deleted, with the person replaced by an anonymous reference |
| Backups | Encrypted archives | Whoever holds the decryption key | 30 days |

## What leaves the server

- **OpenStreetMap** gets map requests for approximate areas only, without the page
  address. Exact positions are never sent, and chat locations appear as text.
- **The email service** delivers resets, sign-in links and progress messages. They
  never contain scout notes.

## Deleting an account

A person confirms with their password. The app removes their contact details,
documents, photos and own texts, and keeps safety evidence under an anonymous
reference ([ADR-017](../adr/017-erasure-and-evidence.md)). Reasons that staff wrote for
official actions stay for the same two years, even if that staff member deletes their
account. If a legal hold is active, the request is refused with a fixed message, and
staff are told.

## The privacy mailbox

Production refuses to start with a missing or placeholder privacy address. Before a
new server goes live:

1. Set `PRIVACY_SUPPORT_EMAIL` (Django) and `NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL`
   (Next.js) to the same mailbox, and make sure someone reads it.
2. Open `/privacy` and check the address shown there.
3. Send a test message from another account and confirm that it arrives.

This page describes the software. It is not legal advice.
