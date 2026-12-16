# ADR-008: Open-source vs commercial boundary

- Status: Accepted
- Decision date: 2026-12-16

## Context

The framework and the hosted SaaS product have different distribution and operational requirements. The shared foundation must remain useful without the hosted product or access to its internals.

## Decision

- This repository contains the vendor-neutral specification material, schemas, shared domain and capability boundaries, and generic integration contracts intended for open-source use.
- The hosted SaaS application and its multi-tenant operations remain in the separate private repository.
- The SaaS may depend on versioned framework releases; the framework must not depend on SaaS-specific APIs, storage models, or deployment infrastructure.

## Consequences

- The framework remains independently usable and licensed under Apache-2.0.
- Shared concepts and contracts are developed here before SaaS-specific implementations depend on them.
- Changes to public contracts should be versioned and documented for downstream consumers.
