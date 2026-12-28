# OpenApprentice compatibility

[OpenApprentice](https://github.com/ChrisJokinen/OpenApprentice) is a separate project with its own `.ai-spec`
format. This page says how well its records fit the framework's provisional record format, version 0.8.

- **Version tested:** commit `510b8be`, on 2026-12-28.
- **Result:** its rules, features, questions, facts, conflicts, and work items fit without a change to the
  schemas or to `ai-spec-check`. Its verification reports do not.
- **What it does not mean:** OpenApprentice does not use these schemas, and nothing in its repository was
  changed. Its features, tests, and checks belong to it. AI Framework does not provide them.

A throwaway script converted all the records in a separate copy, and `ai-spec-check --strict` found no
problems. The script and its output are not kept here, because they would soon be out of date. The
[mapped samples](../../tests/fixtures/README.md#mapped-records) show ten of the records, and
the [checker configuration](../../examples/checker/openapprentice.yaml) reads the original files as they are.

## What was mapped

| Records | Count | Becomes |
| --- | --- | --- |
| Rules | 31 | `rule` or `security-requirement` |
| Features | 52, with 250 acceptance criteria | `feature`, with its criteria |
| Questions, facts, and conflicts | 92, 6, and 13 | Knowledge records |
| Work items | 31 | The project's own kind, `openapprentice:work-item` |
| Verification reports | 34 | Not mapped as results; see [below](#not-mapped) |

IDs are unchanged. If a feature or work item status has no exact match, the original is kept in `payload`.

## How sure each mapping is

### Stated

The value is in a field of the source.

- IDs, titles, statements, criteria, questions, and answers.
- Links from features to rules (208), to other features (89), to code (263), and to test files (133).
- Links from rules to the documents that support them (50).

### Inferred

The value was worked out. In the samples, `inferred` lists each one with the reason.

| Value | Why it is not certain |
| --- | --- |
| Rule links of the 12 oldest features (52) | OpenApprentice itself marks them `inferred` |
| Version `1` of the 40 detailed features | The source has no versions |
| Status `implemented` for `delivered` features | `delivered` also means merged |
| Status `unknown` for rules | The source does not say whether a rule is implemented |
| How certain a question or conflict is | The source uses a different scale, or none |
| The commit at which a fact was observed | The file gives one commit for all its facts |
| Which test covers which criterion (114 of 250) | Taken from the names of test functions, such as `test_ac1_…` |

An approval is never inferred. Only a person can give one ([RULE-004](../../.ai-spec/rules/foundation.yaml)).

### Not mapped

| In OpenApprentice | Why |
| --- | --- |
| Approval of the 40 detailed features | No field says who approved it, when, or which version. Free text sometimes does |
| Results in the 34 verification reports | None names the full commit it tested, and only one says who ran it. [A result must](../architecture/adr/ADR-022-verification-results.md) |
| Links from questions to the work that follows (104) | A knowledge record cannot link to a feature or work item |
| The question that settled a conflict (9), and the date (13) | A knowledge record has no field for either |
| Notes on facts (5) and the rules they relate to (2) | The same |
| An open question's default answer, and whether it blocks work | The same |
| A decision as a record | It is a document, so the link to it uses the project's own type |

These gaps stay open until a project needs one closed.

## What the report showed

The test files with criteria in their function names were run on Python 3.12 in a temporary container, selecting
those tests. All 418 passed. With the results recorded:

- **No criterion counts as passing.** The tests that ran are named after 114 of the 250 criteria, but the links
  between them are inferred, and [the report does not count an inferred
  link](../architecture/adr/ADR-024-coverage-report.md). If someone confirmed those links, 114 would pass.
- **The other 136 criteria have no check.** Some may well be tested, but no test function name says so.
- **A `merge` gate** that blocks failing and unsettled criteria passes. An unconfirmed link does not block it.
- **A `release` gate** blocks 262 items: all 250 criteria, and the 12 oldest features, which have no criteria.
  With the 114 links confirmed, it would block 148.

### A result that looked current but was not

At first, each check's `affected_by` listed the files that OpenApprentice records for the feature. One feature
lists a data file, but its tests also load the code that reads it. Breaking that code made the tests fail, but
after a change to it `ai-spec-check` still called the old result current. The tests of all 20 checks import
project files that were not listed.

Listing the whole source and test folders fixed this. See
[which files to list](../../packages/ai-spec/README.md#out-of-date-results).
