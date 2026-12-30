# Schemas

This directory holds provisional machine-readable contracts.
They define shape, not final product behavior.

| Schema | Describes |
| --- | --- |
| [Document envelope](ai-spec/document-envelope.schema.json) | Common outer fields for a rule, feature, requirement, or other document |
| [Knowledge record](domain/knowledge-record.schema.json) | An observation, question, assumption, conflict, or decision, with its evidence |
| [Verification result](ai-spec/verification-result.schema.json) | One attempt at one check, and what it tested |
| [Change contract](semantic/change-contract.schema.json) | The semantic impact of a change |
| [Checker configuration](ai-spec/checker-config.schema.json) | Where a project keeps its records, for [`ai-spec-check`](../packages/ai-spec/README.md) |

Valid and invalid examples are in [`tests/fixtures`](../tests/fixtures/README.md).

Use a JSON Schema 2020-12 validator with format checking turned on. Many validators
ignore `format` by default, which would let malformed dates through.

A schema checks one record at a time, so it cannot tell whether an ID is unique or a link
target exists; `ai-spec-check` covers those. Neither can tell whether the person named in an
approval really gave it.

## Versions

All record schemas share one format version, now 0.9. Write it as `schema_version` in your records.
The checker configuration has its own version. `ai-spec-check` accepts records written for an older
version if they still fit, and otherwise points here. See
[ADR-018](../docs/architecture/adr/ADR-018-format-versions-and-compatibility.md).

To update old records without losing data, follow [the
guide](../packages/ai-spec/README.md#upgrade-or-convert-records).

### When a rule for results must change

A recorded result is never edited, so a new format never rejects one that an earlier format accepted
([ADR-030](../docs/architecture/adr/ADR-030-upgrades-and-conversions.md)). If results must meet a stricter rule:

1. **Add what is needed as an optional field.** Do not make it required, and do not remove or narrow a field.
2. **Decide what a result without it counts for.** For example, a review that does not state `independence` still
   fits, but is reported as `not independent`.
3. **Say so in the ADR, the changes below, and the release notes,** including what projects will see change.
4. **Projects run the check again** and record a new result with the new field. The old one stays as it was.

## Changes in 0.9

Released in `v0.10.0`.

**Knowledge record.** Records that were valid before and are now rejected:

| Record | How to fix it |
| --- | --- |
| `decision_basis: evidence` where every piece of evidence has `role: origin` | Add evidence that supports the decision, or use `owner-direction` if the owner chose without any |
| `outcome: dismiss` without evidence that supports it | Add the evidence that shows the drift candidate was wrong ([ADR-006](../docs/architecture/adr/ADR-006-specification-drift-detection.md)). If there is none, do not dismiss it |

Evidence without a `role` counts as support. The other schemas did not change.

## Changes in 0.8

Released in `v0.7.0`.

From [ADR-028](../docs/architecture/adr/ADR-028-expiring-facts.md), for facts that change outside the project:

- **`valid_for_days` and `settled_by` in the `payload` of a `check`:** optional fields for how long a result
  counts, and who can confirm the fact.
- **`affected_by` in the `payload` of a `check`:** may be empty, which says that no project file can change the
  outcome. The two fields above are then required.
- **`valid_until` in a verification result:** an optional last day on which it counts.

Every record that fits 0.7 still fits. The knowledge record and change contract did not change.

## Changes in 0.7

Released in `v0.6.0`.

**Verification result**, from [ADR-026](../docs/architecture/adr/ADR-026-reviewer-independence.md):

- **`independence`:** an optional statement of whether the reviewer was independent, with the reason. A
  passing review without it no longer counts in the coverage report.

Every record that fits 0.6 still fits. The other schemas did not change.

## Changes in 0.6

Released in `v0.5.0`.

**Envelope**, from [ADR-023](../docs/architecture/adr/ADR-023-out-of-date-results.md):

- **`affected_by` in the `payload` of a `check`:** an optional list of the files whose change makes earlier
  results out of date. It is not the relationship type of that name, which 0.4 removed.

Every record that fits 0.5 still fits. The other schemas did not change.

## Changes in 0.5

Released in `v0.4.0`.

**New schema:** the verification result, from
[ADR-022](../docs/architecture/adr/ADR-022-verification-results.md).

**Envelope**, from [ADR-021](../docs/architecture/adr/ADR-021-verification-contracts.md):

- **`criteria`:** an optional list of what must be true, each with its own `id`.
- **`criteria` on relationships:** which of the record's criteria the link is about.
- **New kind `check`:** how something is verified. Its `payload` has required fields.
- **`verified_by`:** may point to a `check` as well as a file.
- **`target`:** may name one criterion, such as `FEATURE-046#AC-4`.

Every record that fits 0.4 still fits. The knowledge record and change contract did not change.

## Changes in 0.4

Released in `v0.3.0`.

**Envelope**, from [ADR-016](../docs/architecture/adr/ADR-016-relationship-types.md):

- **New relationship types:** `constrained_by` and `depends_on`.
- **New on relationships:** an optional `evidence` list of paths or record IDs.
- **New on `approval`:** a required `version` and an optional `scope`, from
  [ADR-019](../docs/architecture/adr/ADR-019-record-versions-and-approval.md).

**Knowledge record**, from [ADR-017](../docs/architecture/adr/ADR-017-evidence-and-provenance.md):

- **New on evidence:** `digest`, `unversioned`, `method`, `procedure`, `collected_by`, and `redacted`.
- **`observed_at` on evidence:** may be a date without a time.
- **`known`:** may rest on a `digest` with `observed_at` instead of a `revision`.

Records that were valid before and are now rejected:

| Record | How to fix it |
| --- | --- |
| Relationship type `constrains` | Remove it, and add `constrained_by` to the record it pointed to |
| Relationship types `affected_by` and `disposition_of` | Remove them, or use your own `namespace:type` |
| Relationship with `confidence: known` and no `evidence` | Add the evidence, or use `inferred` |
| `approval` without a `version`, or on a record without one | Give the record a `version`, such as `"1"`, and write the version that was approved in `approval` |
| Evidence with no `revision` | Add the `revision` or a `digest`, or say why there is none in `unversioned` |
| Evidence with a blank `source` | Name the source |
| Evidence whose `source` is a command | Move the command to `procedure`, and name what it read as the `source` |
| Evidence whose `source` is a file in the top folder | Write it as `./notes.md` |

The schemas cannot detect the last two; `ai-spec-check` does.

## Changes in 0.3

See [ADR-015](../docs/architecture/adr/ADR-015-record-identity-and-references.md).

- **Envelope:** new optional `version`, the document's own current version.
- **Envelope and knowledge record:** an `id` may no longer contain spaces or any of `/`, `#`, `@`,
  and `:`. Rename such a record and every reference to it.

The change contract did not change.

## Changes in 0.2

New optional fields:

- **All schemas:** `schema_version`.
- **Envelope:** `lifecycle`, `lifecycle_reason`, `approval`, and `target_version` on relationships.
- **Knowledge record:** statuses `assumed` and `conflicting`, with `needed_validation` and
  `conflict`; `settled_by`; `decision_status`, `decision_basis`, `decided_by`, `decided_at`;
  `outcome` and `revisit_when`; and `role` on evidence.
- **Change contract:** `base_revision` and `head_revision`, used together.

Records that were valid before and are now rejected:

| Record | How to fix it |
| --- | --- |
| Custom `kind` or relationship `type` | Prefix it with a namespace, such as `acme:playbook` |
| `known` without supporting evidence that has a revision and `basis: measured` | State the basis, or use `inferred` |
| Empty or blank IDs, titles, subjects, relationship targets, questions, answers, decisions, validity reasons, `supersedes`, revisions, or change intents | Fill them in |

The `$id` values also changed from `example.com` placeholders to this repository's URLs.
