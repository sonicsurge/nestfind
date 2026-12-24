# ADR-002: Small changes, each reviewed and merged by a person

**Status:** accepted, August 2026

## Context

AI tools write most of the code in this project. They work fast, and a large change
is hard to review honestly.

## Decision

- Each change starts as a written ticket with its scope and acceptance checks.
- One ticket becomes one branch and one pull request.
- A change needs tests and updated docs before it counts as done.
- **Only the project owner merges.** No tool may merge its own work.

## Consequences

- Progress is slower than letting a tool write whole features at once.
- The history shows why each change was made.
- [How I built this](../how-i-built-this.md) describes how this worked in practice.
