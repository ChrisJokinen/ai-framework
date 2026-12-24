# ADR-005: Semantic change analysis

- Status: Direction
- Decision date: 2026-12-21

## Context

The product needs a capability that determines the semantic consequences of a git change using repository context and specification context.

## Direction

Keep three kinds of impact distinct:

- Structural impact, from repository analysis.
- Specification impact, from trace relationships plus semantic reasoning.
- Verification impact, from affected criteria, tests, evidence, and regression areas.

Coverage and uncertainty are explicit in each.

## Alternatives

- Return one unqualified semantic-impact summary.
- Infer all impact from AI reasoning.

## Consequences

- The semantic change contract cannot be the complete impact implementation.
- Analyzer limitations must be visible.
- "No detected impact" is never proof of no impact. See
  [ADR-012](ADR-012-verification-evidence-and-coverage.md).

## Still to decide

The canonical inputs, normalized outputs, and workflow role of semantic change analysis.

## Open questions

- What is the minimum viable semantic change contract?
- Which impacts must be deterministic versus AI-assisted?
- How should uncertainty be surfaced to developers and CI systems?
- Which language is analyzed first, and which constructs are covered?
- How is partial impact-analysis coverage represented?
