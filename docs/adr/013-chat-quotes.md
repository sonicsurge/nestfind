# ADR-013: Quotes in chat come from the server

**Status:** accepted, October 2026. Extends [ADR-009](009-scout-chat.md).

## Context

When someone replied to a message, the browser sent the quoted text and the name of
its author. A user could change both, and make it look as if the other person had
written something they never wrote.

## Decision

A reply sends only the ID of the quoted message or note. The server checks that it
belongs to the same search and fills in the text and the author itself.

## Consequences

If the original is deleted, the quote shows as unavailable. The old text does not
come back.
