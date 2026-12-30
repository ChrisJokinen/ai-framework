# ADR-006: Specification drift detection

- Status: Proposed
- Decision date: TBD

## Context

The system should detect both spec-to-code and code-to-spec drift and route the outcome through explicit workflows.

Two [foundational rules](../../../.ai-spec/rules/foundation.yaml) constrain the design:
- RULE-002 requires investigation to separate known, inferred, uncertain, and unknown knowledge and never to fabricate certainty.
- RULE-004 requires drift, like other consequential findings, to get explicit human acknowledgement or workflow resolution.

Both specification statements and code observations are claims, and a claim stays true only while the source it was read from is unchanged. Drift is what happens when a claim that was true at one revision stops being true, or when two claims about the same subject disagree.

## Decision to make

Define the detection model, confidence handling, and workflow outcomes for drift candidates.

## Proposed decision

### 1. Drift is modeled with knowledge records

A drift candidate is a knowledge record (`schemas/domain/knowledge-record.schema.json`) whose evidence includes at least one `specification`-surface item and at least one `code`-, `test`-, or `runtime`-surface item about the same subject. Each evidence item carries the `revision` it was read at.

A candidate arises in one of two ways:
- **Contradiction:** specification evidence and code evidence about the same subject disagree when both are read at the revisions under analysis.
- **Expiry:** a change touches the `locator` of evidence that supports a current record. The record is marked `expired` with a reason, and the subject is re-checked before anything builds on it.

Records are append-only. A correction is a new record that `supersedes` the old one, so the drift history stays auditable.

### 2. Drift points: when to check

Drift is checked at events that can move a claim, not on a calendar:

| Drift point | Records it can invalidate |
|---|---|
| Base or head revision moved | Records whose evidence names a superseded revision |
| A file a record cites was changed | Records whose evidence `locator` points into that file |
| A `.ai-spec` document changed | Records whose specification evidence cites that document |
| A generated artifact's inputs changed | Freshness records about that artifact |
| An external system the record cites changed (tracker, deployment, flag) | State and attribution records about that system |

### 3. Evidence threshold for raising a drift question

- A candidate becomes a developer question only when both sides have evidence read during the current analysis, at the revisions under analysis. A candidate built on stale evidence is re-checked first.
- `known` or `inferred` contradictions raise a question. `uncertain` ones raise a question marked as uncertain.
- A claim of *no* drift is itself a claim. It must name the surfaces that were searched. A surface that could not be read is reported as unchecked, never as clean.
- Measured and inferred evidence are reported separately (`basis`). An inference drawn from measured evidence is never presented as a measurement.

### 4. Confidence handling: fail closed

- A failed, skipped, or unloadable check is a missing reading. It is never counted as a pass and never offset against other passes.
- Re-running a check under different conditions until it passes counts as a new measurement, not a correction of the first one. The first result stays on record.
- `unknown` on a surface covered by a `critical` business rule, security requirement, or architecture boundary is treated like a contradiction for gating: it needs acknowledgement.

### 5. Blocking versus follow-up

Blocks merge until acknowledged or resolved:
- any drift candidate touching a business rule of `critical` or `high` severity
- any drift candidate touching security requirements or an architecture boundary
- any `unknown` reading on one of those surfaces

Requests follow-up without blocking:
- all other drift candidates

Every blocking candidate appears in the semantic change contract's `required_acknowledgements`. Acknowledgement is a human action recorded as a `decided` knowledge record; the system never acknowledges on a developer's behalf.

### 6. Workflow outcomes

Each candidate ends in exactly one outcome, recorded as a `decided` record that supersedes the candidate, with the outcome in its `outcome` field and the person who acknowledged it in `decided_by`:

| Outcome | Meaning | Effect |
|---|---|---|
| `update-spec` | The code is right and the specification is out of date | A change to `.ai-spec`, reviewed like a code change |
| `fix-code` | The specification is right and the code drifted | A follow-up change to code; the candidate stays open until it lands |
| `accept-divergence` | The divergence is intentional for now | Recorded with a reason and an expiry condition; it comes back as a candidate when that condition is met |
| `dismiss` | False positive | Recorded with the evidence that refutes the candidate, which the schema requires |

Accepted drift is recorded back into `.ai-spec` only through a reviewed change. The system may propose the change but never applies it silently.

## Consequences

- Evidence cannot support a `known` classification without a `measured` basis and a `revision` or dated `digest` (ADR-017), or when it only shows where an idea came from. The schema enforces this.
- Drift detection depends on investigation recording `surface`, `locator`, and `revision` for evidence. Investigation output that leaves them out produces fewer drift candidates. It does not produce false confidence.
- Fail-closed gating will block more merges at first, while coverage is incomplete. That is intended: an unchecked surface is reported, not hidden.
- The append-only history makes it possible to audit why a drift was accepted and when that acceptance expires.

## Open questions

- How are subjects matched across specification and code evidence: exact ids, aliases, or AI-assisted matching? This affects how often contradictions are found. See ADR-005 on deterministic versus AI-assisted impacts.
- What expiry conditions should `accept-divergence` support (a revision, a date, a named change)? Until this is settled, the schema requires `revisit_when` as free text.
- Should `high`-severity business rules block, or only request follow-up, in local mode where no CI gate exists?
- Where do knowledge records live: in `.ai-spec`, in a separate local store, or both?
