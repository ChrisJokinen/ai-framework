# Architecture Audit: Proposed Enhancements

> **Snapshot from 2026-12-21.** Some gaps listed here have since been closed. For current progress,
> see the [backlog](enhancement-backlog.md) and [architecture decisions](adr/README.md).

## Purpose

This document audits the AI Framework against five proposed improvements:

1. Verification foundation and evidence management.
2. Independent adversarial code review.
3. Requirements traceability.
4. Change impact analysis.
5. Specification evolution and version management.

This is an assessment of the repository, not a statement that documented or
provisional capabilities are implemented.

## Repository inventory

| Area | Existing files | Purpose | Implementation status | Observations |
|---|---|---|---|---|
| Project identity and principles | `README.md`, `CONTRIBUTING.md`, `SECURITY.md` | Describe the local-first, vendor-neutral framework | Implemented as documented policy | The README states that runtime, repository analysis, and semantic reasoning are not yet implemented. |
| Architecture boundaries | `docs/architecture/system-overview.md`, `domain-boundaries.md`, `local-vs-saas.md`, `multi-language-analysis.md` | Define framework scope and package direction | Architecturally defined | No deployable implementation is present in this repository. |
| Architecture decisions | `docs/architecture/adr/ADR-001-ai-spec-vendor-neutral.md` through `ADR-007-ai-provider-abstraction.md`; `ADR-008-open-source-vs-commercial-boundary.md` | Record decisions and unresolved questions | Most are proposed; ADR-008 is accepted | Documentation does not make proposed ADR decisions operational. |
| `.ai-spec` guidance | `docs/ai-spec/overview.md`, `principles.md`, `getting-started.md`, `evolution.md` | Explain intent, evidence, uncertainty, adoption, and evolution | Partially defined | The final standard and layout are explicitly provisional and project-local formats remain allowed. |
| SDD lifecycle | `docs/sdd/overview.md`, `lifecycle.md`, `bdd.md`, `semantic-governance.md` | Define specification-first development and governance | Architecturally defined | No workflow engine or semantic governance implementation exists. |
| Document envelope | `schemas/ai-spec/document-envelope.schema.json` | Define a common artifact shape | Provisional schema | Relationships are generic strings; payloads are intentionally unvalidated. |
| Knowledge and evidence | `schemas/domain/knowledge-record.schema.json` | Define confidence, validity, evidence, provenance, and supersession | Provisional schema | Evidence includes source, surface, basis, locator, and revision. It is not a verification execution model. |
| Semantic change contract | `schemas/semantic/change-contract.schema.json` | Describe semantic impact fields and confidence | Provisional schema | It is an output shape, not an implemented analyzer. |
| Package boundaries | `packages/*/README.md` | Identify domain, `.ai-spec`, verification, investigation, orchestration, semantic, provider, and integration boundaries | Scaffolded | Each package README describes responsibilities but not implementations or executable interfaces. |
| Source-control integrations | `integrations/github/README.md`, `integrations/gitlab/README.md` | Reserve adapter boundaries | Not implemented | Both README files state that implementation is not present. |
| Tests | `tests/README.md` and empty test directories | Describe planned test organization | Missing executable framework suite | `tests/README.md` explicitly says no executable test suite exists yet. |
| Agent instructions | No repository-level framework agent instructions | Would define framework agent behavior | Missing | Vendor neutrality is documented but no framework agent instruction file exists. |
| Release compatibility | `docs/architecture/adr/ADR-008-open-source-vs-commercial-boundary.md` | Keep framework contracts independent from SaaS | Partially defined | The framework calls for versioned public contracts, but no implementation or release package metadata exists in this repository. |
| OpenApprentice compatibility | External reference repository; linked by `docs/ai-spec/getting-started.md` | Provide a real `.ai-spec` reference implementation | External and partially compatible | OpenApprentice has project-owned rules, features, evidence, traceability, validation, and verification, but this repository does not implement or consume it. |

## Five-improvement audit

### 1. Verification foundation

The framework has evidence concepts and fail-closed guidance. The knowledge
record schema requires evidence tied to a revision for known claims and
distinguishes measured evidence from inference. ADR-006 also specifies that
failed, skipped, or unloadable checks are missing readings.

Missing:

- A formal verification contract.
- A verification criterion-to-method relationship.
- Immutable execution records.
- Pass, fail, blocked, skipped, errored, and inconclusive result definitions.
- A separate requirement-compliance verdict.
- Command, tool, environment, output, and reproduction metadata.
- A specification-version reference for every attempt.
- Historical verification and invalidation rules.

Passing a test is evidence that a test process passed; it is not proof that
the requirement is semantically satisfied.

### 2. Independent adversarial review

Existing guidance recommends human review and separation of verification from
implementation where possible. The orchestration and semantic-governance
documentation describe a review stage.

Missing:

- Independent reviewer context.
- Enforced implementer/reviewer separation.
- Access requirements for approved specifications.
- Structured review and review-finding entities.
- Severity and confidence fields.
- Evidence requirements.
- Finding dispositions.
- Reassessment after corrections.
- Human escalation and approval.
- Reviewer conflict-of-interest controls.
- Protection against silent specification modification.

### 3. Requirements traceability

The document envelope has a generic relationships array, and the `.ai-spec`
examples recommend stable IDs and feature/rule/code/test links. OpenApprentice
demonstrates that a project-specific matrix can be useful.

Missing:

- Normative typed relationship definitions.
- Version-qualified targets.
- Requirement-to-component links.
- Requirement-to-test and requirement-to-evidence links.
- Review/finding links to requirements.
- Machine-readable coverage queries.
- A direct definition of which backfilled or inferred links are trustworthy.

Many-to-many relationships are permitted by the concepts but not defined by
the current schemas.

### 4. Change impact analysis

The semantic change contract includes affected features, services, business
rules, architecture, security, blast radius, verification, and confidence.
The architecture also distinguishes structural normalization from language-
neutral semantic analysis.

Missing:

- Changed-file and changed-symbol analysis.
- Module, call, interface, and data dependency analysis.
- Semantic mapping from changed components to approved requirements.
- Verification invalidation and re-verification planning.
- Coverage and uncertainty reporting for impact searches.
- An executable semantic change engine.

Structural dependency analysis and semantic reasoning must remain separate.
An empty impact result must be reported as unknown or unchecked where coverage
is incomplete.

### 5. Specification evolution

Existing guidance uses stable rule IDs, document locators, knowledge-record
validity, supersession, and approval guidance.

Missing:

- Stable specification identifiers.
- Specification format version.
- Specification document version.
- Individual requirement version.
- Draft, approved, superseded, deprecated, and withdrawn states.
- Immutable approved versions.
- Approval event history.
- Compatibility and migration conventions.
- Machine-readable change impact assessment.
- Protection against silent agent changes to approved requirements.

## Cross-cutting findings

1. **Documentation is more mature than implementation.** The repository
   accurately describes itself as a foundation and does not contain a runtime.
2. **Evidence is the strongest reusable foundation.** It can be extended
   with verification and review entities instead of duplicated.
3. **Typed relationships are the first infrastructure gap.** Generic
   relationship strings do not establish machine-readable semantics.
4. **A file-based shared model is sufficient initially.** No graph database or
   hosted service is demonstrated as necessary.
5. **Framework release versions and specification versions are separate.**
   Public package compatibility is not the same as document or requirement
   versioning.
6. **OpenApprentice compatibility requires mapping, not cloning.** Existing
   project-owned conventions should remain readable and interoperable.

## Architectural risks

- Documentation may be mistaken for implemented behavior.
- Ambiguous relationship types may create false traceability.
- Passing tests may be interpreted as semantic requirement compliance.
- Absence of detected impact may be interpreted as proof of no impact.
- An approved specification revision may invalidate historical evidence.
- Project-specific `.ai-spec` formats may diverge without compatibility rules.
- A central graph or service could introduce infrastructure before requirements
  justify it.

## Unresolved questions

- What is the canonical local persistence layout?
- How are file-based indexes reconciled with canonical records?
- What namespace scope is used for stable IDs?
- Who can approve an authoritative specification?
- What evidence is required for each verification method?
- What makes a reviewer independent?
- How are subjects matched across specification and implementation?
- How is partial impact-analysis coverage represented?
