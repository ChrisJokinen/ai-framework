# ADR-011: Specification versions, lifecycle, and approval

- Status: Direction
- Decision date: 2026-12-21

## Context

A framework release, a file format, a document, and a single requirement each change at their own
pace. Evidence and approvals are only meaningful when they name the exact version they apply to.

## Direction

- Separate versions for the framework release, the specification format, the specification
  document, and the individual requirement or rule.
- Stable logical identities, independent of versions.
- Draft, approved, superseded, deprecated, and withdrawn states.
- Immutable approved versions, with explicit approval events.
- Append-only history and typed supersession relationships.

## Alternatives

- Use one combined version.
- Rely on source-control revisions only.
- Keep mutable project documents, or add only a status field.

## Consequences

- References must identify the exact approved version.
- Evidence and verification must carry specification references.
- Format migrations require compatibility tooling or explicit guidance.
- Existing `.ai-spec` layouts require compatibility or migration.
- Each project must define approver authority.
- Agents may propose changes but cannot silently alter approved authority.

## Open questions

- Who can approve an authoritative specification, and how is that shown?
- Is a migration utility required for the first format revision?
