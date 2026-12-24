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

## Mapped records

`mapped/` shows records from two real projects expressed in the framework schemas. Neither
project uses these schemas; the mapping was written by hand.

| File | Project | Source format |
| --- | --- | --- |
| [`openapprentice.json`](mapped/openapprentice.json) | Software | YAML |
| [`secondstart.json`](mapped/secondstart.json) | Program and policy blueprint, no application code | Markdown tables |

Each file records the source revision, the source text, and what could not be mapped. Source
IDs are kept. These few records show that the schemas can hold them, not that either project
is fully compatible. The SecondStart content is a proposal, not approved policy.
