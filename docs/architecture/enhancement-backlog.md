# Backlog

This is the only list of planned framework work. It is planning guidance, not a commitment or
authorization to begin. Refine each item against real project records before starting it.

- [Architecture decisions](adr/README.md) say what has been decided and what is still open.
- [Enhancement architecture](enhancement-architecture.md) describes the proposed design.

Work stays vendor-neutral, local-first, file-based, and backward-compatible. Do not introduce a
graph database, hosted service, or provider-specific contract without a demonstrated requirement
and a separate decision.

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
- Review schema, migration, and package changes that share a contract together.

## Items

IDs are stable and are not reused. `ai-spec-check` verifies this table in CI.

### Done

| ID | Item | Progress | Depends on |
| --- | --- | --- | --- |
| AF-B00 | Establish representative compatibility fixtures | Done | — |
| AF-B01 | Define entity identity and reference rules | Done | AF-B00 |
| AF-B02 | Define the initial typed relationship vocabulary | Done | AF-B01 |
| AF-B03 | Define provenance and evidence references | Done | AF-B01 |
| AF-B05 | Version existing schemas and test compatibility | Done | AF-B00, AF-B01, AF-B02, AF-B03 |
| AF-B06 | Define format, document, and requirement version axes | Done | AF-B01, AF-B05 |
| AF-B07 | Define lifecycle and approval event records | Done | AF-B02, AF-B03, AF-B06 |
| AF-B09 | Define verification contracts | Done | AF-B02, AF-B03, AF-B06, AF-B07 |
| AF-B10 | Define immutable execution records | Done | AF-B03, AF-B09 |
| AF-B11 | Define evidence freshness and invalidation | Done | AF-B03, AF-B06, AF-B10 |
| AF-B26 | Ship a structural checker | Done | — |
| AF-B27 | Detect edits to approved records | Done | AF-B07 |

### Now

Finish the core model that is already partly built.

| ID | Item | Progress | Depends on |
| --- | --- | --- | --- |

### Next

Make the records useful for verification and traceability.

| ID | Item | Progress | Depends on |
| --- | --- | --- | --- |
| AF-B04 | Establish canonical file persistence and derived indexes | Done | AF-B01, AF-B02, AF-B03 |
| AF-B08 | Define migration and compatibility behavior | Done | AF-B05, AF-B06, AF-B07 |
| AF-B15 | Define requirement-to-component and requirement-to-test links | Done | AF-B02, AF-B06, AF-B07 |
| AF-B16 | Define coverage queries and reports | Done | AF-B09, AF-B10, AF-B15 |
| AF-B21 | Validate additive compatibility mapping | Done | AF-B08, AF-B15, AF-B16 |
| AF-B23 | Define evidence gates | Done | AF-B09, AF-B11 |
| AF-B25 | Define expiring external facts | Done | AF-B03, AF-B11 |

### Later

Independent review, change-impact analysis, and layering. Start these when a project needs them.

| ID | Item | Progress | Depends on |
| --- | --- | --- | --- |
| AF-B12 | Define reviewer roles and independence policy | Done | AF-B03, AF-B07, AF-B09 |
| AF-B13 | Define review, finding, and disposition records | Not started | AF-B02, AF-B03, AF-B12, AF-B16 |
| AF-B14 | Specify adversarial review workflow | Not started | AF-B07, AF-B09, AF-B10, AF-B12, AF-B13 |
| AF-B17 | Define normalized structural change records | Not started | AF-B01, AF-B04 |
| AF-B18 | Implement first structural analyzer adapter | Not started | AF-B17 |
| AF-B19 | Define specification-impact traversal | Not started | AF-B15, AF-B17 |
| AF-B20 | Define verification-impact planning | Not started | AF-B11, AF-B16, AF-B18, AF-B19 |
| AF-B22 | Run six end-to-end reference scenarios | Not started | AF-B14, AF-B16, AF-B20, AF-B21 |
| AF-B24 | Define layered specifications | Not started | AF-B02, AF-B04 |

## Details

### AF-B00: Establish representative compatibility fixtures

**Done:** mapped records from OpenApprentice and SecondStart, with provenance and unmapped
fields. They include a traceability row, and a verification report with passed and skipped checks.
See the [fixtures](../../tests/fixtures/README.md).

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

### AF-B01: Define entity identity and reference rules

**Done:** [ADR-015](adr/ADR-015-record-identity-and-references.md) defines IDs, versions, and
references. The schemas and the checker enforce it. [ADR-019](adr/ADR-019-record-versions-and-approval.md)
settles when a record needs a version.

Specify project-scoped identity, entity kind, stable logical ID, and optional
version reference. Define how source paths and locators differ from entity
identity.

**Acceptance criteria:**

- ID uniqueness scope is explicit.
- Moving a document does not change its logical identity.
- A reference can identify an exact approved requirement version.
- Invalid, ambiguous, and dangling references have defined diagnostics.

### AF-B02: Define the initial typed relationship vocabulary

**Done:** [ADR-016](adr/ADR-016-relationship-types.md) defines each type, its direction, and what it
may point to. The envelope and the checker enforce it.

Specify direction, cardinality, target kinds, and validation rules for each
relationship type.

**Acceptance criteria:**

- Relationships support many-to-many links.
- Unsupported relationship names are rejected or explicitly namespaced as
  extensions.
- Relationship source and target versions are preserved.
- Confidence and provenance are machine-readable.

### AF-B03: Define provenance and evidence references

**Done:** [ADR-017](adr/ADR-017-evidence-and-provenance.md) defines how evidence states its version,
how it was collected, and what was left out. The knowledge record and the checker enforce what they
can. Keeping secrets out is a rule for authors; nothing detects them.

Extend the existing knowledge-record evidence concepts for reusable
provenance, collection method, revision, timestamp, confidence, and optional
content digest or immutable artifact reference.

**Acceptance criteria:**

- Measured and inferred claims remain distinct.
- Every evidence locator identifies a revision or is explicitly unversioned.
- A correction creates a superseding record rather than replacing history.
- Sensitive command output and credentials are not copied into records.

### AF-B04: Establish canonical file persistence and derived indexes

**Done:** [ADR-031](adr/ADR-031-files-and-indexes.md). The files are the only source, and `ai-spec-check` works
everything out from them on each run, so no index can be out of date. It reports duplicate IDs and leftover conflict
markers, and lists files beside the records that nothing reads. It never writes records; a tool that does must keep
the fields it does not know.

Specify the repository-local canonical file layout and rules for rebuilding
derived indexes. Define how duplicate IDs, concurrent edits, and stale indexes
are surfaced.

**Acceptance criteria:**

- Canonical files are sufficient to reconstruct every index.
- Index failure does not alter canonical records.
- Local operation requires no hosted service.
- A documented round-trip preserves unknown extension fields where allowed.

### AF-B05: Version existing schemas and test compatibility

**Done:** [ADR-018](adr/ADR-018-format-versions-and-compatibility.md) sets the policy. The checker
recognizes older and unknown formats, and the contract tests check the samples of every release.

Add an explicit versioning and compatibility policy for the provisional
envelope, knowledge record, and semantic change contract before evolving
their shapes.

**Acceptance criteria:**

- Schema identity and version are explicit.
- Old fixtures either validate under their original version or migrate through
  a documented transformation.
- Breaking changes are detectable and produce actionable migration errors.
- Contract tests cover valid, invalid, legacy, and extension records.

### AF-B06: Define format, document, and requirement version axes

**Done:** [ADR-019](adr/ADR-019-record-versions-and-approval.md) defines four kinds of version and
when each changes. It also covers AF-B07.

Document the distinct meanings and serialization of framework release,
specification format, specification document, and individual requirement
versions.

**Acceptance criteria:**

- Each version axis has an independent purpose and compatibility rule.
- Requirement identity remains stable as its version changes.
- References and evidence can name the exact applicable version.

### AF-B07: Define lifecycle and approval event records

**Done:** [ADR-019](adr/ADR-019-record-versions-and-approval.md) ties each approval to one version and
an optional scope. The envelope and the checker enforce it, along with replacement of old records.
AF-B27 detects approved text that was edited without a new version.

Specify draft, approved, superseded, deprecated, and withdrawn states;
approval events; and supersession chains.

**Acceptance criteria:**

- Approved versions are immutable.
- Approval actor, time, scope, and rationale are recorded.
- Revisions preserve the previous approved version.
- Agents can propose changes but cannot silently approve them.
- Withdrawn and deprecated records include a reason and applicable scope.

### AF-B08: Define migration and compatibility behavior

**Done:** [ADR-030](adr/ADR-030-upgrades-and-conversions.md). People update records, not a tool, and Git keeps the
originals. A new format never rejects a recorded result, and tests catch a written fix that loses a value.
[ADR-018](adr/ADR-018-format-versions-and-compatibility.md) covers version numbers, and the
[OpenApprentice mapping](../ai-spec/openapprentice-compatibility.md) covers a project's own format.

Define version negotiation, migration reporting, unknown-field handling, and
compatibility mapping for existing project formats.

**Acceptance criteria:**

- OpenApprentice-style records remain readable without replacing their
  project-owned IDs or status vocabulary.
- Lossy migration is reported and never performed silently.
- Round-trip tests cover legacy records and their extensions.

### AF-B09: Define verification contracts

**Done:** [ADR-021](adr/ADR-021-verification-contracts.md). Records can list `criteria`, links can name
the criteria they are about, and a `check` record says how something is verified and what a pass shows.
The six result states are defined, and AF-B10 added the record that holds them.

### AF-B10: Define immutable execution records

**Done:** [ADR-022](adr/ADR-022-verification-results.md). A `verification-result` record holds one attempt
at one check, with the commit and versions it tested. `ai-spec-check --since` reports results that were
edited or deleted.

Specify append-only verification attempts, environment/tool identity, output
references, timestamps, actors, and reproducibility information.

**Acceptance criteria:**

- Every attempt references the exact contract, source revision, and approved
  specification version.
- A later attempt does not overwrite or erase earlier results.
- Skipped, errored, and blocked attempts are never counted as passing.
- Sensitive outputs can be redacted while retaining an explicit evidence gap.

### AF-B11: Define evidence freshness and invalidation

**Done:** [ADR-023](adr/ADR-023-out-of-date-results.md). `ai-spec-check` works out whether each result is
current, out of date, or not known, from the versions it names and the files its check lists.

Specify how source changes, specification revisions, tool changes, and
environment changes affect evidence validity.

**Acceptance criteria:**

- Validity is derived from recorded inputs and explicit invalidation rules.
- Invalidated evidence remains historically available.
- The system reports stale or unassessed evidence distinctly from failure.

### AF-B12: Define reviewer roles and independence policy

**Done:** [ADR-026](adr/ADR-026-reviewer-independence.md) says who counts as independent. A result can state
it with the reason, and `ai-spec-check --report` does not count a passing review without it. The checker
cannot verify the statement.

Specify reviewer identity, implementation/review context separation,
conflict-of-interest declarations, approved-spec access, and human escalation.

**Acceptance criteria:**

- Implementer self-approval is rejected.
- The review records the reviewer identity and basis for independence.
- Reviewers can read approved specifications and evidence but cannot silently
  modify authoritative artifacts.
- When identity or independence cannot be established, the review reports
  that limitation.

### AF-B13: Define review, finding, and disposition records

Define review scope and outcome, evidence-backed findings, severity,
confidence, disposition, owner, rationale, and reassessment linkage.

**Acceptance criteria:**

- Findings reference affected requirements, components, and evidence.
- Finding history is append-only.
- A correction leads to reassessment; it does not erase the original finding.
- Dismissal or acceptance requires rationale and appropriate authority.
- Coverage reports identify findings that affect approved requirements.

### AF-B14: Specify adversarial review workflow

Define orchestration handoffs from implementation through independent review,
disposition, correction, reassessment, and final human approval.

**Acceptance criteria:**

- A seeded defective implementation produces a structured finding with
  evidence.
- The implementer cannot approve the reviewed change.
- A review cannot pass while required blocking findings remain unresolved.
- Human escalation is available for disputed or consequential findings.

### AF-B15: Define requirement-to-component and requirement-to-test links

**Done:** [ADR-016](adr/ADR-016-relationship-types.md) defines the links, and a missing target is an error.
`ai-spec-check --since` lists links that a change removes or puts in doubt, and a gate still sees a failing check
whose link was removed, as set out in [ADR-029](adr/ADR-029-removed-links.md). A component is a file or a folder.
Links to changes need the change records of AF-B17.

Specify links among rules, requirements, decisions, components, tests, and
changes.

**Acceptance criteria:**

- Links support one requirement to many implementations/tests and vice versa.
- Direct, inferred, and unknown relationships are distinguishable.
- Deleted, moved, or renamed targets produce diagnostics rather than silently
  disappearing.

### AF-B16: Define coverage queries and reports

**Done:** the checker reports records that another set must reference but does not.
`ai-spec-check --report` shows which criteria have code and a current pass, and which rules have no
criterion, as set out in [ADR-024](adr/ADR-024-coverage-report.md). It also lists code that no record
names, and with `--since` the records whose code changed, as set out in
[ADR-025](adr/ADR-025-changed-code.md).

Define query semantics for implemented, tested, verified, untested, unverified,
and affected requirements.

**Acceptance criteria:**

- Reports answer which requirements are implemented, tested, and verified.
- Reports identify business rules without tests.
- Reports identify changed code without an associated requirement.
- Unknown or incomplete links remain visible and are not counted as coverage.

### AF-B17: Define normalized structural change records

Specify a language-neutral component/change output for files, symbols,
dependencies, calls, interfaces, and data relationships.

**Acceptance criteria:**

- Analyzer output identifies the source revision and analyzer/version.
- Unsupported languages and unobserved dependency types are explicit.
- Structural facts are not mislabeled as semantic conclusions.

### AF-B18: Implement first structural analyzer adapter

Choose a representative language and implement an adapter only after
deterministic output and supported coverage are specified.

**Acceptance criteria:**

- Changed-file and supported-symbol outputs are reproducible for a fixed
  revision and analyzer version.
- Unsupported constructs are reported as coverage limitations.
- Tests include multi-module dependencies and a shared component.

### AF-B19: Define specification-impact traversal

Traverse changed components and relationships to requirements, rules,
decisions, and contracts; keep semantic inference separate from deterministic
graph traversal.

**Acceptance criteria:**

- Results identify supporting links and confidence.
- Ambiguous and missing links produce unknown impact.
- An empty result names searched surfaces and coverage limitations.

### AF-B20: Define verification-impact planning

Identify tests, verification records, and obligations affected by structural
or specification changes.

**Acceptance criteria:**

- A shared component change identifies linked tests and requirements.
- Stale verification is identified without deleting history.
- Required reruns are distinguishable from optional regression suggestions.
- Incomplete traceability cannot yield a clean/no-impact assertion.

### AF-B21: Validate additive compatibility mapping

**Done:** OpenApprentice's records, except its verification reports, were mapped in a separate copy. The
[compatibility page](../ai-spec/openapprentice-compatibility.md) says what is stated, inferred, or not mapped, and
[ten records](../../tests/fixtures/README.md#mapped-records) are kept as samples. The past reports
cannot become results, because they do not name the commit they tested.

Map OpenApprentice's existing project-owned features, rules, traceability,
evidence, and verification records to the Framework model without changing
the application repository.

**Acceptance criteria:**

- Existing IDs and status meanings are preserved.
- Unmappable records and assumptions are documented.
- No OpenApprentice capability is attributed to the Framework runtime.
- The compatibility result distinguishes verified mappings from inferred
  mappings.

### AF-B22: Run six end-to-end reference scenarios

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

### AF-B23: Define evidence gates

**Done:** [ADR-027](adr/ADR-027-evidence-gates.md) defines named gates in the checker's configuration, and
`ai-spec-check --gate` applies them. Facts that change outside the repository follow ADR-028.

A check passes only with evidence, a date, and a named confirmer. An unanswered check counts as
failed, and a passed check reopens when it stops being true. Suggested by
[SecondStart](https://github.com/ChrisJokinen/SecondStart).

### AF-B24: Define layered specifications

A general core with narrower profiles on top. A profile may add stricter rules but may not weaken
a core rule. Suggested by SecondStart.

### AF-B25: Define expiring external facts

**Done:** [ADR-028](adr/ADR-028-expiring-facts.md) lets a check say how long its results count and who can
confirm the fact, and `ai-spec-check` applies it.

Facts with no commit to track record who can confirm them and when they were last checked.
Suggested by SecondStart.

### AF-B26: Ship a structural checker

A local command that checks IDs, references, evidence links, and coverage in a project's own
layout. Released in v0.1.0 as [`ai-spec-check`](../../packages/ai-spec/README.md) and used in
SecondStart's CI. See [ADR-009](adr/ADR-009-checker-language-and-configuration.md).

### AF-B27: Detect edits to approved records

**Done:** `ai-spec-check --since` compares approved records with an earlier commit, as set out in
[ADR-020](adr/ADR-020-edits-to-approved-records.md).

Compare the current records with an earlier commit, so that approved text cannot change without a new
version. See [ADR-019](adr/ADR-019-record-versions-and-approval.md).

**Acceptance criteria:**

- An approved record whose meaning-bearing fields changed under the same version is reported.
- Changes that ADR-019 allows without a new version, such as `status` and links, are not reported.
- A record that was approved and then deleted is reported.
- The check runs locally on the Git history that is present, and says so when it cannot compare.

## Expected results for AF-B22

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

## Risks

- Schema overreach before real adoption.
- Ambiguous relationship semantics.
- Test automation fabricating semantic compliance.
- Snapshot inconsistency.
- Implemented but insufficient analyzer coverage.
- Reviewer context that is not genuinely independent.
- Complexity added before file-based persistence proves inadequate.
