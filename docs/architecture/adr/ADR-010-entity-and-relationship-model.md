# ADR-010: Shared entity and relationship model

- Status: Direction
- Decision date: 2026-12-21

## Context

Projects need to link rules, requirements, code, tests, and evidence. Generic relationship
strings do not give those links a machine-readable meaning.

## Direction

- Stable IDs, independent of file paths.
- Typed, many-to-many relationships, with version and confidence metadata.
- Version-qualified references.
- Evidence and provenance on records.
- A small normative initial vocabulary, with explicitly namespaced project extensions.

## Alternatives

- Keep every project format project-specific.
- Define only generic document relationships, or continue with free-form link lists.
- Restrict relationships to a single linear chain.

## Consequences

- Existing schemas require compatible extensions.
- Relationship meanings need normative tests and compatibility fixtures.
- Project formats can remain while adopting a common interoperability model, and existing
  project `.ai-spec` links can be mapped to it.
- Coverage queries become possible.
- No graph database is required initially.

## Open questions

- What is the exact ID syntax, and what is the namespace scope for stable IDs?
- Which project extensions are allowed?
- What direction, cardinality, and target kinds does each relationship type have?
