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

### ADR-004 — Contact / pin gate (detail TBD at implement)
- Date: 2026-08
- Status: Proposed
- Context: UX review flagged approx pin until viewing + stricter contact gate vs login-only v1
- Decision: Implement in PR-05; document final rule in Trust policy before merge
- Consequences: PR-04 may ship login-gated contact interim; PR-05 tightens
