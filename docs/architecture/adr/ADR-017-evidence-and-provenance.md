# ADR-017: Evidence and provenance

- Status: Accepted
- Decision date: 2026-12-24

## Context

A knowledge record lists the evidence behind a claim. Someone else should be able to see where the
evidence came from, repeat the reading, and tell whether the source has changed since. Before
this decision, the schema and checker fell short in several ways:

- Evidence without a `revision` was accepted, and nothing showed whether that was deliberate.
- There was no field for how a reading was made. When we mapped an OpenApprentice fact, the command
  had to go in `locator`, which is meant for a place in the source.
- `observed_at` took only a full timestamp. In OpenApprentice's PHP content package, 184 of
  the 185 evidence records give only a date, and the other gives none.
- Nothing said that passwords and keys must be kept out of evidence.
- `ai-spec-check` accepted evidence whose source file does not exist, and a record that supersedes
  itself or an undefined record.

## Decision

1. **Every evidence item says which version was read, or why it has none.** It has a `revision`, a
   `digest`, or `unversioned` with a short reason, such as "live web page" or "conversation".
2. **A `digest` is a fingerprint of the exact content read**, written `sha256:` and 64 hexadecimal
   digits. It is for sources without version control, such as a downloaded file. A file in the
   repository needs only its commit.
3. **`known` still needs measured, supporting evidence that can be tied to exact content**: a
   `revision`, or a `digest` with `observed_at`. Unversioned evidence supports `inferred` at most,
   because nobody can check later that they are reading the same thing.
4. **Evidence can say how it was collected.** All three fields are optional:
   - `method`: `read`, `search`, `run`, `fetch` (from outside the project), or `ask` (a person).
   - `procedure`: the command or steps that repeat it.
   - `collected_by`: the person, tool, or agent.
5. **`observed_at` takes a date or a full timestamp.** A project should not have to invent a time.
6. **`source` is a path, a URL, or a record ID**, using the rules in ADR-015. With `method: ask` it
   is a person or role instead. A command belongs in `procedure`.
7. **Secrets and personal data stay out of evidence.** Summarize output instead of pasting it. If
   something that matters was left out, `redacted` says what and why, so the gap stays visible.
8. **A correction is a new record that `supersedes` the old one.** The old record is not rewritten.
9. **The checker applies these rules to every set that uses the knowledge record schema**, with no
   further configuration. An undefined or circular `supersedes` is an error. A source file that no
   longer exists is a warning, because the evidence may have been read at an older commit. URLs are
   not opened; the checker reports how many it did not check.

The checker does not look for secrets. Finding them reliably needs a dedicated scanner, and a partial
check would suggest more safety than it gives. The getting-started guide says so.

## What already follows this

- The knowledge record has these fields and enforces points 1 to 3.
- `ai-spec-check` checks evidence sources and `supersedes` as described above.

No project keeps its records in this format yet, so this has been tested only on sample records.

## Alternatives

- **Leave a missing `revision` optional.** No records would need changing, but a forgotten version
  would look the same as a source that has none.
- **Let a dated web page support `known`.** This suits documentation research, but the page can change
  the next day, and nobody could tell what was read.
- **Require a digest for everything.** Strong, but it repeats what a commit already proves. Only 3 of
  the 205 evidence records in OpenApprentice's Go and PHP packages have one.
- **Store the full output as evidence.** Nothing is lost, but it is how secrets and personal data end
  up in a repository.
- **Detect common secret formats in the checker.** It would catch some mistakes, but the formats
  belong to particular vendors and change often.

## Consequences

- A reader can repeat a reading, and a tool can later tell when evidence is out of date.
- Records with evidence that has neither a revision nor a digest stop being valid until
  `unversioned` is added. None of the three known projects keeps records in this format.
- Facts taken from live web pages need a saved copy and its digest before they can be `known`.
- Whether a statement in `unversioned` or `redacted` is honest still depends on the author.

## Open questions

- When a digest or revision no longer matches, what happens to the records that rely on it?
  [ADR-023](ADR-023-out-of-date-results.md) and [ADR-028](ADR-028-expiring-facts.md) settle it for
  verification results only.
- Which fields need redaction before syncing to a hosted service? See ADR-002 and ADR-012.
