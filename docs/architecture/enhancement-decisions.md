# Architecture Decision Candidates

This document records approved planning directions. It does not record that
implementation has begun or that all implementation details are final.

## DEC-01: Core entity and relationship model

**Decision question:** Should the framework define a shared core entity and
relationship model?

**Alternatives:**

- Keep every project format project-specific.
- Define only generic document relationships.
- Define a shared entity and typed relationship model.

**Approved direction:**

- Stable IDs.
- Typed, many-to-many relationships.
- Version-qualified references.
- Evidence and provenance.
- File-based persistence initially.
- No initial graph database or hosted service requirement.

**Consequences:**

- Existing schemas require compatible extensions.
- Relationship meanings need normative tests.
- Project formats can remain while adopting a common interoperability model.

**Dependencies:** None.

## DEC-02: Specification identity and versioning

**Decision question:** How should framework release, format, document, and
individual requirement versions be distinguished?

**Alternatives:**

- Use one combined version.
- Rely on source-control revisions only.
- Maintain separate versions for each concept.

**Approved direction:**

- Separate framework release version.
- Separate specification format version.
- Separate specification document version.
- Separate requirement or rule version.
- Stable logical identities independent of versions.

**Consequences:**

- References must identify the exact approved version.
- Format migrations require compatibility tooling or explicit guidance.
- Evidence and verification must carry specification references.

**Dependencies:** DEC-01.

## DEC-03: Specification lifecycle and approval

**Decision question:** How should specification changes be governed?

**Alternatives:**

- Mutable project documents.
- Add only a status field.
- Immutable approved versions with explicit approval events and supersession.

**Approved direction:**

- Draft, approved, superseded, deprecated, and withdrawn states.
- Immutable approved versions.
- Explicit approval events.
- Append-only history.
- Typed supersession relationships.

**Consequences:**

- Each project must define approver authority.
- Existing `.ai-spec` layouts require compatibility or migration.
- Agents may propose changes but cannot silently alter approved authority.

**Dependencies:** DEC-01 and DEC-02.

## DEC-04: Verification contract and evidence model

**Decision question:** How should verification criteria and evidence be
represented?

**Alternatives:**

- Record only command and test output.
- Record criteria and methods but overwrite prior attempts.
- Record verification contracts and immutable execution attempts separately.

**Approved direction:**

- Formal verification contracts.
- Immutable execution attempts.
- Provenance tied to source and specification versions.
- Separate execution outcome and requirement-compliance states.
- Pass, fail, blocked, inconclusive, skipped, and errored execution states.
- Missing or unknown evidence is separate coverage information.

**Consequences:**

- Tests and criteria need stable references.
- Existing command-only records need compatible migration.
- Coverage analysis can derive from explicit links.

**Dependencies:** DEC-01 and DEC-02.

## DEC-05: Reviewer independence and review artifacts

**Decision question:** How should adversarial review operate?

**Alternatives:**

- Human review only.
- Self-review by the implementer.
- Independent reviewer context with structured findings and dispositions.

**Approved direction:**

- Separate implementer and reviewer contexts.
- Prohibit implementer self-approval.
- Record findings, severity, confidence, evidence, dispositions, reassessment,
  and human escalation.
- Prevent reviewers from silently modifying authoritative specifications.

**Consequences:**

- Review support requires role and identity metadata.
- Finding history becomes part of project knowledge.
- Some local human-review operations remain non-automated.

**Dependencies:** DEC-01, DEC-02, and DEC-04.

## DEC-06: Traceability and relationship semantics

**Decision question:** Should relationships be typed and many-to-many?

**Alternatives:**

- Continue with free-form link lists.
- Restrict relationships to a single linear chain.
- Use typed many-to-many relationships with versions and confidence.

**Approved direction:**

- Typed relationship vocabulary.
- Many-to-many links.
- Version and confidence metadata.
- A small normative initial vocabulary.
- Explicitly namespaced project extensions.

**Consequences:**

- Existing project `.ai-spec` links can be mapped.
- Coverage queries become possible.
- Relationship semantics require tests and compatibility fixtures.
- No graph database is required initially.

**Dependencies:** DEC-01, DEC-02, and DEC-03.

## DEC-07: Change impact architecture

**Decision question:** How should structural, specification, and verification
impact remain distinct?

**Alternatives:**

- Return one unqualified semantic-impact summary.
- Infer all impact from AI reasoning.
- Separate deterministic structural analysis, trace-based specification
  analysis, and verification-impact derivation.

**Approved direction:**

- Structural impact from repository analysis.
- Specification impact from trace relationships plus semantic reasoning.
- Verification impact from affected criteria, tests, evidence, and regression
  areas.
- Explicit coverage and uncertainty.

**Consequences:**

- The semantic change contract cannot be the complete impact implementation.
- Analyzer limitations must be visible.
- “No detected impact” is never proof of no impact.

**Dependencies:** DEC-01, DEC-06, and DEC-09.

## DEC-08: Persistence and service boundaries

**Decision question:** Should AI Framework start with file-based records or a
database or hosted service?

**Alternatives:**

- Centralized database.
- Hosted graph service.
- Canonical file-based records with derived indexes.

**Approved direction:**

- Canonical repository-local files.
- Derived indexes only where needed.
- Replaceable local or provider integrations.
- No graph database or hosted service until demonstrated requirements justify it.

**Consequences:**

- Local-first operation remains viable.
- Conflict handling and index consistency become important.
- Shared records remain portable across downstream tools.

**Dependencies:** DEC-01.

## DEC-09: Verification coverage and unknown impact

**Decision question:** How should incomplete verification or impact coverage
affect project outcomes?

**Alternatives:**

- Treat absence of findings as clean.
- Block every change unless every surface is fully analyzed.
- Report known, inferred, uncertain, and unknown coverage and apply
  project-defined gates.

**Approved direction:**

- Never interpret absence of detected impact as proof of no impact.
- Treat skipped or unavailable checks as missing evidence.
- Preserve coverage limitations in derived results.

**Consequences:**

- CI and local workflows need explicit handling of unknown coverage.
- Consequential findings may require human acknowledgement.
- Verification maturity improves incrementally rather than through a
  repository-wide redesign.

**Dependencies:** DEC-04 and DEC-06.
