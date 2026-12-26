# ADR-022: Verification results

- Status: Accepted
- Decision date: 2026-12-24

## Context

ADR-021 defines checks and six result states. Before this decision, no record held a result. ADR-012 asks for one that
is never overwritten and is tied to the source and specification versions it tested.

In OpenApprentice, 26 work entries report what was tested:

- None names the commit that was tested.
- 11 report skipped tests, and none of those gives a reason for every one.
- Four were edited later. In two of them, the numbers of a later run replaced the earlier ones.

A project could have kept results as its own kind of envelope record. We tried that with
`ai-spec-check --strict`:

- Changing `failed` to `passed`, or deleting the result, was not reported, even with `--since`.
- The state `banana` was accepted.
- When the check moved to version 2, the old result that names version 1 got a warning. It was correct,
  and could only be silenced by rewriting it.

## Decision

### The record

1. **A result is a new type of record, `verification-result`, with its own schema.** An envelope record
   has a title, an implementation status, and an approval, and can be revised. A result has none of these.
2. **One record is one attempt at one check.** Running it again adds a record. All 1,087 tests of one
   run are one attempt.
3. **It has these fields:**

   | Field | Meaning | Required |
   | --- | --- | --- |
   | `id` | Its own ID, like any record | Yes |
   | `check` | The check and its version, such as `CHECK-012@2` | Yes |
   | `specifications` | The records it was tested against, with versions, such as `FEATURE-046@2` or `FEATURE-046@2#AC-4` | Yes |
   | `commit` | The full ID of the source commit tested | Yes |
   | `state` | One of the six states in ADR-021 | Yes |
   | `summary` | What was observed, or why there is no answer | Yes |
   | `ran_at` | Date or full timestamp | Yes |
   | `ran_by` | The person, tool, or agent | Yes |
   | `uncommitted` | What differed from the commit, if anything did | No |
   | `counts` | How many items ended in each state | No |
   | `environment` | Names and versions that matter, such as `php: 8.5.14` | No |
   | `output` | Where the full output is, with an optional `digest` | No |
   | `redacted` | What was left out because it is secret or personal, and why | No |
   | `corrects` | An earlier result that was recorded wrongly | No |

4. **Versions are always stated.** A check or specification needs a `version` before a result can name
   it. It need not be approved. The commit shows whether it was at the time.
5. **Results with `uncommitted` changes are allowed but counted separately.** Nobody can get that exact
   source back, so they are weaker evidence.
6. **Full output stays outside the record,** as in ADR-017. The project decides where and for how long.
   A result stays valid as a record when its output is gone.
7. **Record the results you rely on, not every run.** A project need not commit a file for each CI run.

### Never overwritten

8. **A recorded result is not edited or deleted.** `ai-spec-check --since` reports it as an error,
   comparing with the same commit as ADR-020.
9. **One edit is allowed: taking out secret or personal data.** `summary`, `environment`, and `output`
   may change if `redacted` is added or updated in the same edit. Nothing else may.
10. **A mistake is corrected by a new record that names the old one in `corrects`.** Running a check
    again is not a correction: an earlier failure stands beside a later pass.

### Checker

`ai-spec-check` applies these rules to every set that uses `schema: verification-result`:

| Problem | Result |
| --- | --- |
| State that is not one of the six, or a missing required field | Error |
| `check` names a record that is not a `check` | Error |
| `check`, `specifications`, or `corrects` names an undefined record | Error |
| `corrects` names a result of another check, the result itself, or forms a loop | Error |
| Result edited or deleted, with `--since` | Error |
| Result names a criterion that the record does not have at that version | Error |
| Result names a record that now states no version | Warning |
| Result names a record in another project, or a criterion of a record in a project's own format | One warning for the whole set |
| Result names an earlier version of a check or specification | Counted as out of date ([ADR-023](ADR-023-out-of-date-results.md)); not a problem |
| `output` file that does not exist | Not reported; output may be deleted |

The summary counts results in each state, leaving out corrected ones. A `failed` result is not a
problem for the checker. A project can block a merge with a gate
([ADR-027](ADR-027-evidence-gates.md)).

## What already follows this

- The `verification-result` schema and `ai-spec-check` apply every rule in the table.
- `--since` compares results as well as approved records.

No project keeps results in this format yet, so this has been tested only on sample records. The
OpenApprentice report in the fixtures cannot be converted: it does not name the commit or the versions
it tested, and those must not be invented.

## Alternatives

- **Make a result a kind of envelope record.** No new schema, but it needs a meaningless status, and the
  rules for editing an envelope record are the opposite of what a result needs.
- **Keep only the latest result for each check.** Fewer files, but a check that fails once in five runs
  would look reliable.
- **Reject results from uncommitted changes.** Stronger evidence, but agents usually test before they
  commit, so the runs that matter most would go unrecorded or name a commit that was not tested.
- **Read test reports such as JUnit XML directly.** No typing, but they do not name the check, the
  specification, or the commit. A tool could later turn them into results.
- **Forbid every edit.** Simpler, but a leaked password could then only be removed by breaking the rule.

## Consequences

- "Passed" can be traced to a commit, a version of the check, and a version of the specification.
- An old result stays correct when a check changes. [ADR-023](ADR-023-out-of-date-results.md) says when
  it is out of date.
- Two results with only a date have no known order within that day. Use a full timestamp if it matters.
- A record that a result names must be kept, even a draft. Mark it `withdrawn` instead of deleting it, and
  give a draft a new version before removing one of its criteria.
- A result recorded against the wrong check cannot be corrected with `corrects`, because that would also
  let a pass of one check hide a failure of another.
- Squashing or rebasing can remove the tested commit from history. Its results are then "not known"
  to be current (ADR-023).
- Redacting a file does not remove the data from Git history.
- A result edited before it reaches the compared commit, such as within one pull request, is not
  reported.
- The checker cannot tell whether a result is true, or whether it holds everything the check's
  `required_evidence` asks for.
- The new schema is part of format version 0.5.

## Open questions

- When does a result become out of date? Settled in [ADR-023](ADR-023-out-of-date-results.md).
- Should a tool write results automatically from a test run?
