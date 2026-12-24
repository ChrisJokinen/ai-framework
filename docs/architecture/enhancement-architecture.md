# Enhancement Architecture

## Status

This document proposes an architecture. Existing framework behavior and
provisional schemas remain in place until approved implementation changes
are made. The [architecture decisions](adr/README.md) record which directions have been chosen,
and the [backlog](enhancement-backlog.md) tracks what has been built.

## Design stance

Start with canonical, repository-local files and derived indexes. Keep the
model vendor-neutral, provider-independent, and usable without SaaS or
hosted graph infrastructure.

Extend the existing document envelope, knowledge-record evidence model, and
semantic-change contract instead of replacing them.

## Shared entity model

| Entity | Existing foundation | Proposed addition |
|---|---|---|
| Project | `.ai-spec` project examples | Stable project ID and format metadata |
| Domain | Documentation concept | Stable domain identity and ownership |
| Rule | OpenApprentice and envelope concepts | Typed rule entity with authority and version |
| Requirement | Feature acceptance criteria and SDD docs | Stable requirement ID and individual version |
| Specification | Document envelope and `.ai-spec` docs | Document identity, format version, lifecycle, and immutable versions |
| Decision | Knowledge-record and ADR concepts | Typed decision entity with affected requirements |
| Component | Package/source references | Normalized component identity and dependencies |
| Test | Existing test references | Stable test ID and requirement/criterion links |
| Change | Semantic change contract | Base/head revisions, intent, and affected components |
| Review | Human-review principle | Review identity, reviewer, scope, and result |
| Finding | Not currently formalized | Evidence-backed review finding |
| Disposition | Not currently formalized | Resolution, rationale, owner, and reassessment state |
| Evidence | Knowledge-record schema | Evidence provenance and digest fields |
| Verification | Verification package boundary | Verification contract and immutable execution attempt |

## Core identifiers

Every record should have a stable logical ID independent of its file path.
Versions should be qualification metadata, not replacements for logical IDs.

A reference should identify:

- Project scope.
- Entity kind.
- Logical ID.
- Entity or document version where applicable.
- Locator or relationship evidence where helpful.

The exact serialized syntax is an implementation decision.

## Relationship model

Relationships should be typed, many-to-many, version-aware, and
confidence-bearing.

The [relationship types](adr/ADR-016-relationship-types.md):

- `constrained_by`
- `depends_on`
- `derived_from`
- `satisfies`
- `implemented_by`
- `verified_by`
- `supported_by`
- `supersedes`
- `conflicts_with`

Each relationship should contain:

- Stable source and target IDs.
- Source and target versions.
- Relationship type.
- Confidence.
- Evidence or provenance.
- Creation event.
- Optional supersession reference.

## Provenance model

[ADR-017](adr/ADR-017-evidence-and-provenance.md) defines the evidence fields. Evidence should
record, where applicable:

- Source and locator.
- Collector or tool.
- Collection method.
- Surface: specification, code, test, runtime, human, or external.
- Revision or document version.
- Timestamp.
- Measured or inferred basis.
- Claim type.
- Confidence.
- Evidence digest or immutable artifact reference.

Corrections should create a new record that supersedes the old record. A
current-state query should derive from history under explicit rules.

## Persistence

Canonical records may be stored in repository-local files. Derived indexes
may accelerate queries but must not replace canonical history.

Potential file categories:

- Specifications.
- Requirements and rules.
- Relationships.
- Evidence.
- Verification contracts and attempts.
- Reviews, findings, and dispositions.
- Decisions.
- Change records.

No graph database or hosted service is required initially.

## Specification lifecycle

Keep these versions separate:

1. Framework release version.
2. Specification format version.
3. Checker configuration format version.
4. Individual record version, such as a requirement or rule.

Use these lifecycle states:

- Draft.
- Approved.
- Superseded.
- Deprecated.
- Withdrawn.

Approved versions should be immutable. Revisions should:

1. Create a new version of the record, or a new record linked to the old one with `supersedes`.
2. Record the approval and the version it covers.
3. Leave earlier versions in source control.
4. Preserve historical intent and evidence.
5. Identify affected implementation and verification.

Agents may propose authority changes but must not apply them silently.
[ADR-019](adr/ADR-019-record-versions-and-approval.md) has the details.

## Verification architecture

### Verification contract

A contract should define:

- Requirement or acceptance criterion.
- Verification method.
- Applicable source and specification revisions.
- Preconditions.
- Required evidence.
- Pass, fail, blocked, and inconclusive behavior.
- Human interpretation of requirement compliance.

### Verification execution record

Each attempt should record:

- Contract reference.
- Source revision.
- Specification revision.
- Actor.
- Command or verifier identity.
- Tool and relevant environment versions.
- Timestamp.
- Result state.
- Evidence references or immutable output.
- Reproduction instructions.
- Coverage limitations.

Execution records should append instead of overwrite. A derived current status
must explain which attempt it selected.

### Execution versus compliance

Execution success and requirement compliance are separate:

- A test process can pass without covering the complete criterion.
- A test can pass against an invalid fixture.
- A criterion can be satisfied for one source path but not a covered variant.
- A skipped or errored check is not passing evidence.

## Adversarial review lifecycle

```text
Implementation revision
  -> Independent review context
  -> Challenge against approved specifications
  -> Record findings
  -> Disposition findings
  -> Apply corrections
  -> Reassess findings
  -> Human approval
```

### Review

A review should reference:

- Implementation revision.
- Approved specification revisions.
- Reviewer identity and independence basis.
- Scope and surfaces searched.
- Findings.
- Approval status.

### Finding

A finding should contain:

- Requirement or component reference.
- Evidence.
- Severity.
- Confidence.
- Reproduction or analysis.
- Affected surface.
- Correction status.

### Disposition

A disposition should contain:

- Finding reference.
- Disposition type.
- Rationale.
- Owner or approver.
- Required correction.
- Reassessment reference.

The implementing agent must not approve its own work. Reviewers must not
silently modify authoritative specifications.

## Change impact architecture

### Structural impact

Deterministic analysis should identify:

- Changed files.
- Changed symbols.
- Module dependencies.
- Call relationships.
- Interface dependencies.
- Data dependencies.

Structural analysis requires repository and language-specific analyzers
normalized to language-neutral component records.

### Specification impact

Specification impact should derive from:

- Structural affected components.
- Typed trace relationships.
- Approved requirements.
- Business rules.
- Architecture decisions.
- Contract dependencies.
- Semantic reasoning.

Semantic conclusions should include confidence and provenance.

### Verification impact

Verification impact should derive from:

- Tests linked to affected requirements.
- Tests covering affected components.
- Existing verification attempts.
- Invalidated evidence.
- New verification obligations.
- Potential regression areas.

An impact result should distinguish known, inferred, uncertain, and unknown
coverage. No-result must include the searched surfaces and coverage limits.

## Integration boundaries

- Domain: entities and relationships.
- `.ai-spec`: parsing and compatibility.
- Investigation: evidence acquisition.
- Verification: contracts and execution records.
- Semantic: impact assessment.
- Orchestration: lifecycle and gates.
- Integrations: source control and CI adapters.
- AI providers: optional provider context and result normalization.

Source-control systems and hosted services should not own the shared model.
