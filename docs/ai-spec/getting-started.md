# Getting Started with `.ai-spec`

This guide is a practical starting point for applying the AI Framework ideas
to an existing repository. The format and file layout below are illustrative:
the framework has not yet defined a final `.ai-spec` standard.

## Start with one change

Adopt the workflow incrementally. Pick one upcoming feature or risky change
and try the full loop before documenting the whole codebase:

1. **Discover.** Read the relevant source documents, code, and tests. Record
   what is observed separately from requirements, inferences, and unknowns.
2. **Ask.** Turn unresolved requirements into explicit questions. Pause work
   on blocking questions until a person answers them.
3. **Specify.** Write the feature's intent, applicable rules, and acceptance
   criteria before implementation.
4. **Plan and implement.** Name the tests and smallest change that satisfies
   the specification. Keep the spec, code, and tests together in the change.
5. **Verify.** Run the relevant checks and record the commands and actual
   results. A skipped or unavailable check is missing evidence, not a pass.
6. **Synchronize.** Update traceability and record new conflicts or
   decisions. Do not silently rewrite an authoritative rule to match code.

The maintainer or designated owner should approve changes to authoritative
business, security, or architecture rules and resolve blocking questions.
The assistant can propose those changes, but should not make them silently.

## Keep the first spec small

Keep the existing charter, architecture documents, and ADRs as the human-facing
sources of truth. Use `.ai-spec` to index them, capture stable rule IDs, and
record work state; avoid copying whole documents into a second place where
they can drift.

A small project may begin with:

```text
.ai-spec/
├── README.md                 # purpose, authority, and links to canonical docs
├── rules/
│   └── architecture.yaml     # stable rules with evidence locators
├── features/
│   └── FEATURE-001.yaml      # one proposed or active feature
└── questions/
    └── open.yaml             # unresolved decisions, especially blockers
```

Add evidence, conflict, traceability, and execution-state files only when
they solve a real need. Define the allowed statuses and required fields in
your project documentation; this layout is not a framework standard.

The examples below fit the provisional
[document envelope](../../schemas/ai-spec/document-envelope.schema.json). The
envelope checks the outer fields only: everything under `payload` is yours to
define, except in a `check`.

For example, a rule can point to the source paragraph instead of duplicating
it:

```yaml
kind: rule
id: ARCH-001
title: API compatibility
status: implemented
payload:
  statement: Public API changes preserve the documented compatibility policy.
  evidence:
    - path: docs/architecture/api.md
      locator: "#compatibility"
```

A feature record can link that rule to behavior and verification:

```yaml
kind: feature
id: FEATURE-001
version: "1"
title: Add a settings export
status: proposed
lifecycle: draft
criteria:
  - id: AC-1
    statement: Exported settings can be imported without losing supported fields.
relationships:
  - type: constrained_by
    target: ARCH-001
  - type: verified_by
    target: CHECK-001
    criteria: [AC-1]
payload: {}
```

A check says how a criterion is verified and what a pass would show. If you only want to say where a
test is, point `verified_by` at the file instead:

```yaml
kind: check
id: CHECK-001
version: "1"
title: Settings round trip
status: proposed
payload:
  method: test
  procedure: "<project test command>"
  passes_when: Every supported field has the same value after export and import.
  required_evidence: [Counts of passed, failed, and skipped tests]
  limits: [Does not cover files edited by hand]
  affected_by: ["<source folder>", "<test folder>"]
```

Elsewhere, write the criterion as `FEATURE-001#AC-1`. The link does not say that the check ran or
passed. [ADR-021](../architecture/adr/ADR-021-verification-contracts.md) has the details.

When you run a check, record the result. It names the exact versions and commit that were tested:

```yaml
id: RESULT-001
check: CHECK-001@1
specifications: ["FEATURE-001@1#AC-1"]
commit: 3f1c0a9be27d5846a1f09c3e7b2d8450c6e19fa7
state: failed
summary: The export lost two fields. The other 38 tests passed.
counts: {passed: 38, failed: 2}
ran_at: "2026-12-24T10:15:00Z"
ran_by: Sam Lee
```

Do not edit a result later. Running the check again adds another record, so the failure stays visible
beside a later pass. [ADR-022](../architecture/adr/ADR-022-verification-results.md) has the details.

A result goes out of date when the check or feature gets a new version, or when a file listed in the
check's `affected_by` changes. List whole source and test folders at first: a file that is missing from the list can
change without anyone noticing. `ai-spec-check` says which checks have no current result.
[ADR-023](../architecture/adr/ADR-023-out-of-date-results.md) has the details. If a check depends on a fact outside
the project, such as a supplier's confirmation, [say how long an answer
lasts](../../packages/ai-spec/README.md#facts-outside-the-project).

To see which criteria pass, fail, or have no check, and which rules have no criterion, run
`ai-spec-check --report`. [ADR-024](../architecture/adr/ADR-024-coverage-report.md) has the details. If you also
[say which files are code](../../packages/ai-spec/README.md#code-that-no-record-names), it lists those that no
record names. To stop a merge or a release when a criterion fails or has no passing evidence, define
[gates](../../packages/ai-spec/README.md#gates).

`status` says how far the work is implemented; `lifecycle` says what authority
the document has. Moving to `lifecycle: approved` requires a `version` and an
`approval` naming who approved it, when, and which version:

```yaml
kind: rule
id: ARCH-002
version: "1"
title: Exports use an open format
status: designed
lifecycle: approved
approval:
  approved_by: Sam Lee
  approved_at: "2026-12-01"
  version: "1"
payload: {}
```

If you change what an approved record means, give it a new version and set it back
to `draft`, without the approval, until someone approves it. `ai-spec-check --since`
catches approved text that was changed without this.
[ADR-019](../architecture/adr/ADR-019-record-versions-and-approval.md) has the details.

Replace the example paths, commands, fields, and status values with choices
that fit your repository. Keep IDs stable once other records refer to them.
[ADR-015](../architecture/adr/ADR-015-record-identity-and-references.md) describes how IDs, versions,
and references work, and [ADR-016](../architecture/adr/ADR-016-relationship-types.md) lists the
relationship types.

## Make evidence and uncertainty visible

- Cite the file and, where useful, a heading or symbol for each rule's source.
- Treat code and tests as evidence of current behavior, not automatic proof of
  intended behavior.
- Label conclusions as observed, inferred, uncertain, or unknown using a
  vocabulary your project defines.
- Record conflicting evidence as a conflict for a person to resolve; do not
  choose whichever source best fits the current change.
- Separate where an idea came from from evidence that it is true. A citation
  to a proposal or draft shows only its origin.
- Separate direction from approval. An owner's working position can guide
  drafting, but it is not an approved decision. If a figure has no source, say so.
- Say which version of a source you read, or why it has none. A live web page can
  change, so on its own it does not make a claim known.
- Keep passwords, keys, and personal data out of records. Summarize command output
  instead of pasting it, and note anything important that you left out.
  `ai-spec-check` does not look for secrets; run a dedicated secret scanner too.
- For each open question, name who can settle it. For each assumption, name
  what would validate it.

The provisional [knowledge record](../../schemas/domain/knowledge-record.schema.json)
has fields for each of these, and
[tests/fixtures](../../tests/fixtures/README.md) has examples.
- If a check cannot run, say what was not checked rather than reporting the
  surface as clean.

## Make verification reproducible

For each feature, identify acceptance criteria and the checks that provide
evidence for them. After running verification, record the commit, the outcome,
and any skipped or errored checks. Report results separately as
passed, failed, blocked, inconclusive, skipped, or errored, and do not call the work verified if a required criterion has no
passing evidence. A pass is evidence that a requirement is met, not proof;
someone still has to judge that.

When possible, have someone other than the implementer review the result. For an agent, that means a new
session that is given the records and the source, not the first session's conclusions. If you record the review
as a result, say so in its `independence`; without that, `ai-spec-check --report` does not count a pass.
[ADR-026](../architecture/adr/ADR-026-reviewer-independence.md) has the details.

Human review is an additional decision point, not a replacement for tests or
evidence.

## Add automation after the conventions settle

Once the project has stable IDs and file conventions, add a structural check
for duplicate IDs, broken evidence links, and invalid references. Run the
same check locally and in CI. [`ai-spec-check`](../../packages/ai-spec/README.md) does
this from a small configuration file that describes your own layout. There is no
`.ai-spec` bootstrap command.

[How OpenApprentice's records fit this format](openapprentice-compatibility.md) shows what fits and what does not.
For a real-world example of these patterns, see OpenApprentice's
[`.ai-spec` overview](https://github.com/ChrisJokinen/OpenApprentice/blob/main/.ai-spec/README.md)
and [workflow](https://github.com/ChrisJokinen/OpenApprentice/blob/main/.ai-spec/WORKFLOW.md).
Its exact layout, status vocabulary, and scripts are specific to that project,
not requirements for adopters.
