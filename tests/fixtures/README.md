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
`released/fixes.json` that makes it fit.

- **If your schema change breaks a sample**, add the fix there and describe it in
  [`schemas/README.md`](../../schemas/README.md).
- **If you are preparing a release**, set the new version first, then run
  `python3 tests/store_release.py`. The tests fail until the release is stored.

## Mapped records

`mapped/` shows records from two real projects expressed in the framework schemas. Neither
project uses these schemas; the mapping was written by hand.

| File | Project | Source format |
| --- | --- | --- |
| [`openapprentice.json`](mapped/openapprentice.json) | Software | YAML |
| [`secondstart.json`](mapped/secondstart.json) | Program and policy blueprint, no application code | Markdown tables |

Each project owns its records and their layout; neither is a framework format. Each file records
the source revision, the source text, and what could not be mapped. Source IDs are kept. These few records show that the schemas can hold them, not that either project
is fully compatible. The SecondStart content is a proposal, not approved policy.

The OpenApprentice file also holds two samples for later work on traceability and verification:

- **Traceability:** FEATURE-046 linked to its rules, code, and tests.
- **Verification report:** what one session reported for that feature, including 19 skipped tests. A
  skip is a missing reading, not a pass. The report is not a `verification-result` record, because it does
  not name the commit or the versions it tested. The feature's sandbox test skipped in that run, and running
  the examples separately in the pinned image does not change that result.

In that file, a record's `unmapped` lists each source field whose value was not kept. A test fails
if a value goes missing without being listed.
