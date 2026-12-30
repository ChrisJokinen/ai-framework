# System Overview

## Framework scope

This repository contains the shared foundation for:
- a vendor-neutral `.ai-spec` specification ecosystem
- reusable domain concepts, schemas, and capability boundaries
- future local-first tooling and generic integrations

Hosted collaboration and multi-tenant operations are maintained separately and are not required to use this framework.

## Conceptual flow

```text
Developer
  -> Discovery
  -> Investigation / Q&A
  -> .ai-spec
  -> SDD / BDD
  -> AI orchestration
  -> Code
  -> Semantic analysis
  -> Verification
  -> CI / PR gate
```

## Current implementation state

- **Present:** architecture and SDD documentation, provisional schemas, a checker for specification records and recorded results, documented package and integration boundaries
- **Proposed:** final `.ai-spec` standard, semantic change contract, local tooling and runtime
- **Designed:** semantic review, orchestration, drift workflows, and local-versus-hosted separation
- **Unknown:** final runtime stack, persistence model, auth model, execution topology

## Architectural stance

The architecture is intentionally modular without assuming that every conceptual capability must become its own service.
Package boundaries are the default; deployable services should be introduced only when required by scale, security, or operational isolation.

The framework documents logical boundaries without assuming each capability requires a separate
service. Package boundaries are the default; deployable services belong to downstream products when
scale, security, or operational isolation requires them.
