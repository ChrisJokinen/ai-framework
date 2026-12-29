# ADR-031: Record files and indexes

- Status: Accepted
- Decision date: 2026-12-28

## Context

[ADR-014](ADR-014-file-based-persistence.md) chose files in the repository as the source of truth, with derived
indexes "only where needed". It left open which layout to use, and how an index is kept in step with the files.
`ai-spec-check` stores no index: it reads every file on each run. A trial looked at whether that is enough, and at
what goes wrong with files:

| Tried | Result |
| --- | --- |
| Reading 1,000 records | About 21 seconds. Most of it is spent reading YAML. The three real projects take 4 to 11 seconds |
| The same YAML library's C reader | 8 times faster on 373 files, with the same data. But it **crashed the program** on a file with 200,000 nested lists, and it accepts some files that the current reader rejects, and the reverse |
| Running three times with a different internal order | Identical reports |
| Two branches add the same new ID in different files | Git merges them without a conflict. The checker reports `duplicate-id`, but only once both are merged |
| One branch renames an ID, another links to the old one | The same: Git sees no conflict, and the checker reports `unknown-id` after the merge |
| Two branches add the same field to one YAML record | Reported as a duplicate key |
| A Git conflict marker left in a YAML record | Reported as unreadable |
| **A Git conflict marker left in a Markdown table** | **Passes.** The table ends at the marker, so later records vanish without a word |
| **A record file that no setting matches,** such as `5.yml` beside `*.yaml` | **Passes.** The file is ignored without a word |

## Decision

1. **No index is stored.** Every answer is worked out from the files on each run, so it cannot be out of date. If a
   project ever needs a stored index for speed, it must meet all of these:
   - Deleting it changes no answer, only the time taken.
   - It is not committed, and it holds a fingerprint of each file it was built from. A file that differs is read again.
   - Nothing is ever written from the index to the records. If it cannot be read, it is ignored.
2. **No layout is required.** The checker's configuration says where records are. The layout in the getting-started
   guide stays an example.
3. **A leftover conflict marker is an error** in any record file or document that the checker reads, except inside a
   code block. A `=======` line counts only directly after a table row, because elsewhere it can underline
   a heading. In a table of seven columns, a `||||||| base` line is a valid row and is accepted. The file is then not read, as with any unreadable file, so `--since` does not call its records deleted.
4. **Files that nothing reads are listed.** If a folder has YAML or JSON records and also other such files that no
   setting matches, the summary names those files. It is not a problem, because a template can belong there. A file
   listed under `exclude` is not named. The project's top folder is left out, because other tools keep settings there.
5. **The YAML reader stays as it is.** The C reader is faster, but the same project could then pass on one computer and
   fail on another, and a hostile file could crash the checker.
6. **Indexes that people write by hand are ordinary records or documents.** The checker can compare them with the
   files, using `registered_files` and `coverage`. A stored "next free ID" is discouraged, because two branches can
   take the same one.

Parallel changes need a check of the merged result. The [guide](../../../packages/ai-spec/README.md#parallel-changes) says how.

## Alternatives

- **A database or index file.** It would be quicker for thousands of records, but adds a second copy that can be
  wrong. No project we know of has that many.
- **A required folder layout.** Simpler to explain, but OpenApprentice and SecondStart could not use it without
  moving their records.
- **Make unread files a warning.** It would be harder to miss, but `--strict` would then fail for OpenApprentice's
  `TEMPLATE.yaml`, which is there on purpose.
- **Random IDs, which cannot clash.** No duplicates, but people read, say, and type these IDs.

## What already follows this

- `ai-spec-check` does points 1 to 5, and never writes to the project.
- No tool of this framework writes records yet.

## Consequences

- The files alone are enough to rebuild everything, and there is nothing to repair or migrate.
- Time grows with the number of records: about 20 seconds for each 1,000 on the machine used for the trial.
- A file in a folder without any matched record is still not noticed.
- Two people can still pick the same ID. They find out when the second one merges.
- The checker never writes records. Any tool that does must keep the fields it does not know, or refuse to write.

## Open question

- At what size does a project need a stored index?
