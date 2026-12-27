# ADR-019: Record versions and approval

- Status: Accepted
- Decision date: 2026-12-24

## Context

ADR-011 sets the direction: approved versions do not change, and an approval applies to one exact
version. ADR-015 gives records a `version` but leaves open which changes need a new one, and whether
an approved record must have one.

Before this decision, an approval could end up covering something nobody approved:

- **An approval did not say what was approved.** A rule could be reworded, and even given a new
  version, and `ai-spec-check` still accepted it as approved.
- **An approval could not say how far it reached.** In SecondStart, a working position chosen by the
  owner still needs approval by each site's board.
- **Replaced records could stay in force.** Two approved rules could stand side by side when one said
  it superseded the other. A feature could depend on a withdrawn rule without a warning.

## Decision

1. **There are four kinds of version, and none is worked out from another.**

   | Version | Where it is written | Changes when |
   | --- | --- | --- |
   | Release | `pyproject.toml` and the Git tag | The framework is published |
   | Record format | `schema_version` | The record schemas change (ADR-018) |
   | Configuration format | `version` in the checker's configuration file | That file's format changes |
   | Record | `version` in the record | The record's meaning changes |

   A file that holds several records has no version of its own. A requirement that needs its own
   version or approval must be its own record.
2. **A record needs a new version when its meaning changes.** The test is whether work that met the
   old text could fail the new one, or the reverse. Spelling, `status`, links, and added evidence do
   not need one. If in doubt, use a new version. The ID stays the same.
3. **An approval names the version it covers.** `approval.version` is required and must equal the
   record's `version`. When an approved record gets a new version, it goes back to `draft` without
   an approval until someone approves it. Source control keeps the earlier version and its approval.
4. **An approval may state its `scope`,** such as "pilot site only". Without one, it covers
   everything the record applies to.
5. **`supersedes` is for replacing one record with another.** A new version of the same record does
   not use it. Once the replacement is approved, the old record becomes `superseded`.
6. **`deprecated` and `withdrawn` apply to the whole record** and need a reason, as they do now. To
   withdraw only part of a record, write a new version.
7. **Only a person or body with authority approves.** An agent may write an approval down after that
   person gives it, but may not decide it. A project can list its approvers in the checker's
   configuration, using the existing `fields` setting for `approval.approved_by`.

The checker reports:

| Problem | Result |
| --- | --- |
| Approval without a version | Error |
| Approval for a version other than the record's own | Error |
| Approved record supersedes one that is still approved | Error |
| Record is `superseded`, but no record supersedes it | Warning |
| Record in use links to one that is superseded, deprecated, or withdrawn | Warning |

The last check skips `supersedes` and `derived_from`, which may point to old records. A record is in
use unless it is itself superseded, deprecated, or withdrawn.

## What already follows this

- The envelope requires a version on every approval, and accepts a `scope`.
- `ai-spec-check` reports every problem in the table.

This repository's four foundation rules are approved this way. No other project uses approvals in this
format yet.

## Alternatives

- **Keep the approval version optional.** Existing records stay valid, but an approval without a
  version carries over to any later text.
- **Store a digest of the approved text.** Every edit would be caught from the files alone, but
  people cannot write a digest by hand, and fixing a typo would cancel the approval.
- **Keep a separate log of approvals.** All approvals would be in one place, but it repeats what
  source control holds, and the two can disagree.
- **Give each file a version.** Familiar from documents, but changing one rule would appear to
  change every rule in the file.

## Consequences

- An approval no longer carries over to a new version unnoticed.
- Approved records that state no version need one. In this repository, that affects one released
  sample and the OpenApprentice example.
- **A forgotten version change is caught only by comparing with an earlier commit.** The current files
  do not show that approved text changed. See
  [ADR-020](ADR-020-edits-to-approved-records.md).
- The checker cannot tell whether the named person really approved, or whether an agent wrote the
  name.

## Open questions

- Should an approval be able to expire? [ADR-028](ADR-028-expiring-facts.md) covers only results.
