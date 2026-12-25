# AI Framework's own `.ai-spec`

This is the project-owned specification for this repository. It is not a template
or a required layout; see the [getting-started guide](../docs/ai-spec/getting-started.md).

- [`rules/foundation.yaml`](rules/foundation.yaml): `RULE-001` to `RULE-004`, which the
  ADRs, schemas, and other projects cite.

- [`features/`](features/local-checking.yaml), [`checks/`](checks/local-checking.yaml), and
  [`results/`](results/2026-12-25-v0.4.0.yaml): a trial of criteria, checks, and results for two of those
  rules. The feature and its checks are drafts.

- [`checker.yaml`](checker.yaml): how `ai-spec-check` reads this repository.

The architecture documents and ADRs in [`docs/`](../docs/architecture/system-overview.md)
remain the human-facing source. Changes to a rule need explicit maintainer approval.
The contract tests check that each rule fits the document envelope and that every
`RULE-###` cited in this repository's documents and schemas is defined here.
