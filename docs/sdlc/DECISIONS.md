# Nestfind — Architecture Decision Records / Decisions Log

Prompted by **pr-navigator**: save important decisions here before coding.

## Template

```
### ADR-XXX — Title
- Date:
- Status: Proposed | Accepted | Superseded
- Context:
- Decision:
- Consequences:
```

## Log

### ADR-001 — Stack
- Date: 2026-08
- Status: Accepted
- Context: Solo builder, Nestfind v1 web app
- Decision: Django 5 + DRF + PostgreSQL + Next.js App Router + JWT
- Consequences: Separate frontend/backend; hybrid Django Admin + Next admin ops

### ADR-002 — PR delivery model
- Date: 2026-08
- Status: Accepted
- Context: AI-assisted vertical slices
- Decision: Numbered branches `PR-XX-slug`; one ticket file per PR; user merges only; DoD = API tests + UI checks + docs + screenshots
- Consequences: Slower than cowboy coding; clearer review and teaching

### ADR-003 — UX review outcomes (Aug 2026)
- Date: 2026-08
- Status: Accepted
- Context: UX review notes after Product Overview / Monetization / Trust review
- Decision: v1 includes caretaker contact, move-in total, parent share link, approx pin + stricter contact gate. Defer matatu routes, smart university defaults, viewing safety, voice notes. Block auto M-Pesa commission until estate-agent registration is resolved.
- Consequences: PR-05 and PR-07 carry accepted UX; monetization automation stays post-v1

### ADR-004 — Contact / pin gate (amended PR-9.1 / PR-9.21)
- Date: 2026-08 (finalized 2026-09 in PR-05; amended 2026-09 — contact login-only; amended 2026-10 — listing primary CTA is Request a scout; amended 2026-10 — PR-9.1 scoped disclosure; amended 2026-11 — PR-9.21 approximate distance)
- Status: Accepted (amended)
- Context: UX review flagged approx pin until viewing + stricter contact gate vs login-only v1. Product later reverted contact to login-only while keeping approximate pin until viewing. Listing detail then replaced Show contact with a scout-brief entry (PR-11). The 2026-11 re-audit showed public `max_distance_km` still classified on exact stored coordinates (NF-SEC-003).
- Decision: **Amended:** Anonymous list/detail never include poster/caretaker phones. `GET /api/v1/listings/{id}/contact/` returns contact only to the listing poster, staff, the staff-designated scout, or the specifically granted seeker/student; anonymous receives **401** and every other authenticated caller **403**. Staff issue a viewing grant after confirming an accompanied viewing; it expires seven days after issue and is immediately revocable with a reason. Contact reads are throttled through the security cache and recorded without returned PII. Listing title, description, and location text are scanned at approval; a flagged listing needs a completed checklist and a reasoned moderator override before publication. The **public listing detail** has no reveal CTA, but an authenticated grant holder sees restricted contact automatically with expiry copy. Public list/detail pins and anonymous distance filters use the same deterministic ~400 m approximate cell; exact coordinates never drive public filters and never enter external map/geocoder URLs. Exact pins remain grant-gated (poster/staff/assigned scout/active grant) and render only as Nestfind-local copy — no OpenStreetMap embed for exact precision.
- Consequences: Contact access is no longer an account-wide scraping surface. Two exact points in one public cell are indistinguishable through distance thresholds. PR-10 still supplies staging/network proof for real-data admission.

### ADR-005 — Private ID vault + verification rules (PR-02)
- Date: 2026-08
- Status: Accepted (amended Oct 2026 — staff Next.js review)
- Context: Trust §8 requires ID front/back, selfie, and approval letter never on public URLs; PR-02 ships VerificationApplication before listings exist.
- Decision: Store verification files under `PRIVATE_MEDIA_ROOT` (default `backend/private_media/`) via a custom `FileSystemStorage` that does not expose public URLs. Do not mount the private root on `MEDIA_URL` / Nginx. **No** long-lived signed public links. Staff review documents through the Next.js **Poster verification** queue (`/dashboard/admin/verification`) via **staff-authenticated** admin API streams (`IsAdminUser` + Bearer `GET …/files/{field}/`). Django Admin remains a backup reviewer UI. On approve: set `User.is_verified_poster=True`; set `is_student_verified=True` only if an approval letter is on that application. ID-only approval first is allowed; a later application with a letter (when already verified but not student-verified, and no pending app) upgrades the student flag on approve. At most one `pending` application per user; re-apply after `rejected`. Listing-submit gate (“only Verified Poster may submit listings”) is enforced in PR-03 when listing create/submit exists.
- Consequences: Local isolation + staff JWT file streams; encrypted volume / Nginx isolation land with deploy (PR-10). Non-staff callers get 403 on vault file endpoints. PR-03 must check `is_verified_poster` on listing submit.

### ADR-007 — Listing photos public media + deferred trust fields (PR-03)
- Date: 2026-09
- Status: Accepted
- Context: PR-03 adds listing photos and listing CRUD; Trust deposit/advance/caretaker UX is PR-05; ID vault must stay private.
- Decision: Store listing photos under public `MEDIA_ROOT` / `MEDIA_URL` (default `backend/media/`, `/media/`). Never reuse `PRIVATE_MEDIA_ROOT` or verification storage for listing images. Defer `deposit`, `advance`, and `caretaker_*` listing fields to PR-05. Enforce listing submit only when `User.is_verified_poster` is true. Property types support system defaults (`is_system=True`) and poster-created custom types (`created_by`).
- Consequences: Local DEBUG serves `/media/`; production must map public media separately from the private vault (PR-10). Public listing list returns `published` only; drafts and pending stay private until admin approve.

### ADR-006 — JWT via SimpleJWT (PR-01; amended PR-9.20)
- Date: 2026-08; amended 2026-11
- Status: Accepted
- Context: ADR-001 chose JWT; Architecture §5 specifies ~15m access / ~7d refresh; PR-01 needs register/login/refresh/logout. PR-9.20 closes registration enumeration and privilege drift left open after the BFF move in ADR-010.
- Decision: Use `djangorestframework-simplejwt` with token blacklist. Access 15 minutes, refresh 7 days, rotate refresh on use and blacklist after rotation. Browser sessions are conveyed only through the same-origin Next BFF cookies in ADR-010 (no browser-readable JWTs). **Registration** (`POST /api/v1/auth/register/`) always returns the same generic `202 {detail}` for new and duplicate emails, never returns tokens or a user object, and never auto-logs the client in; the UI redirects to login. Password reset uses Django's token generator and increments `auth_version` so every outstanding access/refresh fails. Malformed, deeply nested, and oversized JWTs must produce controlled 4xx responses, never 500. Privilege invariant: `role=admin` if and only if `is_staff`; every `is_superuser` must be both.
- Consequences: Duplicate-email probes cannot distinguish existence from a successful signup. XSS cannot read a long-lived refresh token. Inconsistent admin/staff rows are rejected by manager, Admin, and database constraints.

### ADR-008 — Parent share link expiry and guardian copy (PR-07; amended PR-9.25)
- Date: 2026-09; amended 2026-11
- Status: Accepted
- Context: Parent/guardian share (ADR-003 / FR-SCT-09) uses an unguessable capability URL; long-lived tokens increase leak risk. Ticket recommended optional 14–30 day expiry. Re-audit NF-SEC-033/039/042 found free-form guardian notes and capability paths still eligible for access logs.
- Decision: Each share link expires **30 days** after create/rotate. Capability material is stored only as prefix + password hash (`share_token_prefix` / `share_token_hash`) with `share_created_at` / `share_expires_at`. `POST /api/v1/seeker/briefs/{id}/share/` creates or rotates (invalidates prior token). `DELETE` clears the token. `GET /api/v1/public/brief-share/{token}/` is AllowAny and returns 404 when missing, revoked, or expired; responses are `no-store`. Public payload omits private IDs, emails, and payment/commission internals; scout label is email local-part when assigned (no photo field in v1). **Guardian updates accept only a fixed enum code** (`search_started`, `homes_shortlisted`, `viewing_scheduled`, `viewing_completed`, `negotiation_in_progress`, `documentation_in_progress`, `search_completed`); the public payload returns **server-rendered fixed copy** derived from that code — never free text or caller parameters. Legacy free-text public notes are cleared from the share projection. Nginx must suppress access logging for both `/brief-share/<token>` and `/api/v1/public/brief-share/<token>`.
- Consequences: Tracker UI documents 30-day expiry; regenerate after revoke or expiry; treat share URLs as secrets. Guardian corpus cannot carry arbitrary names, phones, addresses, or payment instructions.

### ADR-009 — Scout-brief chat thread (PR-12; amended PR-9.25)
- Date: 2026-10; amended 2026-11
- Status: Accepted
- Context: Coordination after scout assignment used email outside the platform (Doc 07). Product wants an in-app thread so the client and assigned scout can reply without WhatsApp. Full messenger (seeker↔poster), voice notes (ADR-003), and voice calls remain deferred. Stack is Django REST + Gunicorn WSGI (no Channels/WebRTC in this ADR). Re-audit NF-SEC-036 required explicit chat resource bounds.
- Decision: **One chat thread per `ScoutBrief`**, created on first open after `assigned_scout` is set. Participants are only `brief.client` (seeker or student) and `brief.assigned_scout`. Message kinds: text (Unicode emoji in body), image, file, location (`lat`/`lng`/label), optional server-derived quote via `quote_source_type` / `quote_source_id` (ADR-013). Transport: JWT REST — `GET` with `after` cursor for polling, `POST` JSON or multipart. **Bounds:** body ≤ 2,000 characters; location label ≤ 120 characters; latitude ∈ [-90, 90] and longitude ∈ [-180, 180]; poll page size ≤ 100; ≤ 5,000 messages per brief; malformed `after` cursors return bounded **400**. Attachments use private storage with authenticated download (never public `/media/`). No thread and no POST while scout is unassigned. Guardian share tokens never access chat. Voice notes and live voice calls stay deferred.
- Consequences: PR-12 ships tracker/scout entry points and a chat page. Broader in-app messaging (agents/owners) stays post-v1. Deploy remains WSGI; add Channels only under a later ADR.

### ADR-010 — Same-origin BFF authentication and forwarding boundary (PR-9.3/9.4; amended PR-9.20)
- Date: 2026-10; amended 2026-11
- Status: Accepted
- Context: ADR-006 left access and refresh JWTs readable in browser storage. The Next catch-all proxy also forwarded browser-controlled headers and buffered unbounded bodies. The 2026-11-15 re-audit found PublicChrome logout cleared only in-memory state while HttpOnly cookies remained usable (NF-SEC-026).
- Decision: Next is the only browser-facing BFF. It stores access/refresh JWTs in host-only HttpOnly SameSite cookies, creates the upstream Authorization header itself, and never forwards browser Authorization, Cookie, Forwarded, or X-Forwarded-* headers. Unsafe authenticated BFF requests require same-origin validation plus a non-HttpOnly CSRF nonce — including cookie-bearing password-reset calls. Every visible logout control must call the BFF logout route (never `clearAuth` alone). Clients listen for `BroadcastChannel` auth events and revalidate `/auth/me/` on tab focus/visibility so peer tabs converge without a full reload. Django checks a per-user `auth_version` claim on access and refresh; password reset and logout (when a refresh is presented) increment it atomically so outstanding access/refresh tokens fail, and the presented refresh is also blacklisted. Privilege invariant (shared with ADR-006): `role=admin` iff `is_staff`; every superuser must be both — enforced in the user manager, Django Admin, and database constraints. Registration never sets BFF session cookies. The reverse proxy must overwrite the one trusted client-identity header and keep Next/Django ports private; this production wiring is verified by PR-10.
- Consequences: Browser JavaScript cannot read a long-lived refresh token and protected trees wait for `/me`. Public-header logout expires cookies and invalidates other devices for that account. Token/session revocation does not depend only on blacklist persistence. Frontend `role=admin` gates and backend `is_staff` gates describe the same accounts. SEC-04 owns route containment, bounded proxy requests, and shared quotas; SEC-05 owns actual Nginx/TLS/port enforcement.

### ADR-011 — Media handling and verification assurance (PR-9.7/9.13; amended PR-9.23)
- Date: 2026-10; amended 2026-11
- Status: Accepted
- Context: Uploaded identity documents, chat attachments, and listing images had only browser-declared MIME checks. Product copy called an ordinary submitted selfie a “live selfie,” although no capture challenge or replay prevention existed. Re-audit NF-SEC-011/012/015/048 found shallow PDF/OOXML checks, identifying storage keys in durable lifecycle rows, SERVED-before-open vault events, and unmetered stored-byte growth.
- Decision: Validate upload signatures, extensions, declared media types, image dimensions, and **parser readability** before durable storage. Verification accepts **JPEG, PNG, and parser-readable PDFs only** (reject encrypted, zero-page, malformed, oversized, and polyglot PDFs). Chat accepts **PDF, DOCX, XLSX, and text** only after bounded structural parsing; reject legacy OLE `.doc`/`.xls`, macros, external relationships, traversal entries, and decompression bombs. Server-generated paths use **random filenames without original names or user UUIDs**. Private files remain attachment-only, authorised, non-cacheable streams; vault access records **SERVED only after storage open succeeds**, otherwise distinct denied/failed outcomes. Lifecycle durable events store **HMAC key digests** (full keys only on active deletion/dead-letter work); successful deletion tasks are removed; unresolved dead letters alert at 30 days and redact after resolution; applied orphan inventories expire at 7 days and unresolved at 30 days. Stored-byte quotas default to **100 MiB verification/account**, **500 MiB listing media/poster**, **100 MiB chat/brief**, **250 MiB chat/account**. Public listing media remains orientation-safe normalized derivatives (ADR-012). Verification uses a **manual ID-and-submitted-photo comparison** in v1; **no liveness or live-capture claim** is made. Every reviewer decision records an attestation against that narrower checklist.
- Consequences: A browser file chooser alone is not represented as proof of liveness. Identifying media topology should not outlive justified active failure work. A future live-capture assurance level needs its own capture/challenge/replay/privacy ADR.

### ADR-012 — Listing-media quarantine and state-bound publication (PR-9.16; amended PR-9.22)
- Date: 2026-10; amended 2026-11
- Status: Accepted; supersedes ADR-007's public-original-media decision
- Context: Listing drafts stored uploader-supplied originals below `MEDIA_ROOT` and returned a direct URL before moderation. A “published only” listing query did not protect a separately guessed media URL. Report restore and poster restore also duplicated publication checks, leaving a revoke-then-restore gap (NF-SEC-030/043).
- Decision: New listing originals and their SEC-07-normalized derivatives live in `PRIVATE_MEDIA_ROOT` with generated names. Posters and staff retrieve a normalized preview only through an authorised, non-cacheable stream. **One locked `restore_listing_publication` / publish-media service** is the only path that can move an archived listing back to published — used by poster restore, report restore, and Admin-facing restore actions. Immediately before publication it rechecks poster verification and student eligibility. Admin approval copies the normalized derivative to a distinct approved-derivative field; the public image endpoint checks the listing is currently `published` and has that derivative on every request. Withdrawal, archive, rejection, and take-down clear the public-derivative reference. Nginx must **not** alias `/media/` from disk; public photos are released only through the state-checked application response. Legacy `ListingPhoto.image` rows are inventoried by a dry-run-first command; reviewed `--apply` normalizes valid images, quarantines malformed sources, and may `--clear-legacy` only after verification, queueing public-blob deletion through the lifecycle worker. Report enforcement remains an immutable actor/action/reason/outcome event.
- Consequences: Publication is an application state transition rather than a storage URL. Take-down → revoke → restore cannot republish blobs. PR-9.11/PR-9.23 continue to own broader retention and sensitive-media metadata rules.

### ADR-013 — Server-derived scout-chat quotes (PR-9.17)
- Date: 2026-10
- Status: Accepted; amends ADR-009
- Context: Stage-note reply links passed note text and an attributed sender through browser URL parameters, while chat accepted free-form `quote_body` and `quote_from`. A participant could therefore forge a quote that appeared to originate from another person.
- Decision: The chat write API accepts only `quote_source_type` (`chat_message` or `stage_log`) and `quote_source_id`. It resolves that source within the current participant-authorized brief, stores the typed relation, and derives actor, type, and content when serializing the message. Legacy free-form quote fields are neither accepted nor rendered; SEC-11 owns their retention/disposal. Deleting a referenced source leaves its quote relation unavailable and returns no historical body or actor snapshot. Stage-note reply links carry only a stage-log ID, never its content or attribution.
- Consequences: Cross-brief IDs fail closed without object-existence disclosure. Replies remain auditable as a relationship, but deletion/redaction does not resurrect sensitive text. Any future redaction model must preserve this unavailable projection rather than snapshotting quote content.

### ADR-014 — Verification-controlled listing publication (PR-9.8; amended PR-9.21)
- Date: 2026-10; amended 2026-11
- Status: Accepted
- Context: Verification decisions and listing moderation could race, pending verification was enforced only in application code, and a published listing used a stale badge even after a poster’s eligibility changed. Trust Policy §4.3 requires student-eligible listings to have a Student Verified poster or an explicit per-listing admin mark; that rule was not represented in code (NF-SEC-019).
- Decision: PostgreSQL permits at most one pending verification application per user. Approve, reject, and revoke lock the application/user, write one immutable decision event, and send notifications after commit. Listing submit, approval, archived restore, report restore, and cancel-edit restore all recheck the poster’s current verified state under a lock. **Student visibility** (`student` or `both`) additionally requires `poster.is_student_verified` **or** an active listing-level admin mark (`student_eligible_override` with reason, actor, timestamp) set through the moderation API — never by raw Admin field edits. Losing eligibility archives student-only listings, downgrades `both` → `general`, and records an immutable moderation event. Revoking the final approved verification clears the user flags and quarantines pending/published listings, revoking their public media projection. Public student browse additionally filters to currently eligible rows. Django Admin is review-only for trust-critical listing/user fields; decisions flow through services. A dry-run-first, named-actor reconciliation command reports and optionally repairs legacy flag/listing drift.
- Consequences: A reviewer cannot publish a listing after an eligibility revocation, ineligible student inventory cannot enter student browse, and raw Admin edits cannot create an unmoderated public state. Reconciliation does not delete media; SEC-11 retains ownership of blob disposal and backup/retention policy.

### ADR-015 — Link-only QEMU rehearsal tunnel and host-local operator file (PR-9.19)
- Date: 2026-11
- Status: Accepted
- Context: The disposable `nestfind-pr10-rehearsal` guest needs a temporary public URL for synthetic multi-device checks. An earlier candidate treated email-PIN as the default and prompted for the SSH passphrase and guest sudo password on every start, which blocked unattended agent runs.
- Decision: The normal `./deploy/qemu/staging.sh start` path opens a **link-only Cloudflare Quick Tunnel**. Anyone who obtains the generated URL can reach the synthetic guest. Email-PIN remains available only when `NESTFIND_ALLOWED_MAIL` is set deliberately. SSH passphrase and guest sudo password are read from a host-local file outside the repository (`~/.config/nestfind/qemu-operator.env`, mode 0600) through `deploy/qemu/operator-askpass.sh`. That file is never packaged into a release archive, committed, or printed in evidence. The preferred clean snapshot name is `clean-os-hardened-v2-ssh`; older clean snapshots are preserved. Real VPS proxy, TLS, firewall, and Access controls remain a PR-10 concern under ADR-010.
- Consequences: Rehearsal evidence must state that the tunnel is intentionally link-only. Operators must keep the generated URL out of git and PR bodies. Missing operator-file values fail closed without falling back to a prompt.

### ADR-016 — Viewing attendance and audited finance actions (PR-9.24)
- Date: 2026-11
- Status: Accepted
- Context: Stage entry into `viewings` was treated as fee eligibility, scouts could author “completed” without seeker confirmation, and admin finance used a combined PATCH that could set lease/commission/payment flags out of order (NF-SEC-031/032/037).
- Decision: A viewing is **scheduled** only with a published `listing_id` and `scheduled_for` while the brief is in the viewings stage. The scout records **attendance** with a ≥10-character evidence note; **completion** requires seeker confirmation, or a staff override after attendance with a ≥20-character immutable reason. The brief cannot leave viewings until at least one viewing is completed. **Fee eligibility** (`payment_allowed`) is derived from a completed viewing, never from stage name. Offline finance uses explicit audited actions only: quote service fee; mark/reverse service-fee payment; confirm/reverse lease; set commission amount; mark/reverse commission payment. Lease must be confirmed before a commission amount; amount must be positive before paid; commission payment must be cleared before lease reversal. Brief and viewing rows are locked during transitions; database constraints encode representable finance invariants. Scout reassignment cancels future scheduled viewings while completed records and original actors remain immutable.
- Consequences: Combined finance PATCH is retired. Admin, scout, and seeker UIs call the same named actions. Live M-Pesa STK remains blocked until estate-agent registration is resolved.
