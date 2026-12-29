# ADR-018: Format versions and compatibility

- Status: Accepted
- Decision date: 2026-12-24

## Context

A record can state the `schema_version` it was written for. ADR-001 allows breaking changes before
1.0 if the release notes list them. Before this decision, nothing checked that this happened, and the
version itself was unclear:

- **The number was ignored.** `ai-spec-check` accepted a record that claimed version 9.9, which does
  not exist. A record written for an old version got the same errors as one with a mistake in it.
- **The number was ambiguous.** Each schema stated the last version in which it changed, so the
  envelope said 0.4, the knowledge record 0.5, and the change contract 0.2. It was not clear what a
  project should write in its records.
- **Breaking changes went unnoticed.** Of the 23 valid sample records released with `v0.2.0`, 2 were
  rejected by the schemas that followed. Both changes were intended and documented, but no test pointed them out.

## Decision

1. **The format has one version, shared by all record schemas.** Those are the document envelope,
   the knowledge record, and the change contract. A project writes the same `schema_version` in all
   its records. The checker's configuration file is not a record and keeps its own version.
2. **A release changes the format version at most once.** Versions 0.4 and 0.5 had not been
   released, so they became one version, 0.4.
3. **Before 1.0, the checker supports only the current format.** Every record is checked against it:

   | `schema_version` in the record | Result |
   | --- | --- |
   | None, or the current version | Checked |
   | An older released version, and the record fits the current format | Accepted |
   | An older released version, and the record does not fit or breaks a rule for links or evidence | The usual errors, plus one that names both versions and where to find the changes |
   | Any other version | Error; the record may come from a newer tool, so its contents are not checked |

4. **Every released format is kept as a test.** The repository stores each release's schemas and its
   valid sample records. For each sample, a test requires one of two things: it still passes, or a
   listed fix makes it pass. A change that breaks an old sample therefore cannot be merged until
   someone writes down the fix.
5. **A changed schema needs a new version.** A test compares each schema with every released copy
   of the same version and fails if they differ.
6. **Records are never rewritten automatically.** The checker says what to change, and a person
   changes it.

What happens from 1.0 is set by ADR-001: a breaking change needs a new major version and a migration
guide.

## What already follows this

- All three record schemas state the current version, and `ai-spec-check` checks `schema_version` as described.
- [`tests/fixtures/released`](../../../tests/fixtures/README.md#released-formats) holds the schemas and
  samples of every release, with the fixes. The contract tests enforce points 4 and 5, and fail
  if a new release is not stored there.

## Alternatives

- **A separate version for each schema.** More exact, but a project would have to track three numbers,
  and a record would not show which combination it was written with.
- **Check each record against the version it names.** Old records would keep passing, but links
  between records of different versions would need rules for every combination. No project has
  records in this format yet, so there is nothing to protect.
- **Require `schema_version` in every record.** Nothing would be ambiguous, but it adds work for
  small projects. It can be required at 1.0.
- **Rely on review to notice breaking changes.** It costs nothing, but it depends on someone
  remembering.

## Consequences

- An author with an old record learns that the format changed, instead of hunting for a typo.
- Changing the format takes more work: a new version, and a written fix for each sample it breaks.
- The samples cover only what they contain. A breaking change that no sample uses can still slip
  through.
- A project that upgrades the checker must update any records that no longer fit.

## Open questions

- From 1.0, how many earlier versions should the checker support?

Whether a tool should update records is settled by [ADR-030](ADR-030-upgrades-and-conversions.md): it should not.
