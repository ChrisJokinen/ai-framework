# `.ai-spec` Evolution

## Current state

This repository contains conceptual guidance and provisional schemas for
`.ai-spec`; it does not define a final standard or require a particular
project-local `.ai-spec` layout. The [Getting Started guide](getting-started.md)
offers an illustrative adoption path.

## Expected evolution topics

- document taxonomy and linking model
- relationship model between requirements, features, rules, and decisions
- representation of uncertainty and evidence
- representation of semantic change contracts
- representation of verification obligations
- interoperability with local tools and hosted systems

## Decision rule

Changes that make `.ai-spec` harder to use independently of a hosted service
should be treated as architectural regressions unless explicitly justified.
