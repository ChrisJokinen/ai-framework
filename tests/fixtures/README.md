# Fixtures

## Schema cases

Each `*.cases.json` file holds `valid` records and `invalid` cases. An invalid case names a
valid `base` and one `change` to it, written as a JSON merge patch in which `null` removes a
field. Because the base is valid, the change must be what causes the rejection.

## Checker cases

`checker.cases.json` holds one small clean project, and cases that each change some of its files
(`null` removes one). `errors` and `warnings` list every expected finding as a code and location,
so an extra finding fails the test too. `config_change` merges changes into the configuration,
replacing lists whole.

## Released formats

`released/` holds one file for each release, with its schemas and valid sample records. These files
never change. The contract tests require each sample to fit the current schemas, or to have a fix in
`released/fixes.json` that makes it fit. If the fix drops or replaces a value, its `loses` says which and why.

- **If your schema change breaks a sample**, add the fix there and describe it in
  [`schemas/README.md`](../../schemas/README.md). A sample result may not need a fix: see [when a rule for results
  must change](../../schemas/README.md#when-a-rule-for-results-must-change).
- **If you are preparing a release**, set the new version first, then run
  `python3 tests/store_release.py`. The tests fail until the release is stored, and until the install commands in the
  [guide](../../packages/ai-spec/README.md) name the new version.

## Mapped records

`mapped/` shows records from two real projects expressed in the framework schemas. Neither
project uses these schemas; the mapping was written by hand.

| File | Project | Source format |
| --- | --- | --- |
| [`openapprentice.json`](mapped/openapprentice.json) | Software | YAML |
| [`secondstart.json`](mapped/secondstart.json) | Program and policy blueprint, no application code | Markdown tables |

Each project owns its records and their layout; neither is a framework format. Each file records
the source revision, the source text, and what could not be mapped. Source IDs are kept. These few records show
that the schemas can hold them, not that either project is fully compatible. For all of OpenApprentice's records,
see [its compatibility page](../../docs/ai-spec/openapprentice-compatibility.md). The SecondStart content is a proposal, not approved policy.

The OpenApprentice file has one sample of each type of record, and these:

- **Traceability:** FEATURE-046 linked to its rules, code, and tests.
- **An older feature:** FEATURE-004, with no criteria, and rule links that OpenApprentice marks as inferred.
- **A feature with a result:** FEATURE-033. `written_here` holds a check and a real test result that were
  written for this sample. They are not OpenApprentice records.
- **Verification report:** what one session reported for that feature, including 19 skipped tests. A
  skip is a missing reading, not a pass. The report is not a `verification-result` record, because it does
  not name the commit or the versions it tested. The feature's sandbox test skipped in that run, and running
  the examples separately in the pinned image does not change that result.

In that file, these lists say how sure each value is, and tests fail if one is incomplete:

- **`unmapped`:** each source field whose value was not kept.
- **`inferred`:** each value that the source does not state, with the reason. An approval is never inferred.
  An inferred link also says `confidence: inferred`, so a report does not count it.
- **`framework_words`:** fields whose values are always the framework's own words, such as `kind`.

Every other value is stated in the source, in the field that `fields` gives for it.
