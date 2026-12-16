# ADR-002: Local-first architecture

- Status: Proposed
- Decision date: TBD

## Context

Initial development and testing will happen locally against private repositories.
The architecture must not require full source upload to a SaaS.

## Decision to make

Define the minimum capabilities that must remain locally executable and the boundary between local execution and hosted collaboration.

## Open questions

- Which semantic workflows must run entirely locally?
- What data, if any, can be synchronized safely to a hosted service?
- How will provider credentials and secrets be managed across modes?
