# ADR-009: One chat per housing search

**Status:** accepted, October 2026. Extended in November 2026.

## Context

Clients and scouts were arranging viewings by email, outside the app.

## Decision

- Each housing brief has one chat, opened once a scout is assigned. Only the client
  and the current scout can use it.
- Messages can hold text, an image, a file, or a location.
- The page asks for new messages at intervals over the normal API.
- Sizes and counts are limited, for example 2,000 characters per message and 5,000
  messages per chat.
- Attachments are private files, and images lose their hidden data, such as GPS
  position, before they are stored.
- **A new scout sees messages only from the day they were assigned.** The client
  always sees everything.

## Alternatives

WebSockets, for instant delivery. Postponed: they need a different server setup, and
asking at intervals is enough for arranging viewings.

## Consequences

Messages arrive with a short delay. Chat between seekers and landlords is not part
of the first version.
