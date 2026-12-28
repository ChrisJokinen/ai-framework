# ADR-029: Removed and inferred links

- Status: Accepted
- Decision date: 2026-12-28

## Context

AF-B15 asks for links between requirements, components, tests, and changes. Most of it exists: ADR-016 defines
the types, allows many links in both directions, and lets a link say how sure it is. A link to a file or record
that is gone is an error.

We tested its acceptance criteria on copies of this repository and OpenApprentice, each with
`ai-spec-check --strict --since`. Before this decision, three changes went wrong:

| Change | Result |
| --- | --- |
| Delete the link from a criterion to a check that fails | `--gate merge` goes from blocked to open, and the run passes. So does marking the link `inferred` |
| Delete the only link from a feature to its code | The run passes, and the report says "Changed code: none" |
| In OpenApprentice, delete a test file and name an unrelated test in its place in the traceability matrix | The run passes, and nothing mentions the feature that lost its test |

Deleting only the file is an error, so deleting its link as well is the easy way to make the error go away.

Projects with their own format have another gap. OpenApprentice's matrix gives a row a `confidence`, and its
scale includes `inferred` and `unknown`. We marked its 22 rows that have a confidence as `inferred`. The report did not
change: their code still counted as linked.

Removing links is rare. Of the 43 OpenApprentice merges that could have removed one, 32 changed links and only 1
removed any: 9 links to a file that had been split into a folder. This repository has done it once, by linking the
folder instead of one file.

## Decision

### Removed links

1. **With `--since`, the report lists the links that the change removed.** These are links that counted at the
   earlier commit and no longer do, because they were deleted or are now marked `inferred`, `uncertain`, or
   `unknown`:

   ```text
   Removed links: 2
     FEATURE-001#AC-1  verified_by CHECK-001
     FEATURE-005  tests: tests/unit/test_providers.py
   ```

   It covers `implemented_by`, `verified_by`, `constrained_by`, and `satisfies` in envelope records, and the
   `linked_by` fields of other records. The usual summary gets the count.

   A link is not listed if the record now links a folder that contains the file, or if the record itself was
   superseded, deprecated, or withdrawn.
2. **This list never judges,** as in ADR-024. Links are often removed for good reasons.
3. **A removed link to a check still counts for the change that removes it.** The criterion is judged as if the
   link were there, and the report says so. The gate uses the same status, so removing the link to a failing check
   no longer opens it:

   ```text
   AC-1  failing      CHECK-001: RESULT-900 failed (this change removes the link)
   ```

   This applies only if the check has a result for the criterion, and it never improves the status. A gate also
   looks at the status without the removed link, so that a kept link cannot hide a worse answer.
4. **To replace a check, mark the old one `superseded`, `deprecated`, or `withdrawn`.** Its links then stop
   counting, as they do today. That leaves a record that a reviewer can see.

### Inferred links in a project's own format

5. **`linked_by` can say which rows are in doubt:**

   ```yaml
   linked_by:
     - {in: traceability, field: code, name: feature, doubt: {field: confidence, values: [inferred, unknown, conflicting]}}
   ```

   Such a link is shown but not counted, as in envelope records. The project keeps its own words.

### What stays as it is

6. **A component is a file or a folder.** No new kind of record is added. OpenApprentice links folders such as
   `src/open_apprentice/providers/`, and no known project keeps records of components.
7. **Links to changes belong to AF-B17,** which defines what a change record is. Until then, `--since` compares
   commits.
8. **The record format does not change, and the configuration version stays "0.1".**

## What already follows this

- `ai-spec-check` applies every point above, and the configuration format accepts `doubt`.

No known project uses `doubt` yet, so it has been tested only on samples and a copy of OpenApprentice.

## Alternatives

- **Make every removed link a warning.** Harder to miss, but `--strict` would block a file that is split or a test
  that is replaced, until someone writes an exception that is useless after the merge.
- **Only list removed links.** Simpler, but the gate would still open, and nobody has to read the report.
- **Let the merge gate block `not linked`.** This works today, but it also blocks every criterion whose check is not
  written yet.
- **Suggest where a missing file moved to.** Git can often tell, but the missing file is already an error. In
  OpenApprentice, the one linked file that disappeared was split, not moved.
- **Check links to single functions, such as `tests/test_cli.py#test_help`.** This needs a parser for each
  language. The checker already warns that it did not check them, and no known project has any.

## Consequences

- A change can no longer pass a gate by dropping the link to a failing check, if the gate runs with `--since`.
- Only links to checks are kept. Removing the link from a criterion to a rule can still open a gate that judges
  only rules. It is listed, and a gate that also judges features still sees the criterion.
- After the merge, the removed link is no longer seen. The protection is for the change itself.
- It does not stop someone who retires the check or the feature, or weakens the gate. Both still show only in review.
- Someone who corrects a link to the wrong check may be blocked by its failure, and must retire the check, run it
  again, or merge without the gate.
- Version 0.7.0 and older do not know `doubt` and refuse the configuration, with exit code 2.
- AF-B15 is then done. AF-B19 can follow the same links to find what a change affects.
