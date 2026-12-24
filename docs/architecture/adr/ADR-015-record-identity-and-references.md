# ADR-015: Record identity and references

- Status: Accepted
- Decision date: 2026-12-24

## Context

Records refer to each other by ID, and approvals and evidence only mean something for the exact
version they were given for (ADR-011). ADR-010 calls for stable IDs and version-qualified
references, but leaves the ID syntax and scope open.

Before this decision, a reference could go wrong without being noticed, or be reported wrongly:

- A relationship could carry a `target_version`, but the envelope had no field for a record's own
  version. A link to version 99 of a rule passed every check.
- A relationship's `target` holds a record ID or a file path, and nothing said which. The checker
  reported a valid `implemented_by` path as an unknown ID.
- A reference to an existing record of the wrong kind was reported as if the record did not exist.

## Decision

1. **An ID is unique within its project, across all kinds of record.** The kind is not part of the
   ID. A reader can look up `RULE-001` without knowing what kind of record it is.
2. **An ID is permanent.** It does not change when the record is moved, retitled, or revised, and it
   is not reused after the record is withdrawn. A file path or heading says where something is; it
   is never a record's identity.
3. **Each project chooses its own ID style.** An ID may not contain spaces or any of `/`, `#`, `@`,
   and `:`. These mark paths, headings, versions, and other projects.
4. **A `target` containing `/` is a path; anything else is an ID.** A file in the top folder is
   written `./Makefile`.
5. **A record may state its `version`.** A reference names one with `target_version`, or in text as
   `RULE-001@2`. A version is a label compared for equality; tools do not assume an order. A
   reference without a version means whichever version is current.
6. **The files hold only the current version of a record.** Source control holds the earlier ones.
   A reference to any other version gives a warning, because the link needs another look.
7. **A record in another project is written `project:ID`**, such as `ai-framework:RULE-004`. The
   project name uses lowercase letters, digits, and hyphens. Tools report these references as
   unchecked until there is an agreed way to find the other project.

A checker reports each problem as follows:

| Problem | Result |
| --- | --- |
| ID that breaks the project's pattern or uses a reserved character | Error |
| Two records with the same ID, so references to it are ambiguous | Error |
| Reference to an ID that is not defined | Error |
| Reference to a record of a kind that is not allowed there | Error that names the kind found |
| Reference to a version, but the record states none or a different one | Warning |
| Reference to another project | Warning that it was not checked |

## What already follows this

- The envelope and knowledge record reject IDs with reserved characters, and the envelope has an
  optional `version`.
- `ai-spec-check` reports every problem in the table. A field that holds both IDs and paths needs
  `paths: true` in its configuration.
- The 505 record IDs that the checker reads in this repository, OpenApprentice, and SecondStart
  contain no reserved characters.

No project uses record versions yet, so they have been tested only on sample projects.

## Alternatives

- **Unique only within one kind.** This allows short IDs such as `001`, but every reference must then
  state the kind, and an ID in prose is ambiguous.
- **Globally unique IDs, such as UUIDs or URLs.** They never collide, but people cannot read, say, or
  type them easily.
- **Use the file path as the ID.** No IDs to assign, but moving a file breaks every reference.
- **Keep every version of a record in the files.** Old versions could be checked directly, but each ID
  would have several records, and a reader could mistake an old one for the current rule.
- **Use the commit as the version.** Nothing to maintain, but every commit would look like a new
  version, even when the rule did not change.

## Consequences

- An approval or test can name the exact version of a rule it applies to, and a changed rule draws
  attention to the links that relied on the old one.
- Someone must update a record's version when its meaning changes. A checker looking only at the
  current files cannot tell when that was forgotten.
- The checker cannot confirm that an earlier version existed or was approved.
- Relationships can be checked in full, because IDs and paths can be told apart.
- `version` is optional, so records without one stay valid. A record whose ID uses a reserved
  character must be renamed.

## Open questions

- Must a record state a version before it can be approved? That would reject approved records that
  are valid today. See ADR-011.
- Which changes to a record need a new version? See ADR-011.
- How does a tool find the other project in `project:ID`?
