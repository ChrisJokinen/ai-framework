# ADR-005: Semantic change analysis

- Status: Proposed
- Decision date: TBD

## Context

The product needs a capability that determines the semantic consequences of a git change using repository context and specification context.

## Decision to make

Define the canonical inputs, normalized outputs, and workflow role of semantic change analysis.

## Open questions

- What is the minimum viable semantic change contract?
- Which impacts must be deterministic versus AI-assisted?
- How should uncertainty be surfaced to developers and CI systems?
