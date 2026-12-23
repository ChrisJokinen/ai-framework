# Checker configuration examples

Two real projects with different formats. Neither project uses `ai-spec-check`; these files
were written here to show that it can read them without changing their layout.

| File | Project | Records |
| --- | --- | --- |
| [`openapprentice.yaml`](openapprentice.yaml) | Software | YAML |
| [`secondstart.yaml`](secondstart.yaml) | Program blueprint, no application code | Markdown tables |

Each project's own checker also enforces rules that are specific to it, which these do not
replace:

- **OpenApprentice:** built features have no open blocking question, non-blocking questions
  state a default, and accepted divergences have a valid revisit condition.
- **SecondStart:** a requirement based on "Owner direction" must name a working position.
