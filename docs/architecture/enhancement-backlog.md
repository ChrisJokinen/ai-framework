# Architecture Enhancement Implementation Backlog

## Status and scope

This backlog decomposes the approved enhancement architecture into
implementation-sized work items. It is planning guidance, not authorization
to begin engineering. Each item must be refined against the repository and
compatibility fixtures before implementation.

The initial delivery remains vendor-neutral, local-first, file-based, and
backward-compatible. Do not introduce a graph database, hosted service, or
provider-specific contract without a demonstrated requirement and a separate
decision.

## Delivery rules

- Implement one vertical slice at a time; each slice includes schema, behavior,
  tests, documentation, and migration impact.
- Preserve existing project-local `.ai-spec` files and stable identifiers.
- Treat unknown or incomplete coverage as unknown, never as a clean result.
- Do not infer requirement compliance from successful test execution alone.
- Do not let an implementing agent approve its own work or silently change an
  approved specification.
- Keep canonical records authoritative; derived indexes must be rebuildable.
- Keep each accepted architectural decision distinct from unresolved
  implementation details and policy choices.

## Work breakdown

### Phase 0: Compatibility baseline

#### AF-B00 — Establish representative compatibility fixtures

**Priority:** P0
**Dependencies:** None

Capture minimal, reviewed fixtures representing:

- The current Framework provisional envelope and knowledge record.
- A project-local `.ai-spec` with stable rule and feature IDs.
- A feature-to-rule-to-code-to-test traceability row.
- A verification report with passed and skipped checks.
- A specification source locator and its source revision.

**Acceptance criteria:**

- Fixtures document provenance, ownership, and source format.
- Existing project-specific layouts remain distinguishable from a future
  Framework canonical format.
- Tests can identify unmappable fields without dropping or silently rewriting
  them.

**Validation:** Fixture review and baseline schema/validator checks. Do not
claim runtime compatibility based on static fixtures alone.

### Phase 1: Core model

#### AF-B01 — Define entity identity and reference rules

**Priority:** P0
**Dependencies:** AF-B00

Specify project-scoped identity, entity kind, stable logical ID, and optional
version reference. Define how source paths and locators differ from entity
identity.

**Acceptance criteria:**

- ID uniqueness scope is explicit.
- Moving a document does not change its logical identity.
- A reference can identify an exact approved requirement version.
- Invalid, ambiguous, and dangling references have defined diagnostics.

#### AF-B02 — Define the initial typed relationship vocabulary

**Priority:** P0
**Dependencies:** AF-B01

Specify direction, cardinality, target kinds, and validation rules for
`derived_from`, `constrains`, `satisfies`, `implemented_by`, `verified_by`,
`supported_by`, `supersedes`, `conflicts_with`, `affected_by`, and
`disposition_of`.

**Acceptance criteria:**

- Relationships support many-to-many links.
- Unsupported relationship names are rejected or explicitly namespaced as
  extensions.
- Relationship source and target versions are preserved.
- Confidence and provenance are machine-readable.

#### AF-B03 — Define provenance and evidence references

**Priority:** P0
**Dependencies:** AF-B01

Extend the existing knowledge-record evidence concepts for reusable
provenance, collection method, revision, timestamp, confidence, and optional
content digest or immutable artifact reference.

**Acceptance criteria:**

- Measured and inferred claims remain distinct.
- Every evidence locator identifies a revision or is explicitly unversioned.
- A correction creates a superseding record rather than replacing history.
- Sensitive command output and credentials are not copied into records.

#### AF-B04 — Establish canonical file persistence and derived indexes

**Priority:** P0
**Dependencies:** AF-B01, AF-B02, AF-B03

Specify the repository-local canonical file layout and rules for rebuilding
derived indexes. Define how duplicate IDs, concurrent edits, and stale indexes
are surfaced.

**Acceptance criteria:**

- Canonical files are sufficient to reconstruct every index.
- Index failure does not alter canonical records.
- Local operation requires no hosted service.
- A documented round-trip preserves unknown extension fields where allowed.

#### AF-B05 — Version existing schemas and test compatibility

**Priority:** P0
**Dependencies:** AF-B00, AF-B01, AF-B02, AF-B03

Add an explicit versioning and compatibility policy for the provisional
envelope, knowledge record, and semantic change contract before evolving
their shapes.

**Acceptance criteria:**

- Schema identity and version are explicit.
- Old fixtures either validate under their original version or migrate through
  a documented transformation.
- Breaking changes are detectable and produce actionable migration errors.
- Contract tests cover valid, invalid, legacy, and extension records.

### Phase 2: Specification identity and governance

#### AF-B06 — Define format, document, and requirement version axes

**Priority:** P0
**Dependencies:** AF-B01, AF-B05

Document the distinct meanings and serialization of framework release,
specification format, specification document, and individual requirement
versions.

**Acceptance criteria:**

- Each version axis has an independent purpose and compatibility rule.
- Requirement identity remains stable as its version changes.
- References and evidence can name the exact applicable version.

#### AF-B07 — Define lifecycle and approval event records

**Priority:** P0
**Dependencies:** AF-B02, AF-B03, AF-B06

Specify draft, approved, superseded, deprecated, and withdrawn states;
approval events; and supersession chains.

**Acceptance criteria:**

- Approved versions are immutable.
- Approval actor, time, scope, and rationale are recorded.
- Revisions preserve the previous approved version.
- Agents can propose changes but cannot silently approve them.
- Withdrawn and deprecated records include a reason and applicable scope.

#### AF-B08 — Define migration and compatibility behavior

**Priority:** P0
**Dependencies:** AF-B05, AF-B06, AF-B07

Define version negotiation, migration reporting, unknown-field handling, and
compatibility mapping for existing project formats.

**Acceptance criteria:**

- OpenApprentice-style records remain readable without replacing their
  project-owned IDs or status vocabulary.
- Lossy migration is reported and never performed silently.
- Round-trip tests cover legacy records and their extensions.

### Phase 3: Verification foundation

#### AF-B09 — Define verification contracts

**Priority:** P0
**Dependencies:** AF-B02, AF-B03, AF-B06, AF-B07

Specify criterion, method, preconditions, required evidence, source/spec
version, and the difference between execution result and compliance judgment.

**Acceptance criteria:**

- Criteria have stable IDs and can be linked many-to-many to tests and rules.
- Verification methods are explicit and project-extensible.
- Pass, fail, blocked, inconclusive, skipped, and errored are defined execution
  states.
- Missing or unknown evidence is coverage information, not a result-state
  substitution.
- Successful test execution alone cannot establish requirement compliance.

#### AF-B10 — Define immutable execution records

**Priority:** P1
**Dependencies:** AF-B03, AF-B09

Specify append-only verification attempts, environment/tool identity, output
references, timestamps, actors, and reproducibility information.

**Acceptance criteria:**

- Every attempt references the exact contract, source revision, and approved
  specification version.
- A later attempt does not overwrite or erase earlier results.
- Skipped, errored, and blocked attempts are never counted as passing.
- Sensitive outputs can be redacted while retaining an explicit evidence gap.

#### AF-B11 — Define evidence freshness and invalidation

**Priority:** P1
**Dependencies:** AF-B03, AF-B06, AF-B10

Specify how source changes, specification revisions, tool changes, and
environment changes affect evidence validity.

**Acceptance criteria:**

- Validity is derived from recorded inputs and explicit invalidation rules.
- Invalidated evidence remains historically available.
- The system reports stale or unassessed evidence distinctly from failure.

### Phase 4: Adversarial review

#### AF-B12 — Define reviewer roles and independence policy

**Priority:** P1
**Dependencies:** AF-B03, AF-B07, AF-B09

Specify reviewer identity, implementation/review context separation,
conflict-of-interest declarations, approved-spec access, and human escalation.

**Acceptance criteria:**

- Implementer self-approval is rejected.
- The review records the reviewer identity and basis for independence.
- Reviewers can read approved specifications and evidence but cannot silently
  modify authoritative artifacts.
- When identity or independence cannot be established, the review reports
  that limitation.

#### AF-B13 — Define review, finding, and disposition records

**Priority:** P1
**Dependencies:** AF-B02, AF-B03, AF-B12

Define review scope and outcome, evidence-backed findings, severity,
confidence, disposition, owner, rationale, and reassessment linkage.

**Acceptance criteria:**

- Findings reference affected requirements, components, and evidence.
- Finding history is append-only.
- A correction leads to reassessment; it does not erase the original finding.
- Dismissal or acceptance requires rationale and appropriate authority.

#### AF-B14 — Specify adversarial review workflow

**Priority:** P1
**Dependencies:** AF-B07, AF-B09, AF-B10, AF-B12, AF-B13

Define orchestration handoffs from implementation through independent review,
disposition, correction, reassessment, and final human approval.

**Acceptance criteria:**

- A seeded defective implementation produces a structured finding with
  evidence.
- The implementer cannot approve the reviewed change.
- A review cannot pass while required blocking findings remain unresolved.
- Human escalation is available for disputed or consequential findings.

### Phase 5: Traceability and coverage

#### AF-B15 — Define requirement-to-component and requirement-to-test links

**Priority:** P1
**Dependencies:** AF-B02, AF-B06, AF-B07

Specify links among rules, requirements, decisions, components, tests, and
changes.

**Acceptance criteria:**

- Links support one requirement to many implementations/tests and vice versa.
- Direct, inferred, and unknown relationships are distinguishable.
- Deleted, moved, or renamed targets produce diagnostics rather than silently
  disappearing.

#### AF-B16 — Define coverage queries and reports

**Priority:** P1
**Dependencies:** AF-B09, AF-B10, AF-B13, AF-B15

Define query semantics for implemented, tested, verified, untested, unverified,
and affected requirements.

**Acceptance criteria:**

- Reports answer which requirements are implemented, tested, and verified.
- Reports identify business rules without tests.
- Reports identify changed code without an associated requirement.
- Reports identify findings that affect approved requirements.
- Unknown or incomplete links remain visible and are not counted as coverage.

### Phase 6: Change impact

#### AF-B17 — Define normalized structural change records

**Priority:** P2
**Dependencies:** AF-B01, AF-B04

Specify a language-neutral component/change output for files, symbols,
dependencies, calls, interfaces, and data relationships.

**Acceptance criteria:**

- Analyzer output identifies the source revision and analyzer/version.
- Unsupported languages and unobserved dependency types are explicit.
- Structural facts are not mislabeled as semantic conclusions.

#### AF-B18 — Implement first structural analyzer adapter

**Priority:** P2
**Dependencies:** AF-B17

Choose a representative language and implement an adapter only after
deterministic output and supported coverage are specified.

**Acceptance criteria:**

- Changed-file and supported-symbol outputs are reproducible for a fixed
  revision and analyzer version.
- Unsupported constructs are reported as coverage limitations.
- Tests include multi-module dependencies and a shared component.

#### AF-B19 — Define specification-impact traversal

**Priority:** P2
**Dependencies:** AF-B15, AF-B17

Traverse changed components and relationships to requirements, rules,
decisions, and contracts; keep semantic inference separate from deterministic
graph traversal.

**Acceptance criteria:**

- Results identify supporting links and confidence.
- Ambiguous and missing links produce unknown impact.
- An empty result names searched surfaces and coverage limitations.

#### AF-B20 — Define verification-impact planning

**Priority:** P2
**Dependencies:** AF-B11, AF-B16, AF-B18, AF-B19

Identify tests, verification records, and obligations affected by structural
or specification changes.

**Acceptance criteria:**

- A shared component change identifies linked tests and requirements.
- Stale verification is identified without deleting history.
- Required reruns are distinguishable from optional regression suggestions.
- Incomplete traceability cannot yield a clean/no-impact assertion.

### Phase 7: OpenApprentice validation

#### AF-B21 — Validate additive compatibility mapping

**Priority:** P1
**Dependencies:** AF-B08, AF-B15, AF-B16

Map OpenApprentice's existing project-owned features, rules, traceability,
evidence, and verification records to the Framework model without changing
the application repository.

**Acceptance criteria:**

- Existing IDs and status meanings are preserved.
- Unmappable records and assumptions are documented.
- No OpenApprentice capability is attributed to the Framework runtime.
- The compatibility result distinguishes verified mappings from inferred
  mappings.

#### AF-B22 — Run six end-to-end reference scenarios

**Priority:** P2
**Dependencies:** AF-B14, AF-B16, AF-B20, AF-B21

Validate:

1. Add a learning module.
2. Change competency evaluation.
3. Modify learning progression rules.
4. Introduce a deliberately defective implementation.
5. Revise an existing requirement.
6. Change a component used by multiple features.

**Acceptance criteria:**

- Each scenario records involved approved specifications and rules.
- Traceability, verification evidence, review findings, and impact outputs
  are checked against expected results.
- No scenario relies on assumed, unimplemented OpenApprentice behavior.
- Any compatibility gaps feed back into the format and migration design.

### Later candidates from SecondStart

[SecondStart](https://github.com/ChrisJokinen/SecondStart) applies the approach to a program
blueprint with no application code. It suggests three items, not yet scheduled:

- **AF-B23, evidence gates (depends on AF-B09, AF-B11):** a check passes only with evidence, a
  date, and a named confirmer. An unanswered check counts as failed, and a passed check reopens
  when it stops being true.
- **AF-B24, layered specifications (depends on AF-B02, AF-B04):** a general core with narrower
  profiles on top. A profile may add stricter rules but may not weaken a core rule.
- **AF-B25, expiring external facts (depends on AF-B03, AF-B11):** facts with no commit to track
  record who can confirm them and when they were last checked.

## Dependency summary

```text
AF-B00
  -> AF-B01
      -> AF-B02
      -> AF-B03
      -> AF-B04
      -> AF-B05
          -> AF-B06
              -> AF-B07
                  -> AF-B08
              -> AF-B09
                  -> AF-B10
                      -> AF-B11
      -> AF-B15
      -> AF-B17

AF-B07 + AF-B09 + AF-B10
  -> AF-B12
      -> AF-B13
          -> AF-B14

AF-B09 + AF-B10 + AF-B13 + AF-B15
  -> AF-B16

AF-B17
  -> AF-B18

AF-B15 + AF-B17
  -> AF-B19

AF-B11 + AF-B16 + AF-B18 + AF-B19
  -> AF-B20

AF-B08 + AF-B15 + AF-B16
  -> AF-B21

AF-B14 + AF-B16 + AF-B20 + AF-B21
  -> AF-B22
```

The graph shows technical prerequisites, not mandatory delivery batching.
Schema, migration, and package changes that share a contract should be
reviewed together; analyzer implementations can proceed independently once
the normalized output contract is stable.

## Decisions and refinements still required

The architecture directions are approved, but refinement is still needed for:

- Exact ID syntax and namespace rules.
- Canonical file layout and serialization.
- Which project extensions are allowed.
- Approval authority and reviewer identity guarantees.
- Evidence retention and redaction.
- First language analyzer selection and supported construct coverage.
- Local/CI policy for unknown or partial analysis.
- Whether a migration utility is required for the first format revision.

These are implementation details or policy refinements; they do not justify
silently changing the approved architectural directions.
