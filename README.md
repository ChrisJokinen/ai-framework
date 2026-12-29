# AI Framework

**AI Framework is an open, vendor-independent foundation for keeping software intent, evidence, and change context alongside a project—so people and AI coding agents can work from explicit requirements rather than scattered conversation history.**

This repository is mainly an architecture and documentation foundation. It includes provisional schemas, workflow guidance, and one tool: [`ai-spec-check`](packages/ai-spec/README.md), a local command that checks specification records and reports which acceptance criteria have passing results. It **does not yet ship a runtime, repository analyzer, or agent integration**.

## The problem: generating code is only part of software development

A code change also needs to fit the project’s requirements, business rules, architecture, security constraints, and existing behavior. Those details are often spread across documentation, code, tests, and team knowledge. When they are not made explicit, a developer or coding agent may have to infer intent, leave questions unresolved, or miss which checks provide evidence for a change.

AI Framework is intended to help teams preserve that context in reviewable, project-owned artifacts. It does not guarantee correct code, prevent hallucinations, or independently establish that software is correct.

## What AI Framework is

AI Framework describes a vendor-neutral, local-first approach to **spec-driven development (SDD)**: capture the intent and constraints for a change, connect them to implementation and verification, and keep unresolved questions and uncertainty visible.

Its central idea is `.ai-spec`: a project-owned place to index rules, feature intent, evidence, questions, and change state. Canonical project documents remain authoritative; `.ai-spec` can link to them rather than duplicate them. The format and example layout are still provisional, and projects may adapt the guidance to their needs.

AI Framework is intended to **complement AI coding agents**, not replace them. The agent can help investigate, plan, implement, and test; the framework’s intended role is to give that work durable project context and a more disciplined process.

## Practical benefits the approach aims to provide

- **Less reliance on prompt history:** keep stable rules, decisions, and feature intent in the repository so work can be resumed or handed off.
- **Earlier clarification:** record unknowns and ask blocking questions before implementation rather than silently choosing an interpretation.
- **More reviewable changes:** connect a feature’s acceptance criteria to relevant rules, code, tests, and evidence.
- **Clearer verification reports:** record which checks ran and what they showed; a skipped or unavailable check is missing evidence, not a pass.
- **Visible uncertainty:** distinguish observed facts from inferences and unresolved conflicts instead of presenting guesses as project knowledge.
- **A path to better impact analysis:** the architecture describes how changes could be related to requirements and verification, but that analysis is not implemented here.

These are intended outcomes of the documented workflow, not guarantees. The checker looks only at the records. It cannot tell whether they are true.

## How the intended workflow works

The guidance recommends adopting the approach one change at a time:

1. **Discover** relevant source documents, code, and tests; separate observations from requirements and unknowns.
2. **Ask** explicit questions about unresolved requirements; pause on questions that block the work.
3. **Specify** the change’s intent, applicable rules, and acceptance criteria.
4. **Plan and implement** the smallest change that satisfies the specification, naming the tests or checks that matter.
5. **Verify** by running relevant checks and recording commands and actual results. Report skipped or failed checks honestly.
6. **Synchronize** the specification and traceability records, and raise conflicts or proposed rule changes for human review.

This is guidance for people and agents to follow. AI Framework does not run these steps; `ai-spec-check` can only confirm that the records they produce are consistent.

## Architecture and core concepts

The architecture separates several concerns:

- **`.ai-spec`** — project-owned intent and specification artifacts, designed to remain usable without a hosted service.
- **Domain concepts** — requirements, business rules, decisions, questions, evidence, and verification obligations.
- **Investigation and orchestration** — proposed boundaries for gathering repository evidence and organizing work through the lifecycle.
- **Semantic analysis and verification** — proposed capabilities for assessing change impact and relating requirements to checks.
- **Integrations and AI providers** — replaceable boundaries intended to keep shared concepts independent of a particular source-control host or AI provider.

The design favors repository-local canonical files, with derived indexes only when useful. It does not require a hosted service or graph database as a starting point. The repository currently documents these boundaries and includes provisional machine-readable schemas; it does not implement the end-to-end flow.

See the [system overview](docs/architecture/system-overview.md), [domain boundaries](docs/architecture/domain-boundaries.md), [local-versus-SaaS boundary](docs/architecture/local-vs-saas.md), and [repository structure](docs/development/repository-structure.md).

## AI agents and integrations

**There are no executable AI-agent integrations or supported-agent list in this repository today.** The provider, GitHub, and GitLab directories describe planned boundaries only; no provider adapter or source-control integration is implemented.

The design aims to keep `.ai-spec` independent of any particular agent or hosted product. That is an architectural direction, not evidence that the current repository has been tested with specific agents or providers.

## OpenApprentice: a project using the approach

[OpenApprentice](https://github.com/ChrisJokinen/OpenApprentice) is a separate project with a concrete, project-specific `.ai-spec` workflow. Its specification includes rules, features, questions, evidence, traceability, and execution records; its workflow describes discovery, human decision points, implementation, verification, and synchronization. It also documents a structural check run locally and in CI.

This makes OpenApprentice a useful example of applying the ideas—not a runtime or integration supplied by AI Framework. Its layout, validator, commands, and status vocabulary belong to OpenApprentice and are not a finalized AI Framework standard.

- [OpenApprentice `.ai-spec` overview](https://github.com/ChrisJokinen/OpenApprentice/blob/main/.ai-spec/README.md)
- [OpenApprentice workflow](https://github.com/ChrisJokinen/OpenApprentice/blob/main/.ai-spec/WORKFLOW.md)
- [How OpenApprentice's records fit the framework format](docs/ai-spec/openapprentice-compatibility.md)
- [AI Framework `.ai-spec` getting-started guide](docs/ai-spec/getting-started.md)

## How it compares with other approaches

| Approach | What it provides | How AI Framework relates |
| --- | --- | --- |
| **Use an AI coding agent directly** | The agent works from the context and instructions supplied to it, alongside the project’s existing files and tools. | AI Framework proposes repository-owned records for intent, evidence, questions, and change state. Those records can give people and agents durable context, but tooling currently checks only the records themselves, not whether they are true. |
| **GitHub Spec Kit** | [Spec Kit](https://github.com/github/spec-kit) is an installable toolkit with documented processes, templates, and agent integrations. | Both address structured specification-driven work. AI Framework’s documented direction emphasizes a shared, vendor-independent model for project intent, evidence, uncertainty, and future change analysis. Apart from a checker for records, this repository is not an installable alternative to Spec Kit; the two approaches are not presented as mutually exclusive. |

## Current capabilities and direction

**Present in this repository**

- Architecture, SDD, and `.ai-spec` guidance.
- Provisional JSON Schemas for a document envelope, knowledge records, verification results, and semantic change contracts.
- [`ai-spec-check`](packages/ai-spec/README.md), which checks IDs, references, evidence links, and coverage in a project's own layout. For records in the framework's format, it also checks approvals, reports the status of each acceptance criterion from recorded results, and applies gates that fail on the statuses you choose.
- Contract tests for those schemas, with examples mapped from two real projects.
- This project's own [foundational rules](.ai-spec/README.md).
- Documented package and integration boundaries.
- An illustrative adoption workflow and a link to OpenApprentice as an external example.

**Not implemented**

- A finalized `.ai-spec` standard or required project layout.
- A runtime or bootstrap command.
- Repository or language analyzers.
- Semantic change-impact analysis.
- Running the checks that results are recorded for, or traceability queries beyond the checker's coverage report.
- AI-provider, GitHub, GitLab, or CI integrations.

**Future direction**

Architecture documents propose expanding the shared model, defining specification identity and lifecycle, formalizing verification and review records, and adding traceability and impact analysis. These are proposals, not delivery commitments or current behavior. See the [architecture decisions](docs/architecture/adr/README.md), [backlog](docs/architecture/enhancement-backlog.md), and [proposed enhancement architecture](docs/architecture/enhancement-architecture.md).

## Getting started

To try the approach, use the [`.ai-spec` getting-started guide](docs/ai-spec/getting-started.md) to apply its illustrative workflow manually to one change in an existing project. It includes example records and explains how to keep canonical documents authoritative. Once you have a few records with stable IDs, [`ai-spec-check`](packages/ai-spec/README.md) can check them.

The examples fit the provisional document envelope, but the layout and payload fields are illustrative, and the guide’s suggested checks go beyond what the checker covers. OpenApprentice’s scripts are specific to that project.

## Documentation and contribution

- [`.ai-spec` overview](docs/ai-spec/overview.md) · [principles](docs/ai-spec/principles.md) · [evolution](docs/ai-spec/evolution.md)
- [SDD overview](docs/sdd/overview.md) · [lifecycle](docs/sdd/lifecycle.md)
- [Schemas](schemas/) · [package boundaries](packages/) · [integrations](integrations/)
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [License](LICENSE)

The project is in an architecture-foundation phase. Contributions should preserve vendor-neutral and local-first boundaries and clearly distinguish implemented, scaffolded, designed, proposed, and unknown capabilities. See [Contributing](CONTRIBUTING.md) before proposing implementation work.
