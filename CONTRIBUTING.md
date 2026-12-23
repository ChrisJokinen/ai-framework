# Contributing

## Current contribution model

This repository is in an architecture-foundation phase.

Contributors should:
- preserve vendor-neutral boundaries around `.ai-spec`
- prefer package/module boundaries over new services
- document unresolved architectural choices instead of silently fixing them in code
- distinguish clearly between implemented, scaffolded, designed, proposed, and unknown capabilities
- avoid provider-specific assumptions unless a decision is explicitly recorded

## Change expectations

Before adding implementation code:
- identify the target domain boundary first
- update documentation and `.ai-spec` when the architecture meaningfully changes
- prefer deterministic processing for non-reasoning tasks
- keep local-first/private execution viable

When changing a schema, add valid and invalid cases in `tests/fixtures/` and list any
newly rejected records in `schemas/README.md`. When changing the checker, add a case to
`tests/fixtures/checker.cases.json`. Run the [tests](tests/README.md) before opening a pull
request.

## Out of scope for early phases

Do not add:
- features outside the shared framework boundary
- production infrastructure for all environments
- unnecessary microservices
- hard-coded AI provider dependencies
- fake tests for unimplemented behavior
