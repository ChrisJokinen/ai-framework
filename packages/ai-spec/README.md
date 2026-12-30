# `packages/ai-spec`

Reading, checking, and linking logic for `.ai-spec` artifacts.

Current state: **`ai-spec-check` is implemented and provisional.** Migration and
transformation are not. The public `.ai-spec` standard is not finalized.

## `ai-spec-check`

A local command that checks the structure of a project's specification records. It can also read recorded
check results, report the status of each acceptance criterion, and apply gates. It runs no checks itself. It reads
files and changes nothing, uses no network, and calls no AI provider.

It needs Python 3.10 or newer:

```bash
uv tool install git+https://github.com/ChrisJokinen/ai-framework@v0.10.0
# or: pipx install git+https://github.com/ChrisJokinen/ai-framework@v0.10.0

ai-spec-check                       # uses .ai-spec/checker.yaml in the current folder
ai-spec-check path/to/project --config path/to/checker.yaml
ai-spec-check --strict              # also fail on warnings; recommended for CI
ai-spec-check --since origin/main   # also catch edits to approved records and results
ai-spec-check --report              # also list the status of every criterion and rule
ai-spec-check --gate merge          # also apply a gate, which blocks criteria by their status
ai-spec-check --as-of 2027-03-01    # judge which results have expired on that day, not today
```

| Exit code | Meaning |
| --- | --- |
| 0 | No problems found. Without `--strict`, there may still be warnings. |
| 1 | Problems found, including anything a gate blocks, or unaccepted warnings with `--strict` |
| 2 | The check could not run, for example because the configuration is invalid or `--since` has no history to compare with |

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
| `sets.*.id` | IDs are well formed, unique across all sets, and free of spaces and `/ # @ :` |
| `sets.*.references` | Named IDs exist in the allowed sets, at the version named. With `paths: true`, values containing `/` are checked as files |
| `sets.*.paths` | Named files and Markdown headings exist inside the project |
| `sets.*.fields` | Fields are present and use the allowed values |
| `sets.*.schema` | Records fit a framework schema or your own. With `document-envelope`, [relationships](#relationships) are checked too, with `knowledge-record`, [evidence](#evidence), and with `verification-result`, [results](#results) |
| `coverage` | Every record of one set is referenced by another. `where` limits it to some records; `with` also requires a value in a second field |
| `code` | Nothing by itself. It says which files are code, so that the [report](#code-that-no-record-names) can list those that no record names |
| `registered_files` | Every file in a folder is listed in a register |
| `numbered_sections` | Citations such as `E023 §9` match a numbered heading |
| `numbered_sections.marker` | Every use of a symbol such as `§` is a complete citation, so shorthand like `E010 §6, §99` is reported |
| `mentions` | IDs written in documents are defined. `^` and `$` in an ID pattern mean the start and end of an ID here |
| `links` | Relative Markdown links and their headings resolve |

Records can be YAML, JSON, or Markdown tables (`table: [column, ...]`). Every option is
described in the [configuration schema](../../schemas/ai-spec/checker-config.schema.json),
and there are two [complete examples](../../examples/checker/README.md). Quote patterns that
contain `*` or a backslash with single quotes. To use one file list in several places, name it
with a YAML anchor (`files: &documents [...]`) and repeat it as `files: *documents`.

### Fields that are never found

A configured field that appears in no record is a problem, because a misspelled name would
otherwise switch its check off. If the field really can be absent everywhere, add
`optional: true`.

### Files that nothing reads

If a folder has YAML or JSON records and also other such files that no setting matches, the summary names those files.
A record in `5.yml` is easy to miss beside `*.yaml`. It is not a problem. List a file under `exclude` if it belongs there,
such as a template. The project's top folder is left out, and so are folders without any matched record.

### Markdown tables

Tables are read as GitHub shows them, so the `|` at the start and end of a row is optional. If a record could be missed,
the file is reported as `unreadable`, with the line:

| Problem | Fix |
| --- | --- |
| A blank line, a comment, or other text splits the table, so later rows are not in it | Move it above or below the table |
| Text comes directly after the table, which makes it a row | Add a blank line before it |
| Another table comes directly after the table | Add a blank line between them |
| The line below the header does not fit it | Give it one cell of dashes for each column |
| A comment is never closed | Add `-->` |

This covers only tables that have the columns you configured. Rows cut off from their table are looked for up to the next
heading or table, and only if they start with `|`. Tables and rows inside a comment or code block are ignored, as on
GitHub.

### Parallel changes

Git can merge two branches without a conflict and still leave the records wrong: both added the same new ID, or one
renamed an ID that the other links to. The checker reports this, but only once both changes are together.

- **Run the checker on the main branch too,** not only on pull requests.
- **To find out before merging,** require branches to be up to date. GitHub has a branch protection setting for this.
- **Do not store a "next free ID".** Two branches can take the same one. Look at the records instead.

**`merge-conflict`** means that Git left a marker such as `<<<<<<< HEAD` in a file. The file is not read until
the merge is finished, because rows after a marker in a Markdown table would otherwise vanish without a word. Markers
inside a code block are fine.

### Format versions

With any framework schema, a record's `schema_version` is
checked too:

- **`older-format`:** the record is written for an earlier version and has problems that a format
  change may explain. The message links to the list of changes.
- **`unsupported-version`:** this release does not know the version, so the record's contents were not
  checked. Upgrade the checker or correct the version.

A record without `schema_version` is checked against the current format. If any such record does not fit its
schema, the summary has one line that says how many, and links to the changes. It is a hint, not a problem.

#### Upgrade or convert records

Nothing rewrites your records: you change them, and Git keeps the old text. Follow
[ADR-030](../../docs/architecture/adr/ADR-030-upgrades-and-conversions.md):

1. **Commit everything first.** Git can only bring back what was committed. If the originals are not in Git, such as
   a spreadsheet, add a copy.
2. **Change the records in a commit of their own.** The [schema notes](../../schemas/README.md) say what changed in
   each format. Leave recorded results alone: they always still fit.
3. **Compare before you commit.** `git diff HEAD` shows every value that is gone, staged or not.
   `ai-spec-check --since HEAD` reports edits to approved records and results, but not other lost values.
4. **Write down what is lost.** If you convert from another format, keep the IDs and the original status. List what
   you left out, what you inferred, and the commit that has the originals. Never infer an approval.

To get old text back, use the commit from before the change:

```bash
git show <commit>:<path>                # read the old file
git restore --source=<commit> <path>    # replace the whole file with it
```

`git restore` also discards later edits to that file, so commit or copy those first. In a shallow clone, fetch the history
first with `git fetch --unshallow`.

### Relationships

If a set uses `schema: document-envelope`, its `relationships` are checked without further
configuration. [ADR-016](../../docs/architecture/adr/ADR-016-relationship-types.md) lists the types
and what each may point to.

| Code | Problem |
| --- | --- |
| `bad-target` | The target is the wrong kind of record, or a file where a record is needed, or the reverse |
| `duplicate-link` | One record has the same type and target twice |
| `self-link` | A record links to itself |
| `link-loop` | `depends_on`, `derived_from`, or `supersedes` links lead back to where they started |

Targets and `evidence` must also exist. Give each set of linked records an `id`, or the checker
cannot find them. If you list `relationships.target` under `references`, that entry decides where
targets may be, and needs `paths: true` to allow files.

A link to a record in your own format gives an `unchecked` warning if the type needs a certain kind
of record, because the checker cannot tell what kind it is.

### Criteria and checks

A record in the same sets can list `criteria`, and a `verified_by` link can say which of them a file or
`check` record covers. [ADR-021](../../docs/architecture/adr/ADR-021-verification-contracts.md) has the
rules, and the [getting-started guide](../../docs/ai-spec/getting-started.md) has an example.

| Code | Problem |
| --- | --- |
| `duplicate-criterion` | One record has two criteria with the same ID |
| `unknown-criterion` | A link, or a reference such as `FEATURE-046#AC-9`, names a criterion that does not exist |

The summary counts the criteria in each [status](#coverage-report). None of them is a problem, even with
`--strict`. A link that does not say which criteria it covers does not count. Being linked to a check
does not mean that the check ran or passed.

### Approval

The same sets are checked for approvals that no longer hold, using the rules in
[ADR-019](../../docs/architecture/adr/ADR-019-record-versions-and-approval.md).

| Code | Problem |
| --- | --- |
| `approval-mismatch` | The approval is for a different version of the record |
| `still-approved` | An approved record supersedes one that is still approved |
| `not-replaced` (warning) | A record is `superseded`, but no record supersedes it |
| `retired-target` (warning) | A record in use links to one that is superseded, deprecated, or withdrawn |

To limit who may approve, list the names in the set:

```yaml
fields:
  approval.approved_by: { values: [Sam Lee, Program board], optional: true }
```

The checker cannot tell whether that person really approved.

### Edits to approved records

`--since` names a commit, branch, or tag. Each record that was approved when your branch split off from
it is compared with the current files, using the rules in
[ADR-020](../../docs/architecture/adr/ADR-020-edits-to-approved-records.md). This needs Git, and covers
sets that use `schema: document-envelope`.

| Code | Problem |
| --- | --- |
| `edited-after-approval` | The text changed without a new version or a renewed approval |
| `approved-record-missing` | An approved record was deleted or given another ID |
| `not-compared` (warning) | The earlier record could not be read |

- **For a typo**, ask the approver to confirm the new text, then update `approved_at`. If it was
  approved the same day, include the time.
- **For a change in meaning**, give the record a new `version` and set it back to `draft`, without the
  approval.
- **Changes to `status`, links, and the lifecycle fields** are not edits.
- **Earlier files are read with the configuration of that time**, even if it was renamed since. If the
  configuration is kept outside the project, or did not exist yet, the current one is used and the
  summary says so.

In CI, download the full history. With GitHub Actions:

```yaml
- uses: actions/checkout@v7
  with:
    fetch-depth: 0
- run: ai-spec-check --strict --since origin/main
```

### Evidence

If a set uses `schema: knowledge-record`, each evidence `source` and `supersedes` is checked without
further configuration, using the rules in
[ADR-017](../../docs/architecture/adr/ADR-017-evidence-and-provenance.md).

- **A missing file or heading is a warning** (`missing-source` or `missing-heading`), because the
  evidence may have been read at an older commit.
- **An undefined record is an error** (`unknown-id`). Write `./notes.md` for a file in the top folder.
- **A record may not supersede itself**, directly (`self-link`) or through others (`link-loop`).
- **URLs are not opened.** The summary says how many there were.
- **People are not checked.** With `method: ask`, the source is a person or role.

The checker does not look for passwords, keys, or personal data. Use a dedicated secret scanner.

### Results

If a set uses `schema: verification-result`, each record is one attempt at one check, following
[ADR-022](../../docs/architecture/adr/ADR-022-verification-results.md). Add a record for each result you
rely on; not every CI run needs one.

| Code | Problem |
| --- | --- |
| `bad-target` | `check` names something other than a `check` record, or `corrects` names a result of another check |
| `unknown-id`, `wrong-kind`, or `unknown-criterion` | A result names something that does not exist, or the wrong type of record |
| `self-link` or `link-loop` | A result corrects itself, directly or through others |
| `bad-date` | `valid_until` is before the day it ran |
| `result-edited` | With `--since`, a recorded result was changed |
| `result-missing` | With `--since`, a recorded result was deleted |

- **To correct a mistake**, add a new result that names the old one in `corrects`.
- **To remove secret or personal data**, edit `summary`, `environment`, or `output`, and say what you
  removed in `redacted`. The old text stays in Git history, so also replace any exposed password or key.
- **A failed result is not a problem either.** The summary counts results in each state, but does not
  decide whether the work is verified.

The checker does not run checks or open `output`, and cannot tell whether a result is true.

#### Out-of-date results

The summary also says whether each result still applies to the current commit, following
[ADR-023](../../docs/architecture/adr/ADR-023-out-of-date-results.md). List the files that could change a
check's outcome in its `payload`:

```yaml
affected_by: [src/, tests/, package-lock.json]
```

| Answer | When |
| --- | --- |
| `current` | Nothing below applies |
| `out of date` | A listed file has changed since the tested commit, or the check or specification has a new version, or its [last day](#facts-outside-the-project) has passed |
| `not known` | It could not be compared, for example because the check has no `affected_by` or the commit is not in the local Git history |

- **None of these is a problem,** even with `--strict`. A check that has results but no current one gets a
  line in the summary with the reason.
- **An entry that matches nothing is an error** (`missing-file`), and so is one outside the project
  (`outside-project`). A misspelled entry would never notice a change.
- **Only committed files are compared.** This uses the local Git history, so in CI download all of it, as
  shown under [edits to approved records](#edits-to-approved-records).
- **"Current" is only as good as the list.** The checker cannot tell that a file is missing from it. Start with
  the whole source and test folders and the file that sets dependency versions. Narrow the list only when you
  know everything that the check uses. A list of the files that a feature changed is not enough, because its
  tests also run other code. In a [trial on a real project](../../docs/ai-spec/openapprentice-compatibility.md#a-result-that-looked-current-but-was-not),
  such a list left results current after a change that could break them. A wide list costs more reruns.
- **An entry can be a pattern,** such as `"src/**/*.sql"`.

#### Facts outside the project

Some results depend on something no file shows, such as a supplier's confirmation. Say how long an answer
lasts in the check's `payload`, following [ADR-028](../../docs/architecture/adr/ADR-028-expiring-facts.md):

```yaml
affected_by: []        # no project file can change the outcome
valid_for_days: 180    # required with an empty list
settled_by: The town's water supplier
```

- **A result counts through that many days after its `ran_at`,** and is `out of date` from the next day. Days are
  counted in UTC. Write the day the fact was confirmed as `ran_at`, not the day you recorded it.
- **A result can end sooner** with `valid_until: "2027-03-01"`, its last day, for something like a price quote.
- **To renew it,** ask again and add a new result.
- **Failures expire too,** so a gate that blocks only `failing` lets an expired failure through. Without `blocks`,
  only `passing` gets through.
- **A result dated in the future is `not known`** if it can expire.
- **The same files can pass today and fail later.** `--report` shows the last day of each pass, and `--as-of` shows
  whether a gate will still be open on a given day.
- **Nothing is noticed until the checker runs.** To catch a lapsed fact in time, run it on a schedule.

### Coverage report

`ai-spec-check --report` lists every criterion and rule in your `document-envelope` records, following
[ADR-024](../../docs/architecture/adr/ADR-024-coverage-report.md):

```text
Criteria: 1 failing, 1 passing, 1 not linked
  FEATURE-001 (draft)
    AC-1  failing      CHECK-001: RESULT-015 failed
    AC-2  passing      CHECK-002: RESULT-012 passed
    AC-3  not linked   not counted: CHECK-003 (inferred)
Rules: 1 of 2 have no criterion
  RULE-001  2 criteria: 1 failing, 1 passing
  RULE-002  no criterion
```

| Status | Meaning |
| --- | --- |
| `failing` | The latest current result of a linked check is `failed` |
| `unsettled` | It is `inconclusive`, `errored`, `blocked`, or `skipped` |
| `out of date` | A linked check has results for the criterion, but none is known to be current |
| `not run` | A linked check has no result for the criterion |
| `not independent` | A linked review passed, but the reviewer is not stated to be [independent](#independent-reviews) |
| `passing` | The latest current result of every linked check is `passed` |
| `file only` | Linked to a test file but to no check, so no result can be recorded |
| `not linked` | No `verified_by` link that counts names the criterion |

- **It only reports.** It adds no problems and does not change the exit code. Without the option, the
  summary still counts the criteria in each status.
- **With several checks, the worst one decides,** in the order of the table.
- **Links must name the criterion in `criteria`.** Links that do not, and links marked `inferred`,
  `uncertain`, or `unknown`, are shown as "not counted".
- **A rule is covered by** its own criteria and by those linked to it with `constrained_by` or `satisfies`.
- **"No code linked"** means that no `implemented_by` link that counts names the criterion.
- **Passing does not mean that the criterion is met.** That depends on how good the check is.

Records in your own format have no criteria in the report. Use the `coverage` setting for those.

#### Gates

To fail on some of these statuses, name one or more gates, following
[ADR-027](../../docs/architecture/adr/ADR-027-evidence-gates.md):

```yaml
gates:
  merge:
    - {in: [features], blocks: [failing, unsettled]}
  release:
    - {in: [features, rules], where: {field: lifecycle, values: [approved]}}
```

`ai-spec-check --gate merge` reports each blocked criterion as a problem (`gate`), with or without `--strict`.
Repeat the option to apply several gates. Without it, no gate applies.

- **Without `blocks`, only `passing` gets through.** With it, only the listed statuses are stopped.
- **`no criterion`** is the status of a record without any. Checks are left out.
- **A rule is judged by the criteria that cover it,** as in the report.
- **Put quotes around names that YAML does not read as text,** such as `"1"` or `"on"`.
- **`where` limits the records.** An entry that finds nothing to judge is an error (`empty-gate`).
- **Blocking `out of date`** means that a change to the code cannot be merged until its checks have run again
  and their results are recorded. That often suits a release better than a merge.
- **Removing the link to a failing check does not open a gate,** if it runs with [`--since`](#removed-links).
- **An open gate is not an approval.** It only says that the evidence is there.

#### Independent reviews

A passing result of a check with `method: review` counts only if it says that the reviewer was independent,
following [ADR-026](../../docs/architecture/adr/ADR-026-reviewer-independence.md):

```yaml
independence:
  state: independent   # or not_independent, or unknown
  basis: New session, given only the check and the commit. The same agent wrote the code.
```

- **Independent means** that the reviewer wrote none of the work, and did not start from its author's
  conversation or reasoning. A new session of the same agent can be independent, but `basis` should say so.
- **Other passing reviews never decide.** They do not clear an earlier failure. Failures always count.
- **The checker cannot tell whether the statement is true.**

#### Code that no record names

To see which files no feature or rule mentions, say which files are code, following
[ADR-025](../../docs/architecture/adr/ADR-025-changed-code.md):

```yaml
code:
  files: ["src/**/*.py", "schemas/**/*.json"]
  exclude: ["src/generated/**/*"]
  linked_by: [{in: traceability, field: code, name: feature}]   # only for records in your own format
```

`ai-spec-check --report` then lists the files that are not linked. With `--since`, it lists only those that
changed since your branch split off, and then the records whose code changed:

```text
Changed code: 1 of 4 files not linked
  src/export/legacy.py
  FEATURE-001  3 changed files
```

- **A link counts** if it names the file or a folder that contains it. In `document-envelope` records these are
  `implemented_by` and `verified_by` links. In others, they are the `paths` fields listed in `linked_by`. If a record has no ID,
  `name` gives a `references` field to call it by.
- **It only reports,** and does not change the exit code. To make an unlisted file a problem, use
  `registered_files`.
- **A new file in a linked folder is not listed,** because the link covers it.
- **Only committed changes count as changed.** A deleted file is left out.
- **Version 0.4.0 and older do not know this setting** and stop with exit code 2.

If your records say how sure a link is, name the words that mean doubt. Links in those records are then shown
but not counted:

```yaml
  linked_by:
    - {in: traceability, field: code, name: feature, doubt: {field: confidence, values: [inferred, unknown]}}
```

Version 0.7.0 and older do not know `doubt` and stop with exit code 2.

#### Removed links

With `--since`, the report also lists links that counted when your branch split off and no longer do, following
[ADR-029](../../docs/architecture/adr/ADR-029-removed-links.md):

```text
Removed links: 2
  FEATURE-001#AC-1  verified_by CHECK-001
  FEATURE-005  tests: tests/unit/test_providers.py
```

- **It covers** `implemented_by`, `verified_by`, `constrained_by`, and `satisfies` links, and the fields in
  `linked_by`. A link that is now marked `inferred`, `uncertain`, or `unknown` counts as removed.
- **The list only reports.** Links are often removed for good reasons.
- **A removed link to a check still counts for this change** if the check has a result that is not a pass. The
  criterion keeps that status, and gates see it. To replace a check, mark the old one `superseded`, `deprecated`,
  or `withdrawn`.
- **After the merge,** the removed link is no longer seen.

### Record versions and other projects

A record can state its current `version`, and a reference can name the version it relies on:

- **In text or an ID field:** `RULE-001@2`.
- **Beside the reference:** in a field with the same name plus `_version`, such as `target` and
  `target_version`. This is not compared when one text value lists several IDs, as in a table cell; write
  `RULE-001@2` there.

If the record now states a different version, or none, the reference gets a `version-mismatch`
warning. Look at the link again, then update it. A reference with no version is not compared.

A record in another project is written `ai-framework:RULE-004` and is listed as `unchecked`.
[ADR-015](../../docs/architecture/adr/ADR-015-record-identity-and-references.md) has the full rules.

### Accepting known warnings

```yaml
accepted_warnings:
  - code: ambiguous-section
    where: spec/requirements.md
    text: E010 has 2 sections numbered 6
    reason: The source is kept as written.
```

Accepted warnings are still printed, with the reason. Each entry accepts exactly `count`
warnings (1 by default). If more match, none are accepted, so a new one is noticed. If fewer
match, the entry is reported as stale.

### Repeated section numbers

If a source has two sections numbered 6, `E010 §6` is ambiguous. To let citations say which one
they mean, add an optional `occurrence` group to the citation pattern:

```yaml
citation: '\b(?P<id>E\d{3}) §(?P<section>\d+)(?:\((?P<occurrence>\d+)\))?'
```

`E010 §6(2)` then means the second section 6. If other patterns in your configuration also
match citations, such as a field pattern, update them too.

### Versions

`version` in the configuration is the configuration format, not the tool or the record format. It changes only when existing
configurations would stop working. An unsupported version stops the check with exit code 2 and
a message naming the versions this release reads. Before 1.0, pin the release or commit you
install in CI.

## What a result means

- Links and headings are read as GitHub shows them, with one known limit: a heading that is underlined and has more than
  one line is not found, so a link to it is reported as broken.
- A file that cannot be read, a pattern that matches no files, or a table that has lost a
  column is a problem, never a silent pass. Rows cut off from a [table](#markdown-tables) are too, with the limits
  listed there.
- Files that could not be read are listed first. Their records are missing, so one such file can cause many other
  problems. Fix it before you look at the rest.
- Things it could not check, such as external links and non-Markdown locators in evidence
  fields, are listed as `unchecked` warnings. External links in documents are not checked or
  listed.
- Passing means the records are consistent. It does not mean that a rule is right, that the
  evidence supports it, or that the software meets it.
