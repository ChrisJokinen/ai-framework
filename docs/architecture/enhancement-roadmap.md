# Enhancement Implementation Roadmap

## Status

This roadmap is a proposed sequence. The architectural decisions are approved
for planning; no implementation commitment is implied.

## Work items

| ID | Work item | Priority | Existing capability | Required change | Dependencies |
|---|---|---:|---|---|---|
| AF-01 | Core entity and relationship model | P0 | Generic envelope and knowledge relationships | Add typed entities, references, relationships, provenance, and confidence | None |
| AF-02 | Specification identity and versioning | P0 | Stable-ID guidance | Separate format, document, and requirement versions | AF-01 |
| AF-03 | Specification lifecycle and approval | P0 | Human approval guidance and supersession concepts | Add lifecycle states, immutable snapshots, approval events | AF-02 |
| AF-04 | Verification contract and evidence model | P0 | Evidence schema and verification package boundary | Add contracts, criterion methods, provenance, and result states | AF-01, AF-02 |
| AF-05 | Verification execution records | P1 | Commands and results described in guidance | Add append-only attempts with source/spec versions and evidence | AF-04 |
| AF-06 | Independent review protocol | P1 | Human review guidance and orchestration boundary | Add roles, independent context, reassessment, and human escalation | AF-01, AF-02, AF-04 |
| AF-07 | Structured findings and disposition | P1 | No formal framework entity | Add findings, severity, confidence, evidence, disposition, and history | AF-06 |
| AF-08 | Requirement implementation traceability | P1 | Generic relationships and OpenApprentice matrix examples | Add implementation and test links | AF-01, AF-02, AF-03 |
| AF-09 | Verification coverage analysis | P1 | Verification obligation boundary | Query requirement/test/evidence coverage and report gaps | AF-04, AF-05, AF-08 |
| AF-10 | Structural change impact | P2 | Semantic package boundary and language-neutral analysis | Add changed symbols/files and structural dependency analysis | AF-01 |
| AF-11 | Specification impact analysis | P2 | Semantic contract and drift model | Traverse trace relationships and identify affected rules, requirements, and decisions | AF-08 |
| AF-12 | Verification impact analysis | P2 | Verification obligations and evidence invalidation concepts | Identify stale evidence, affected tests, and re-verification obligations | AF-09, AF-10, AF-11 |

## Recommended phases

### Phase 1: Core model

Required:

- Entity and stable-ID schemas.
- Typed relationship vocabulary.
- Provenance and confidence fields.
- Version-qualified references.
- File persistence conventions.
- Backward-compatible extensions to existing schemas.

Testing:

- Contract and schema tests.
- Stable-ID uniqueness.
- Relationship integrity.
- Evidence provenance.
- Existing-format compatibility fixtures.

Acceptance criteria:

- Existing project records can be read.
- Relationships have defined semantics.
- Canonical records can be traced to source revisions.

### Phase 2: Specification governance

Required:

- Separate format, document, and requirement versions.
- Lifecycle and approval events.
- Immutable approved snapshots.
- Supersession and deprecation behavior.
- Compatibility and migration guidance.

Testing:

- Revision immutability.
- Approval enforcement.
- Supersession chains.
- Format compatibility.
- Old and new `.ai-spec` fixture loading.

Acceptance criteria:

- Approved versions can be referenced exactly.
- Revision history remains auditable.
- Agents cannot silently change approved authority.

### Phase 3: Verification

Required:

- Verification contracts.
- Execution records.
- Provenance extensions.
- Execution-result and compliance-result separation.
- Evidence invalidation rules.

Testing:

- Pass, fail, blocked, inconclusive, skipped, and errored states.
- Repeated attempts.
- Stale evidence.
- Missing environment and tool metadata.
- Reproduction metadata.

Acceptance criteria:

- Every criterion can map to a contract and result.
- Skipped or errored checks cannot count as passes.
- Test success does not imply requirement compliance.

### Phase 4: Independent review

Required:

- Review and reviewer records.
- Independent-context rules.
- Implementer self-approval prevention.
- Structured findings and dispositions.
- Reassessment and human escalation.

Testing:

- Reviewer independence.
- Finding lifecycle.
- Reassessment after corrections.
- Human approval.
- Specification authority protection.

Acceptance criteria:

- A deliberately defective implementation produces evidence-backed findings.
- Findings have owners and dispositions.
- Reviewers cannot silently edit specifications.

### Phase 5: Traceability and coverage

Required:

- Requirement, component, test, evidence, review, and finding relationships.
- Coverage indexes or query interfaces.
- Known, inferred, uncertain, and unknown coverage reporting.

Testing:

- Many-to-many traceability.
- Implemented requirement queries.
- Tested requirement queries.
- Verified requirement queries.
- Missing business-rule test detection.
- Changed requirements without implementation detection.
- Findings affecting approved requirements.

Acceptance criteria:

- The architecture answers questions for implementation, test, verification,
  missing business-rule tests, untraced code changes, and findings affecting
  approved requirements.
- Missing coverage is explicit.
- Inferred and direct links are distinguishable.

### Phase 6: Change impact

Required:

- Base/head change input.
- Normalized component model.
- Structural repository analyzers.
- Specification traversal.
- Verification invalidation and re-verification planning.

Testing:

- Learning module addition.
- Competency evaluation change.
- Progression rule change.
- Deliberately defective implementation.
- Existing requirement revision.
- Shared component modification.
- Missing analyzer coverage.

Acceptance criteria:

- Structural, specification, and verification impacts are separate.
- Coverage limitations are visible.
- Verification obligations are derived from approved requirements.
- No-result is not treated as proof of no impact.

## OpenApprentice validation scenarios

| Scenario | Required result |
|---|---|
| Add a learning module | Link approved feature/rule requirements to module components, tests, evidence, and review |
| Change competency evaluation | Trace independent evidence, assisted evidence, and deterministic verification without conflating them with mastery |
| Modify progression rules | Identify affected progression components, tests, verification evidence, and findings |
| Introduce defective implementation | Independent review finds defects and preserves original findings until reassessed |
| Revise an existing requirement | Preserve the old approved version and expose affected components, tests, evidence, and findings |
| Change a shared component | Report structural consumers and semantic/verification impact across all affected features |

OpenApprentice compatibility work should preserve existing feature IDs, rule
IDs, YAML layouts, and validator behavior where practical. New framework
fields should be additions or explicit mapped extensions rather than silent
replacement.

## Package and interface changes

- `packages/domain`: entity, relationship, provenance, and lifecycle types.
- `packages/ai-spec`: format parsing, validation, compatibility, and migration.
- `packages/verification`: contracts and execution records.
- `packages/investigation`: evidence collection and uncertainty.
- `packages/orchestration`: lifecycle, role separation, gates, and review handoff.
- `packages/semantic`: structural/specification/verification impact outputs.
- `integrations`: source-control and CI adapters.
- `schemas`: versioned contract additions and migration fixtures.
- `tests`: unit, contract, integration, and fixture coverage.

## Primary risks

- Schema overreach before real adoption.
- Ambiguous relationship semantics.
- Test automation fabricating semantic compliance.
- Snapshot inconsistency.
- Implemented but insufficient analyzer coverage.
- Reviewer context that is not genuinely independent.
- Complexity added before file-based persistence proves inadequate.
