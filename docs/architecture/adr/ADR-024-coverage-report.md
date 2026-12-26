# ADR-024: Coverage report

- Status: Accepted
- Decision date: 2026-12-26

## Context

The records now hold criteria, checks, and results, and the checker says which results are current (ADR-023).
It does not put them together. In copies of this repository we tried two changes, each run with
`ai-spec-check --strict`:

- We added a new, failed result for a check whose earlier result had passed. The run still passed. The summary
  said "13 passed, 1 failed, 1 inconclusive; 5 current", and did not say which criterion had just failed.
- We removed the link from a criterion to its check. The summary said "1 not linked to a check", but not
  which one.

It also does not say which rules nothing tests. Here, no criterion is linked to RULE-002 or RULE-004.
OpenApprentice has 31 rules, and no feature lists two of them, BUSINESS-015 and BUSINESS-016. Neither
project was told.

## Decision

### The report

1. **`ai-spec-check --report` prints the status of every criterion and every rule.** It covers records in
   the envelope format, and leaves out superseded, deprecated, and withdrawn ones. For example:

   ```text
   Criteria: 1 failing, 3 passing
     FEATURE-001 (draft)
       AC-1  failing      CHECK-001: RESULT-015 failed
       AC-2  passing      CHECK-002: RESULT-012 passed
       AC-3  passing      CHECK-003: RESULT-013 passed
       AC-4  passing      CHECK-004: RESULT-014 passed
   Rules: 2 of 4 have no criterion
     RULE-001  1 criterion: 1 passing
     RULE-002  no criterion
     RULE-003  3 criteria: 1 failing, 2 passing
     RULE-004  no criterion
   ```

2. **It reports and never judges.** It adds no problems or warnings and does not change the exit code.
   Blocking a merge is for gates ([ADR-027](ADR-027-evidence-gates.md)). "Passing" means that the checks passed, not that the criterion is
   met (ADR-021), and the report says so.
3. **The usual summary gets the counts without the option,** such as "4 criteria: 1 failing, 3 passing",
   instead of "0 not linked to a check".

### Criteria

4. **Each criterion has one status:**

   | Status | Meaning |
   | --- | --- |
   | `passing` | Every linked check has a current result, and the latest one passed |
   | `failing` | The latest current result of a linked check is `failed` |
   | `unsettled` | It is `inconclusive`, `errored`, `blocked`, or `skipped` |
   | `out of date` | A linked check has results for this criterion, but none is current. This includes "not known" |
   | `not run` | A linked check has no result for this criterion |
   | `file only` | It is linked to a test file but to no check, so no result can be recorded |
   | `not linked` | No `verified_by` link names it |

   With several checks, the worst one decides, in the order failing, unsettled, out of date, not run,
   passing. The report lists each check.
5. **Only what is stated counts.** These are shown but never counted as coverage:
   - a link or a result that names the whole record and not the criterion
   - a link whose `confidence` is `inferred`, `uncertain`, or `unknown`
   - a link to a check that is no longer in use, or that these records do not define
   - a result of a check that is not linked to the criterion
6. **The latest current result decides.** An earlier current failure is still mentioned, so a check that
   fails now and then does not look reliable. If the order is unknown because only dates were recorded, the
   worst result of that day counts.
7. **A criterion that no `implemented_by` link names is marked "no code linked".** This is separate from its
   status.

### Rules

8. **A rule is covered by the criteria that are linked to it** with `constrained_by` or `satisfies`, and by
   its own criteria. The report counts them by status. A rule with none is listed as `no criterion`.
   Requirements and security requirements are treated the same way.

## Not included

**Changed code that no feature mentions.** The backlog asks for it, and it is useful: in 6 of
OpenApprentice's last 20 merges, a changed code file was in no feature's list. But most of those files were
tests. The checker first needs a project to say which files are code, and that changes the configuration format.
It stays in AF-B16 as the next step.

**Projects with their own record format.** The report cannot know what their fields mean. They keep the
`coverage` setting, which checks that records of one set are named by another.

## Alternatives

- **Always print the whole report.** Nothing to remember, but OpenApprentice's 201 criteria would bury the
  problems.
- **Warn about each criterion that is not passing.** Harder to miss, but `--strict` would then block every
  project that is still writing checks, or has just changed its code.
- **Give one percentage.** Easy to compare, but it hides the difference between a failed check and one that
  was never written.
- **Count a pass even if a newer result failed.** This rewards running a check until it passes.
- **Require every current result to be a pass.** One failure caused by a broken test computer would count until
  the code changed.
- **Write the report to a file.** Easy to link to, but it would be out of date after the next commit, and the
  checker changes nothing in the project.

## Consequences

- One command answers which criteria have a current pass, which do not, and why.
- Rules that nothing tests become visible, even though some, such as RULE-004, may never have an automated test.
  A `review` check can cover those.
- A rule with only passing criteria can still be broken in ways that no criterion describes.
- The record format does not change.

## Open questions

- How does a project say which files are code? See the next step of AF-B16.
- Should a passing review by the author count the same as an independent one? No; see
  [ADR-026](ADR-026-reviewer-independence.md), which adds the status `not independent`.
