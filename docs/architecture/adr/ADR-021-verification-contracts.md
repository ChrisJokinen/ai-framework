# ADR-021: Verification contracts

- Status: Accepted
- Decision date: 2026-12-24

## Context

A feature says what must be true, and tests give some evidence of it. Nothing in the format connects
the two, or says how a check works and what a pass would show. ADR-012 calls for formal contracts and
leaves their contents open.

In OpenApprentice, the one known project with acceptance criteria:

- All 201 criteria, in 32 features, have an ID such as `AC-1` and are written as given, when, and
  then. The IDs repeat between features.
- Tests are linked to whole features. Which criterion a test covers appears only in code
  comments, if anywhere.
- Some criteria cannot be tested by running code. FEATURE-046 AC-6 needs the developer to read a
  review record.

Before this decision, the schema and checker accepted two criteria with the same ID, and a check
result of `banana`, because both sat in `payload`, which was not checked. A `verified_by` link could
name only a file.

## Decision

### Criteria

1. **Any envelope record may have a `criteria` list.** Each criterion has an `id` and either a
   `statement`, or `given`, `when`, and `then`. BDD wording is never required.
2. **A criterion ID is unique within its record and never reused there.** Elsewhere it is written
   `FEATURE-046#AC-4`, or `FEATURE-046@2#AC-4` for one version. It has no version of its own.
   Changing it is an edit to the record, so an approved record needs approval again (ADR-020).

### Links

3. **A link may name the `criteria` of its own record that it is about.** This works for
   any relationship type, so a criterion can have many tests and rules, and each of those many
   criteria:

   ```yaml
   relationships:
     - {type: verified_by, target: CHECK-012, criteria: [AC-3, AC-4]}
     - {type: constrained_by, target: BUSINESS-005, criteria: [AC-3]}
   ```

4. **A link without `criteria` does not say which ones it covers.** Tools must not assume all of them.
5. **`verified_by` may point to a file or to a `check` record.** A file is enough to say where a test
   is. A `check` is the contract, and a recorded result needs one
   ([ADR-022](ADR-022-verification-results.md)).

### Checks

6. **`check` is a new kind of record.** It has the usual ID, version, and approval, and its `payload`
   has these fields:

   | Field | Meaning | Required |
   | --- | --- | --- |
   | `method` | `test` runs something and compares the outcome; `analysis` uses a tool to examine it without running it; `review` has a person or agent read and judge it. Projects add their own as `namespace:method` | Yes |
   | `procedure` | The command or steps | Yes |
   | `passes_when` | What must be observed for a pass | Yes |
   | `required_evidence` | What a result must keep, such as counts for each state | Yes |
   | `preconditions` | What must be in place before it can run | No |
   | `limits` | What a pass does not show | No |
   | `affected_by` | The files whose change makes earlier results out of date (added by [ADR-023](ADR-023-out-of-date-results.md)) | No |

   Its test file, if any, is an `implemented_by` link. A check names no commit; each result names the
   commit and the versions it tested.

### Results

7. **A result has one of six states.** [ADR-022](ADR-022-verification-results.md) defines the record that
   holds them.

   | State | Meaning |
   | --- | --- |
   | `passed` | It finished, and `passes_when` was met |
   | `failed` | It finished, and `passes_when` was not met |
   | `inconclusive` | It finished, but what was observed does not settle it |
   | `errored` | It started, but broke before giving an answer |
   | `blocked` | It could not start, because a precondition was not met |
   | `skipped` | It was not run for any other reason, which must be stated |

   Only `passed` counts as a pass. "Missing" and "unknown" are not states: a check with no result
   simply has none, and coverage reports say so.
8. **A pass is not compliance.** The most a tool may report is that every linked check passed.
   Whether a criterion is `met`, `not_met`, or `undetermined` is a separate judgment that names who
   made it, the results it rests on, and why. Its record comes with AF-B13.

### Checker

`ai-spec-check` applies these rules to every set that uses the envelope schema:

| Problem | Result |
| --- | --- |
| Two criteria with the same ID in one record | Error |
| Link names a criterion that its record does not have | Error |
| Reference such as `FEATURE-046#AC-9` to a criterion that does not exist | Error |
| `verified_by` names a record that is not a `check`, even one of a project's own kinds | Error |
| `supersedes` names a single criterion; it replaces whole records | Error |
| Criterion that no `verified_by` link names | Counted in the summary; not a problem |

The last is coverage information. Whether it should block a merge is up to each project ([ADR-027](ADR-027-evidence-gates.md)).

A criterion of an older version, such as `FEATURE-046@1#AC-4`, is not looked up. The reference gets the
usual version warning (ADR-015).

## What already follows this

- The envelope has `criteria`, on records and on links, and the `check` kind.
- `ai-spec-check` reports everything in the table.
- All 201 OpenApprentice criteria fit the schema unchanged. FEATURE-046's six are kept as a fixture.

A made-up state is an error in a `verification-result` record (ADR-022), but not in a project's own
report format. No project uses `criteria` or `check` records yet.

## Alternatives

- **Write the check inside the criterion.** Everything is in one place, but adding a test would edit
  an approved feature, and a check shared by several features would be copied into each.
- **Let the check name the criteria it covers.** Features would not change, but links would be written
  on a different side from every other type (ADR-016).
- **Make every criterion a record of its own.** No new syntax, but OpenApprentice would have 201 more
  records, each needing a project-wide ID.
- **Require a `check` record for every test.** Consistent, but heavy for a project that only wants to
  say where its tests are.
- **Use only pass and fail.** Simple, but a test that never ran would have to be called one or the
  other.
- **Warn about every criterion without a check.** Harder to miss, but `--strict` would then fail any
  project that has just started writing criteria.

## Consequences

- A reader can go from a criterion to its checks, and from a check to every criterion it covers.
- A weakened check is visible: editing an approved one needs approval again.
- **Removing a `verified_by` link does not need approval again,** because ADR-020 leaves relationships
  out. It shows only in review and in the summary count.
- The schemas change, so the format version becomes 0.5. Records that fit 0.4 still fit.
- Projects that keep criteria in `payload` see no change until they move them to `criteria`.
- The checker cannot tell whether a criterion ID was reused, or whether a test really covers the criterion it is linked to.

## Open questions

- Who may judge compliance, and must it be someone other than the implementer? For reviews, see [ADR-026](ADR-026-reviewer-independence.md).
- Does a new version of a feature make its earlier results out of date? Settled in
  [ADR-023](ADR-023-out-of-date-results.md): yes.
