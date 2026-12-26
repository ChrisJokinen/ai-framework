# ADR-025: Changed code that no record mentions

- Status: Accepted
- Decision date: 2026-12-26

## Context

ADR-024 reports which criteria have code. It does not look the other way: a change can add code that no feature
or rule mentions, and nobody is told. The checker cannot tell today, because it does not know which files are
code.

We measured this in OpenApprentice, whose traceability matrix lists code and tests for each feature:

- 8 of its 100 code files and 8 of its 71 test files are in no list, not even through a listed folder.
- Of its last 40 merges, 25 changed code. In 5 of them, a changed code file was in no list. Counting tests too,
  it was 8.
- The 5 files were three short `__init__.py` files, a script, and the shared error types.
  Some of them need a feature and some never will.

In this repository, FEATURE-001 links the folder that holds the checker. No record links the schemas, although
AC-4 is about them.

## Decision

1. **An optional `code` setting says which files are code.**

   ```yaml
   code:
     files: ["src/**/*.py", "scripts/**/*"]
     exclude: ["src/**/generated/**/*"]
     linked_by:                      # only for records in your own format
       - {in: traceability, field: code, name: feature}
   ```

   Whether tests, schemas, or scripts are code is the project's choice. Without the setting, nothing changes.
   A pattern that matches no files is an error, as in the other settings.
2. **A file is linked if a record in use names it, or a folder that contains it.** The links are:
   - `implemented_by` and `verified_by` in envelope records
   - the `paths` fields listed under `linked_by`, for other records. The optional `name` is a `references` field
     that says what to call the record in the report, because a table row often has no ID
3. **A link to a whole feature counts here.** The question is whether any record mentions the file, not which
   criterion it meets. A link whose `confidence` is `inferred`, `uncertain`, or `unknown` still does not count.
   The report shows it beside a file that is not linked.
4. **`--report` lists the files that are not linked.** With `--since`, it lists only those that changed since
   the branch split off, and then the records whose code changed:

   ```text
   Changed code: 1 of 4 files not linked
     src/export/legacy.py
     FEATURE-001  3 changed files
   ```

   The usual summary gets the counts.
5. **It reports and never judges,** as in ADR-024. A file that is not linked is not a problem or a warning, and
   does not change the exit code.
6. **Only committed changes count as changed,** as in ADR-023. A renamed file counts under its new name, and
   a symbolic link as the file it points to. A deleted file is left out, because a record that still names it is
   already an error.
7. **The configuration version stays "0.1".** It changes only when existing configurations would stop working
   (ADR-009), and they would not.

## Alternatives

- **Warn about each file.** Harder to miss, but `--strict` would then block a change to an `__init__.py` file until
  someone links it to a feature. That teaches people to add links that mean nothing.
- **Guess which files are code from their names.** Nothing to set up, but projects differ about tests, schemas, and
  generated files, and a wrong guess would hide files without saying so.
- **Count only files that are named one by one.** This would catch a new file in a linked folder, but
  OpenApprentice links whole folders, and every file in them would be listed.
- **Use `registered_files`.** It already reports files that no record lists, but as errors. It does not accept a
  folder and does not know what changed. A project that wants to be strict can still use it.
- **Count a check's `affected_by`.** Those files can change a result. That does not mean that a record describes
  them.

## Consequences

- A reviewer can see which changed files no feature or rule mentions, and which features to look at again.
- A link to a large folder hides new files in it. A link to `src/` makes everything linked.
- Being linked does not mean that the feature describes the change.
- Version 0.4.0 and older refuse a configuration that has `code`, with exit code 2 and a message that names it.
  Upgrade the checker before adding the setting.
- AF-B16 is then done. Deciding which checks to run after a change belongs to AF-B20.
- The record format does not change.

## Open questions

- Should a project be able to list files that need no feature, with a reason? `exclude` hides them without one.
