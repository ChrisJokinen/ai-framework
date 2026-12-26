# ADR-013: Independent review

- Status: Direction
- Decision date: 2026-12-21

## Context

An implementer, human or agent, is poorly placed to find the faults in its own work.

## Direction

- Separate implementer and reviewer contexts.
- Prohibit implementer self-approval.
- Record findings, severity, confidence, evidence, dispositions, reassessment, and human
  escalation.
- Prevent reviewers from silently modifying authoritative specifications.

## Alternatives

- Human review only.
- Self-review by the implementer.

## Consequences

- Review support requires role and identity metadata.
- Finding history becomes part of project knowledge.
- Some local human-review operations remain non-automated.

## Open questions

- What makes a reviewer independent? Settled in [ADR-026](ADR-026-reviewer-independence.md).
- What guarantees their identity?
