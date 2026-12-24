# ADR-012: Verification evidence and unknown coverage

- Status: Direction
- Decision date: 2026-12-21

## Context

A passing test is evidence that a test passed. It is not proof that a requirement is met, and a
check that did not run is not a pass.

## Direction

- Formal verification contracts.
- Immutable execution attempts, recorded separately from the contracts.
- Provenance tied to source and specification versions.
- Separate execution outcome and requirement-compliance states.
- Pass, fail, blocked, inconclusive, skipped, and errored execution states.
- Missing or unknown evidence is separate coverage information. Skipped or unavailable checks
  count as missing evidence.
- Coverage is reported as known, inferred, uncertain, or unknown, with project-defined gates.
- Absence of detected impact is never proof of no impact.
- Coverage limitations are preserved in derived results.

## Alternatives

- Record only the command and test output.
- Record criteria and methods but overwrite prior attempts.
- Treat absence of findings as clean.
- Block every change unless every surface is fully analyzed.

## Consequences

- Tests and criteria need stable references.
- Existing command-only records need compatible migration.
- Coverage analysis can derive from explicit links.
- CI and local workflows need explicit handling of unknown coverage.
- Consequential findings may require human acknowledgement.
- Verification maturity improves incrementally rather than through a repository-wide redesign.

## Open questions

- What evidence is required for each verification method?
- What is the local and CI policy for unknown or partial analysis?
- How long is evidence kept, and how is it redacted?
