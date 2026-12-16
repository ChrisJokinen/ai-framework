# ADR-007: AI provider abstraction

- Status: Proposed
- Decision date: TBD

## Context

The product must support multiple AI providers and future local models.

## Decision to make

Define the abstraction boundary for provider capabilities, prompts/context assembly, tool use, and result normalization.

## Open questions

- Which provider features can be standardized safely?
- Which advanced capabilities need optional provider-specific extensions?
- How should local-model constraints be represented?
