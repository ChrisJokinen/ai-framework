# Domain Boundaries

## Required separation

The repository is organized to preserve this dependency direction:

```text
.ai-spec format
    -> domain model
    -> AI services
    -> orchestration
    -> integrations
    -> SaaS UI/API
```

## Boundary descriptions

### `.ai-spec` format
Vendor-neutral specification artifacts, schemas, and evolution guidance.
This layer must remain usable without the SaaS.

### Domain model
Language-neutral concepts such as requirements, business rules, evidence, questions, decisions, semantic changes, verification obligations, and drift findings.

### AI services
Provider abstractions and reasoning-oriented capabilities.
This layer should depend on domain concepts, not on GitHub-, SaaS-, or provider-specific database shapes.

### Orchestration
Workflow progression for discovery, questions, specification, implementation, verification, and semantic review.

### Integrations
Adapters for GitHub, GitLab, CI systems, local repositories, and future provider-specific entry points.

### SaaS UI/API
Hosted project, team, history, and governance experiences.
This is downstream of shared domain concepts rather than their owner.

## Multi-language implication

Language-specific analyzers must terminate in a language-neutral semantic model before interacting with specification or governance logic.
