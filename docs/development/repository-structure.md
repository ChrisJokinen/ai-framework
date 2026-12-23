# Repository Structure

## Structural choice

This repository uses a tooling-light monorepo layout rather than committing to a framework-specific runtime or package manager.

This keeps the shared foundation independent of any hosted product while allowing future local tooling, multiple AI providers, and multi-language repository analysis.

## Boundary rules

- `packages/` holds reusable domain and capability boundaries.
- `schemas/` holds provisional machine-readable contracts decoupled from any single implementation.
- `integrations/` holds source-control and CI boundaries that should not leak into domain definitions.
- `.ai-spec/` holds the rules this repository applies to itself.
- `examples/` holds sample checker configurations.
- `tests/` holds contract tests for the schemas and behavior tests for the checker.
- `pyproject.toml` packages `ai-spec-check` only. Python was chosen for that tool, not as a framework runtime; see [ADR-009](../architecture/adr/ADR-009-checker-language-and-configuration.md).
- `docs/` records the architecture, specification, and SDD model.
- Hosted application and multi-tenant implementation details belong in the separate SaaS repository.

## Why no framework bootstrap yet

Choosing a full runtime stack before the core contracts and boundaries are settled would prematurely constrain the system.
