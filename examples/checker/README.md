# Checker configuration examples

Two real projects with different formats, read without changing their layout. SecondStart runs
`ai-spec-check` in its CI with its own copy of its configuration, which may differ from this one.
OpenApprentice does not use it; [its compatibility page](../../docs/ai-spec/openapprentice-compatibility.md) says how
well its records fit the framework format.

| File | Project | Records |
| --- | --- | --- |
| [`openapprentice.yaml`](openapprentice.yaml) | Software | YAML |
| [`secondstart.yaml`](secondstart.yaml) | Program blueprint, no application code | Markdown tables |

OpenApprentice's own checker also enforces rules that this configuration does not: built features have no open blocking question, non-blocking questions
state a default, and accepted divergences have a valid revisit condition.
