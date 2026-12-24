# ADR-020: Edits to approved records

- Status: Accepted
- Decision date: 2026-12-24

## Context

ADR-019 says approved text does not change without a new version. Before this decision,
`ai-spec-check` read only the current files, so it could not tell when someone broke that rule.

This happens in practice. In OpenApprentice's history, 23 changes touched a feature that was already
approved, and 10 of them altered its text. Six changed the acceptance criteria. Nothing marked the
new text as unapproved.

Two facts limit the solution:

- **A tool cannot tell a typo from a change in meaning.** ADR-019 lets a spelling fix keep its
  version.
- **The earlier text may be missing.** CI services often download only the latest commit, as GitHub's
  standard checkout step does.

## Decision

1. **The check is an option: `ai-spec-check --since <commit>`.** A branch or tag also works. Without
   the option, nothing changes.
2. **It compares with the point where the current branch split off** from the named commit. Changes
   made on the main branch since then are not mistaken for edits here. Uncommitted changes are
   included.
3. **It covers every record that had an approval at that point,** in sets that use the
   `document-envelope` schema. These changes need no new version: `status`, `relationships`,
   `lifecycle`, `lifecycle_reason`, `approval`, and `schema_version`. A change to anything else,
   such as `title` or `payload`, counts as an edit.
4. **An edited record needs a new version or a renewed approval.** For a typo, the approver confirms
   the new text by updating `approved_at`, and the version stays the same. A new version starts as a
   draft, and once approved it needs its own `approved_at`. The checker does not judge which was
   appropriate, but either one is visible in review.
5. **An approved record may not disappear.** Mark it `withdrawn` or `superseded` instead.
6. **If the comparison cannot be made, the check fails to run** (exit code 2) and says why. It never
   passes without comparing.
7. **It stays local and read-only.** It runs the installed `git` to read earlier files, uses no
   network, and changes nothing in the project. Earlier files are read with the configuration of
   their time, so moving records does not hide an edit. If that
   configuration had another name and it is unclear which one it was, the check fails to run.

The checker reports:

| Problem | Result |
| --- | --- |
| Approved record edited, and still approved with the same `approved_at`, whatever its version | Error |
| Approved record edited and its approval removed, with the same version | Error |
| Approved record deleted | Error |
| Earlier record that cannot be read, or whose format this release does not know | Warning that it was not compared |

## What already follows this

- `ai-spec-check --since` reports every problem in the table.
- This repository's CI runs it on each pull request. None of its records are approved yet, so the
  check has nothing to compare here for now.

## Alternatives

- **Report every edit as a warning.** Simple, but a warning is easy to ignore, and a real change would
  look the same as a typo.
- **Require a new version for every edit, even a typo.** The strictest rule, but it contradicts
  ADR-019, and every link that names the version would need another look.
- **Compare with the last release instead of the branch point.** This covers more history, but many
  projects have no releases. Naming a tag in `--since` still allows it.
- **Put the commit in the configuration file.** Nothing to type, but the right commit differs between
  a branch, the main branch, and a release.

## Consequences

- Approved text can no longer change unnoticed in a project that runs this in CI.
- CI must download the full history. With GitHub's checkout step, that is `fetch-depth: 0`.
- Two approvals on the same day need a time in `approved_at`, or they look like one.
- Only the two end points are compared. If one pull request removes an approval and a later one edits
  the text, neither is reported. Comparing with a release tag covers a longer period.
- Someone could update `approved_at` without asking the approver. The change shows in review, but the
  checker cannot tell.
- Evidence kept inside `payload` counts as text, so adding some needs a renewed approval. A
  `supported_by` link does not.
- OpenApprentice and SecondStart keep records in their own formats, so they do not benefit until they
  use the envelope.

## Open questions

- Should records in a project's own format be covered, by naming their approval and version fields in
  the configuration?
