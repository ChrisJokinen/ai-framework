# ADR-023: Out-of-date results

- Status: Accepted
- Decision date: 2026-12-26

## Context

A verification result (ADR-022) stays true of the commit it tested. Nothing says whether it still tells you anything
about the code you have now.

This repository has seven results, from the trial in `.ai-spec/results`. In a copy, we changed
`history.py`, the checker's file that runs Git, and committed it. That could affect three of the four
checks, but `ai-spec-check --strict` still reported "6 passed" and nothing else.

We compared three ways to tell, using past merges:

- **Any new commit makes a result out of date.** Of the 16 merges since the checker was added, 4 changed
  nothing in its code, its schemas, or its packaging. The results would have been thrown away each time.
- **Use the feature's `implemented_by` links.** The trial feature links only `checker.py` and misses
  `history.py`. The link is true, but it was not written as a complete list.
- **List the files that matter.** In OpenApprentice, whose traceability matrix lists files for each of 44
  features, a merge changed a listed file for 6 features on average, and never for more than 20.

## Decision

### Three answers

1. **Every result is `current`, `out of date`, or `not known`.** This is worked out each time and never
   written into the result, which cannot be edited. It is separate from the state: a result can be
   `passed` and out of date, and that is not a failure.

   | Answer | When |
   | --- | --- |
   | Out of date | The check, or a specification the result names, now has another version |
   | Out of date | A file the check lists in `affected_by` differs between the tested commit and the current one |
   | Not known | None of the above, but something could not be compared: the check has no `affected_by`, a listed file is not in Git, or is a link to a file that is not listed, the tested commit is not available locally, the result has `uncommitted` changes, or it names a record or criterion that was not checked |
   | Current | Everything was compared, and nothing differs |

2. **A check lists the files that affect it, in a new optional field, `affected_by`:**

   ```yaml
   payload:
     method: test
     affected_by: [packages/ai-spec/src/, schemas/, pyproject.toml]
   ```

   Each entry is a file, a folder, or a pattern such as `src/**/*.py`. The list belongs to the check, so
   changing it in an approved check needs approval again (ADR-020).
3. **A new version of a specification makes its earlier results out of date,** even if the criterion that
   was tested reads the same. This answers the open question in ADR-021.
4. **Files are compared by content.** Undoing a change makes a result current again. The order of commits
   and the age of a result do not matter.

### Tools and environment

5. **Tool changes count when they are in a listed file,** such as a lock file, a Dockerfile, or a CI
   workflow. `environment` is not compared: the computer running `ai-spec-check` is usually not the one
   that ran the check.
6. **Nothing expires by date.** The exception is a result about a fact outside the repository, or one
   that states its own last day ([ADR-028](ADR-028-expiring-facts.md)).

### Checker

| Problem | Result |
| --- | --- |
| `affected_by` entry matches nothing | Error, because a misspelled entry would never notice a change |
| `affected_by` entry is outside the project, or is an absolute path | Error |
| Result is out of date or not known | Counted in the summary; not a problem |
| Check has results, but none is current | One line in the summary with the reason; not a problem |

The first rule does not apply to a check that is superseded, deprecated, or withdrawn. Only committed files
are compared, using the local Git history. Without Git the answer is "not known", and the rest of the
checks still run.

A project can block a merge on out-of-date results with a gate ([ADR-027](ADR-027-evidence-gates.md)).

## What already follows this

- The envelope has `affected_by`, and `ai-spec-check` applies every rule above.
- The four checks in this repository list the files that affect them.

## Alternatives

- **Any new commit makes a result out of date.** Nothing to maintain and never misses a change, but a
  spelling fix discards every result. A project can still choose this by listing `**`.
- **Use `implemented_by` links.** No new field, but a link written to help readers would silently decide
  which evidence counts. The trial's own link was incomplete.
- **List the files in each result.** It records what mattered at the time, but the list is repeated in
  every result and is never approved.
- **Mark results as expired in the file.** Easy to read, but results are never edited, and someone would
  have to remember to do it.
- **Warn about each out-of-date result.** Harder to miss, but `--strict` would then fail almost every
  change to the code until its checks were run again.
- **Expire results after a number of days.** Simple, but the checker would give a different answer
  tomorrow for the same files.

## Consequences

- A reader can see which passes still apply, and why the others do not.
- **"Current" is only as good as the list.** A file missing from `affected_by` can change unnoticed. The
  checker cannot tell that it is missing.
- A shallow clone gives "not known" for most results. In GitHub Actions, use `fetch-depth: 0`.
- Squashing or rebasing can remove the tested commit, and its results then become "not known".
- A draft check or feature that is edited without a new version does not make its results out of date.
- A change that is not committed yet is not noticed.
- An older result often goes out of date when a newer one replaces it. That is expected, and only checks
  with no current result get a line of their own.
- The schemas change, so the format version becomes 0.6. Records that fit 0.5 still fit.

## Open questions

- Which criteria have no current pass? See AF-B16.
- Which checks should be run again for a given change? See AF-B20.
