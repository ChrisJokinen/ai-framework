# ADR-001: `.ai-spec` as vendor-neutral specification

- Status: Proposed
- Decision date: TBD

## Context

The product depends on a project specification called `.ai-spec`, but the specification is intended to become public and vendor-neutral.

## Decision to make

Define whether `.ai-spec` is governed independently from the SaaS implementation and what invariants preserve that separation.

## Open questions

- Which parts belong to a public standard versus implementation-specific extensions?
- How should vendor-specific metadata be represented, if at all?
- What compatibility guarantees are required?
