# Multi-Language Analysis

## Requirement

The platform must support repositories that contain multiple languages, frameworks, applications, and service boundaries.

## Architectural approach

```text
language-specific analyzers
        -> normalized findings
        -> language-neutral semantic model
        -> `.ai-spec` / governance workflows
```

## Consequences

- no single-language AST or test model can become the platform-wide truth
- repository investigation must represent uncertainty explicitly
- semantic analysis must aggregate cross-language evidence
- business-rule impact must be expressed independently of implementation language

## Current state

The repository only defines the boundary and expected direction.
No language analyzers are implemented yet.
