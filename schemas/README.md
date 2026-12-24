# Schemas

This directory holds provisional machine-readable contracts.
They define shape, not final product behavior.

| Schema | Describes |
| --- | --- |
| [Document envelope](ai-spec/document-envelope.schema.json) | Common outer fields for a rule, feature, requirement, or other document |
| [Knowledge record](domain/knowledge-record.schema.json) | An observation, question, assumption, conflict, or decision, with its evidence |
| [Change contract](semantic/change-contract.schema.json) | The semantic impact of a change |
| [Checker configuration](ai-spec/checker-config.schema.json) | Where a project keeps its records, for [`ai-spec-check`](../packages/ai-spec/README.md) |

Valid and invalid examples are in [`tests/fixtures`](../tests/fixtures/README.md).

Use a JSON Schema 2020-12 validator with format checking turned on. Many validators
ignore `format` by default, which would let malformed dates through.

A schema checks one record at a time, so it cannot tell whether an ID is unique or a link
target exists; `ai-spec-check` covers those. Neither can tell whether the person named in an
approval really gave it.

## Changes in 0.5

Only the knowledge record changes. See
[ADR-017](../docs/architecture/adr/ADR-017-evidence-and-provenance.md).

- **New on evidence:** `digest`, `unversioned`, `method`, `procedure`, `collected_by`, and `redacted`.
- **`observed_at` on evidence:** may be a date without a time.
- **`known`:** may rest on a `digest` with `observed_at` instead of a `revision`.

Records that were valid before and are now rejected:

| Record | How to fix it |
| --- | --- |
| Evidence with no `revision` | Add the `revision` or a `digest`, or say why there is none in `unversioned` |
| Evidence with a blank `source` | Name the source |

## Changes in 0.4

Only the envelope changes. See
[ADR-016](../docs/architecture/adr/ADR-016-relationship-types.md).

- **New relationship types:** `constrained_by` and `depends_on`.
- **New on relationships:** an optional `evidence` list of paths or record IDs.

Records that were valid before and are now rejected:

| Record | How to fix it |
| --- | --- |
| Relationship type `constrains` | Remove it, and add `constrained_by` to the record it pointed to |
| Relationship types `affected_by` and `disposition_of` | Remove them, or use your own `namespace:type` |
| Relationship with `confidence: known` and no `evidence` | Add the evidence, or use `inferred` |

## Changes in 0.3

See [ADR-015](../docs/architecture/adr/ADR-015-record-identity-and-references.md).

- **Envelope:** new optional `version`, the document's own current version.
- **Envelope and knowledge record:** an `id` may no longer contain spaces or any of `/`, `#`, `@`,
  and `:`. Rename such a record and every reference to it.

The change contract is still 0.2.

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
