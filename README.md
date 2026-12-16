# AI Framework

An open foundation for AI-native, spec-driven software development. The project is developing a vendor-neutral `.ai-spec` ecosystem, reusable domain contracts, and local-first workflows for understanding software intent and evaluating the semantic impact of changes.

## Status

This repository currently contains architectural documentation, provisional schemas, and package boundaries. It does not yet include a production runtime, repository analyzer, or semantic reasoning engine.

For a practical first adoption workflow and illustrative `.ai-spec` layout, see the [Getting Started guide](docs/ai-spec/getting-started.md).

## Principles

- Keep `.ai-spec` vendor-neutral and usable without a hosted service.
- Treat business rules, evidence, and uncertainty as first-class concepts.
- Keep AI providers and source-control integrations replaceable.
- Require human review for consequential findings.

## Repository structure

```text
.
├── docs/          # Architecture, specification, and SDD documentation
├── integrations/  # Source-control and CI integration boundaries
├── packages/      # Reusable domain and capability boundaries
├── schemas/       # Provisional machine-readable contracts
└── tests/         # Planned test organization
```

The hosted SaaS product is maintained separately and may build on versioned releases of this framework. The framework remains usable independently of that product.

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
