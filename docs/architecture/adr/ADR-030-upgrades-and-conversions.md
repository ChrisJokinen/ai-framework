# ADR-030: Upgrades and conversions

- Status: Accepted
- Decision date: 2026-12-28

## Context

[ADR-018](ADR-018-format-versions-and-compatibility.md) covers records written for an older format. It left open
whether a tool should update them, and it does not cover records converted from a project's own format. A trial
ran today's checker on old records:

- **Upgrades have been easy so far.** This repository's own records from all eight releases pass unchanged. Of the
  sample records in each release, only three from `v0.1.0` and `v0.2.0` no longer fit. Each has a written fix,
  and the only value they replace is a path, `notes.md`, which becomes `./notes.md`.
- **A record without `schema_version` gets no hint.** It gets the same errors as one with a typo. None of this
  repository's own records or examples states a version, so this is probably the usual case.
- **A recorded result can never be updated.** `--since` reports any edit, even to `schema_version`
  ([ADR-022](ADR-022-verification-results.md)). If a new format rejected old results, nobody could fix them.
- **Unknown fields are never dropped silently.** A framework record with one is an error. A project's own data goes
  in `payload`, or in a kind or link type of its own. Knowledge records have no such place.
- **Conversion loses more than upgrading does.** [OpenApprentice's records](../../ai-spec/openapprentice-compatibility.md)
  fit, but some values had no field and others had to be inferred.

## Decision

1. **There is no tool that rewrites records.** The checker says what no longer fits, the schema notes say how to fix
   it, and a person changes it. This answers ADR-018's open question.
2. **A new format never rejects a result that an earlier format accepted.** A test fails if a released sample
   result needs a fix. If a rule for results must become stricter, it changes in this order:
   1. The new field is optional.
   2. The release decides what a result without it counts for, as [ADR-026](ADR-026-reviewer-independence.md) did for
      reviews, and says so in its notes.
   3. Projects run the check again and record a new result. The old one stays as it was.
3. **The checker gives a hint for records without a version.** If any of them does not fit its schema, one line in
   the summary says that they may be written for an older format, and links to the changes. It is not a problem and
   does not change the exit code. Results are left out, because of point 2.
4. **Losses are written down, and Git keeps the originals.**
   - A test fails if a fix for an old sample drops a value without saying so.
   - Someone who converts records from another format keeps the IDs and the original status, and lists what was
     left out and what was inferred. Approvals are never inferred (RULE-004).
   - The old records are committed first, and the change is a commit of its own. The old text can then be
     read or restored from the commit before it. The [guide](../../../packages/ai-spec/README.md#upgrade-or-convert-records)
     has the steps.
5. **Unknown fields stay an error,** and knowledge records get no place for a project's own fields yet.

A project can also keep its own format and describe it in the checker's configuration. Nothing is then converted.

## Alternatives

- **A command that upgrades records.** Three fixes in eight releases do not justify one, and all three need
  facts that only a person has, such as which version was approved.
- **Allow edits to a result's `schema_version`.** It would make an upgrade possible, but the fields that no longer
  fit would need edits too, and then the record is no longer what was written down at the time.
- **Check each result against the format it names.** It needs every old schema in the package, and most results
  name none.
- **Rely on Git alone to prevent loss.** It keeps the old text, but only if that was committed, and nobody looks for a
  value that they do not know is gone. So losses are also written down.
- **Require `schema_version`.** Every record without one would break, including all of this repository's results,
  which cannot be edited.
- **Add a `payload` to knowledge records.** It would hold what OpenApprentice's records lose, but that project does
  not use this format. Add it when a project that does needs it.

## What already follows this

- `ai-spec-check` gives the hint, and the contract tests enforce points 2 and 4 for released samples.
- The checker does not detect a value that a project's own change drops.

## Consequences

- Old results stay valid, so evidence is not lost in an upgrade.
- A stricter rule for results takes effect only as checks are run again. Until then, old results fit but may no longer
  count.
- Upgrading by hand takes longer if a later format breaks many records. A tool can be reconsidered then.

## Open question

- From 1.0, how many earlier versions should the checker support? ADR-018 asks this too.
