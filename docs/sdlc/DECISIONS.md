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

### ADR-004 — Contact / pin gate
- Date: 2026-08 (finalized 2026-09 in PR-05; amended 2026-09 — contact login-only)
- Status: Accepted (amended)
- Context: UX review flagged approx pin until viewing + stricter contact gate vs login-only v1. Product later reverted contact to login-only while keeping approximate pin until viewing.
- Decision: **Amended:** Anonymous list/detail never include poster/caretaker phones. `GET /api/v1/listings/{id}/contact/` requires authentication only (anon → **401**). Exact map coords for public serializers still unlock only when `Listing.viewing_scheduled_at` is set **or** requester is the listing poster **or** staff; until then public payloads return fuzzed lat/lng with `pin_precision: approximate` (or `none` if unset). Poster/admin serializers keep exact coords. Unlock flag remains settable by poster/admin; scout may set it later. Contact payload includes optional caretaker when present.
- Consequences: Any logged-in user can load contact. Exact public pin remains gated on viewing scheduled (or poster/staff).

### ADR-005 — Private ID vault + verification rules (PR-02)
- Date: 2026-08
- Status: Accepted
- Context: Trust §8 requires ID front/back, selfie, and approval letter never on public URLs; PR-02 ships VerificationApplication before listings exist.
- Decision: Store verification files under `PRIVATE_MEDIA_ROOT` (default `backend/private_media/`) via a custom `FileSystemStorage` that does not expose public URLs. Do not mount the private root on `MEDIA_URL` / Nginx. Staff review documents only through Django Admin (no signed URLs in PR-02). On approve: set `User.is_verified_poster=True`; set `is_student_verified=True` only if an approval letter is on that application. ID-only approval first is allowed; a later application with a letter (when already verified but not student-verified, and no pending app) upgrades the student flag on approve. At most one `pending` application per user; re-apply after `rejected`. Listing-submit gate (“only Verified Poster may submit listings”) is enforced in PR-03 when listing create/submit exists.
- Consequences: Local isolation + Admin access control now; encrypted volume / Nginx isolation land with deploy (PR-10). PR-03 must check `is_verified_poster` on listing submit.

### ADR-007 — Listing photos public media + deferred trust fields (PR-03)
- Date: 2026-09
- Status: Accepted
- Context: PR-03 adds listing photos and listing CRUD; Trust deposit/advance/caretaker UX is PR-05; ID vault must stay private.
- Decision: Store listing photos under public `MEDIA_ROOT` / `MEDIA_URL` (default `backend/media/`, `/media/`). Never reuse `PRIVATE_MEDIA_ROOT` or verification storage for listing images. Defer `deposit`, `advance`, and `caretaker_*` listing fields to PR-05. Enforce listing submit only when `User.is_verified_poster` is true. Property types support system defaults (`is_system=True`) and poster-created custom types (`created_by`).
- Consequences: Local DEBUG serves `/media/`; production must map public media separately from the private vault (PR-10). Public listing list returns `published` only; drafts and pending stay private until admin approve.

### ADR-006 — JWT via SimpleJWT (PR-01)
- Date: 2026-08
- Status: Accepted
- Context: ADR-001 chose JWT; Architecture §5 specifies ~15m access / ~7d refresh; PR-01 needs register/login/refresh/logout
- Decision: Use `djangorestframework-simplejwt` with token blacklist. Access 15 minutes, refresh 7 days, rotate refresh on use and blacklist after rotation. Frontend stores access + refresh in `localStorage` and sends `Authorization: Bearer`. Logout blacklists the refresh token. Password reset uses Django token generator + console email locally.
- Consequences: No NextAuth/BFF in v1; XSS can steal tokens — tighten with httpOnly cookies later if needed. Custom `accounts.User` must land before other apps that FK to User.

### ADR-008 — Parent share link expiry (PR-07)
- Date: 2026-09
- Status: Accepted
- Context: Parent/guardian share (ADR-003 / FR-SCT-09) uses an unguessable capability URL; long-lived tokens increase leak risk. Ticket recommended optional 14–30 day expiry.
- Decision: Each share link expires **30 days** after create/rotate. `ScoutBrief` stores `share_token`, `share_created_at`, `share_expires_at`. `POST /api/v1/seeker/briefs/{id}/share/` creates or rotates (invalidates prior token). `DELETE` clears the token. `GET /api/v1/public/brief-share/{token}/` is AllowAny and returns 404 when missing, revoked, or expired. Public payload omits private IDs, emails, and payment/commission internals; scout label is email local-part when assigned (no photo field in v1).
- Consequences: Tracker UI documents 30-day expiry; regenerate after revoke or expiry; treat share URLs as secrets.
