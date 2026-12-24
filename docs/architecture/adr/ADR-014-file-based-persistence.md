# ADR-014: File-based persistence

- Status: Direction
- Decision date: 2026-12-21

## Context

The framework must work locally and without a hosted service (RULE-003).

## Direction

- Canonical repository-local files.
- Derived indexes only where needed.
- Replaceable local or provider integrations.
- No graph database or hosted service until demonstrated requirements justify it.

## Alternatives

- Centralized database.
- Hosted graph service.

## Consequences

- Local-first operation remains viable.
- Conflict handling and index consistency become important.
- Shared records remain portable across downstream tools.

## Open questions

- What is the canonical local file layout and serialization?
- How are derived indexes reconciled with canonical records?
