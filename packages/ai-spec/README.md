# `packages/ai-spec`

Reading, checking, and linking logic for `.ai-spec` artifacts.

Current state: **`ai-spec-check` is implemented and provisional.** Migration and
transformation are not. The public `.ai-spec` standard is not finalized.

## `ai-spec-check`

A local command that checks the structure of a project's specification records. It reads
files and changes nothing, uses no network, and calls no AI provider.

It needs Python 3.10 or newer:

```bash
uv tool install git+https://github.com/ChrisJokinen/ai-framework
# or: pipx install git+https://github.com/ChrisJokinen/ai-framework

ai-spec-check                       # uses .ai-spec/checker.yaml in the current folder
ai-spec-check path/to/project --config path/to/checker.yaml
```

| Exit code | Meaning |
| --- | --- |
| 0 | No problems found. There may still be warnings. |
| 1 | Problems found |
| 2 | The check could not run, for example because the configuration is invalid |

## Configuration

The configuration describes where your records already are, so you keep your own layout,
IDs, and vocabulary. A small one:

```yaml
version: "0.1"
sets:
  rules:
    files: [.ai-spec/rules/*.yaml]
    records: rules                      # the list inside each file
    id: {field: id, pattern: 'RULE-\d{3}'}
    paths: [{field: evidence}]          # files, with an optional #heading
  features:
    files: [.ai-spec/features/*.yaml]   # one record per file
    id: {field: id, pattern: 'FEATURE-\d{3}'}
    references: [{field: applicable_rules, to: [rules]}]
mentions:
  - {files: ["docs/**/*.md"], sets: [rules, features]}
links: {files: ["docs/**/*.md"]}
```

| Option | Checks |
| --- | --- |
| `sets.*.id` | IDs are well formed and unique across all sets |
| `sets.*.references` | Named IDs exist |
| `sets.*.paths` | Named files and Markdown headings exist inside the project |
| `sets.*.fields` | Fields are present and use the allowed values |
| `sets.*.schema` | Records fit a framework schema or your own |
| `coverage` | Every record of one set is referenced by another |
| `registered_files` | Every file in a folder is listed in a register |
| `numbered_sections` | Citations such as `E023 §9` match a numbered heading |
| `mentions` | IDs written in documents are defined |
| `links` | Relative Markdown links and their headings resolve |

Records can be YAML, JSON, or Markdown tables (`table: [column, ...]`). Every option is
described in the [configuration schema](../../schemas/ai-spec/checker-config.schema.json),
and there are two [complete examples](../../examples/checker/README.md). Quote patterns that
contain `*` or a backslash with single quotes.

## What a result means

- A file that cannot be read, a pattern that matches no files, or a table that has lost a
  column is a problem, never a silent pass.
- Things it could not check, such as external links and non-Markdown locators in evidence
  fields, are listed as `unchecked` warnings. External links in documents are not checked or
  listed.
- Passing means the records are consistent. It does not mean that a rule is right, that the
  evidence supports it, or that the software meets it.
