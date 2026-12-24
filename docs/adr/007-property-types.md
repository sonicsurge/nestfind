# ADR-007: Landlords can suggest property types, and staff approve them

**Status:** accepted, September 2026. The part about public photo storage was
replaced by [ADR-012](012-photo-publication.md). Moderation was added in November
2026.

## Context

Kenyan rentals use names that a fixed list would miss. The first version let any
landlord add a type, and it appeared to everyone at once, without review.

## Decision

- The app ships with common types, such as Bedsitter and Studio.
- A landlord can suggest a name. Until staff approve it, only that landlord sees it.
- Suggestions go through the same text scan as listings. Names that differ only in
  capitals or spaces count as the same name.
- An account can have three waiting suggestions at most.
- A listing cannot be approved while its type is still waiting.

## Alternatives

Only staff create types. Rejected, because landlords know the local names best.

## Consequences

Staff have one more queue to check.
