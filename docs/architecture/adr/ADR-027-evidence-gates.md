# ADR-027: Evidence gates

- Status: Accepted
- Decision date: 2026-12-26

## Context

`ai-spec-check --report` gives each criterion a status (ADR-024), but before this decision nothing acted on it. In a copy of this
repository, we added a `failed` result for CHECK-003. The report showed AC-3 as `failing`, and
`ai-spec-check --strict --since origin/main`, which is what CI ran, still passed.

How much a project should block depends on when it asks. We applied today's checker to the seven pull requests
here from #22, the first with results, to #28:

| | At the first commit | When merged |
| --- | --- | --- |
| A criterion `failing` or `unsettled` | 0 of 7 | 0 of 7 |
| A criterion `out of date` | 7 of 7 | 3 of 7 |
| Any criterion not `passing` | 7 of 7 | 7 of 7 |

A result names the commit it tested, so it can only be recorded after the code is committed. "Everything must
pass" is thus a fair demand before a release, but would have stopped every one of these merges.

Two other projects already describe gates in their documents:

- **SecondStart** admits no participant until ten launch checks each have evidence, a date, and a named
  person who confirmed it. "An unanswered check counts as failed."
- **OpenApprentice** does not pass its verification gate if a criterion is covered only by skipped tests.

## Decision

### Gates

1. **A gate is a named list of what must hold, in the checker's configuration.** A project can have several:

   ```yaml
   gates:
     merge:
       - {in: [features], blocks: [failing, unsettled]}
     release:
       - {in: [features]}
   ```

2. **It applies only when asked for,** with `ai-spec-check --gate merge`. The option can be repeated. Without
   it, nothing changes. A name that the configuration does not have stops the run with exit code 2.
3. **Without `blocks`, only `passing` gets through.** A missing answer counts as a failure, and so does any
   status that a later version adds. With `blocks`, only the listed statuses are stopped.
4. **`where` limits a gate to some records,** as it does in `coverage`. For example,
   `where: {field: lifecycle, values: [approved]}` leaves out drafts. Records that are superseded, deprecated,
   or withdrawn are always left out.

### What is judged

5. **Each criterion is judged by its status in the report.** A gate never works out a different answer.
6. **A rule is judged by the criteria that cover it,** as in the report. The same goes for requirements and
   security requirements.
7. **A record without any criterion has the status `no criterion`,** which a gate can block like the others.
   This does not apply to checks, which have no criteria.
8. **A gate that finds nothing to judge is an error.** Otherwise a misspelled value in `where` would open it.

### Result

9. **Each blocked criterion is a problem with exit code 1,** with or without `--strict`. The message names the
   gate, the status, and the reason that the report gives:

   ```text
   FEATURE-001#AC-3 is failing, which the gate 'merge' blocks: CHECK-003: RESULT-029 failed [gate]
   ```

10. **An open gate is not an approval.** It says that the required evidence is there. A person still decides on
    the merge or the release (RULE-004).

### This repository

11. **CI runs `--gate merge`, which blocks `failing` and `unsettled`.** Before each release, the maintainer or
    their agent runs `--gate release`, which lets only `passing` through. It would have stopped `v0.5.0`,
    because AC-4 had no independent review.

## What this does for SecondStart

Its three requirements are met by records that already exist:

| Requirement | Record |
| --- | --- |
| Evidence, a date, and a named person | `summary`, `ran_at`, and `ran_by`, which every result must have |
| An unanswered check counts as failed | A gate without `blocks` |
| A passed check reopens when it stops being true | `out of date`, but only when a file or a specification changes |

It would have to write its launch checks as criteria, checks, and results first. They are now a table
without outcomes, which a gate cannot read. Facts that change outside the repository, such as a water
supplier's confirmation, follow [ADR-028](ADR-028-expiring-facts.md).

## What already follows this

- `ai-spec-check --gate` applies every point above, and the configuration format accepts `gates`.
- This repository has both gates, and its CI applies `merge`.

## Alternatives

- **Always apply the gates in the configuration.** Nobody can forget the option, but a merge and a release
  could not have different demands, and local runs would fail while the work is unfinished.
- **Let `--strict` block everything that is not passing.** No new setting, but upgrading would break CI for
  every project that uses `--strict` and has unfinished criteria.
- **One fixed gate for everyone.** Simpler, but the figures above show that no single choice suits both a merge
  and a release.
- **Require a percentage of passing criteria.** One failed safety check would be hidden by nine others.
- **Allow exceptions for single criteria, with a name and a reason.** This is useful when one criterion cannot
  pass yet, but an exception for `out of date` would also cover every later change. No project needs it yet.

## Consequences

- A failed check can no longer be merged unnoticed in a project that runs a gate in CI.
- A gate is only as good as the records. It does not see a criterion that nobody wrote.
- If a gate blocks `out of date`, a change to the code cannot be merged until its checks have run again.
- A problem that is already on the main branch also blocks changes that have nothing to do with it.
- A gate that nobody runs protects nothing, and a pull request can weaken a gate in the configuration. Both show
  only in review.
- Projects with their own record format cannot use gates until those records use the shared schemas.
- The record format does not change, and existing configurations keep working.

## Open questions

- Should there be exceptions for single criteria, and what would end them?
- Should a gate be able to judge only the criteria that a change affects? See AF-B20.
