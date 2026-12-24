# ADR-002: Local-first architecture

- Status: Accepted
- Decision date: 2026-12-23

## Context

People need to use the framework on private code. Many cannot send that code to a hosted service,
and nobody should have to in order to understand or check their own project.

[RULE-003](../../../.ai-spec/rules/foundation.yaml) already states the principle. This record
says what must work locally and what may leave the machine.

## Decision

1. **The core works without a hosted service.** Reading and writing specifications, investigation,
   structural checks, verification, change impact, and drift detection must all be possible
   locally, with no account.
2. **The repository holds the canonical records** (ADR-014). A hosted copy is a copy. Losing access
   to a service must not lose a project's specification.
3. **Checks that need no AI need no network.** Deterministic tools make no network requests and
   send no usage data.
4. **Using an AI provider is an explicit choice.** Local mode may use a remote provider, which can
   mean sending it source code. The user chooses the provider, and the tool says what kind of
   content it will send. Nothing falls back to a remote provider silently. The design must leave
   room for models that run locally, but not every AI feature has to work with one.
5. **Hosted sync is opt-in and excludes source by default.** A project chooses what to share.
   Sharing source code takes its own explicit opt-in for each project.
   Records can quote source code or name people, so they count as private content, not harmless
   metadata.
6. **Credentials stay out of records.** Provider keys and tokens come from the environment or a
   system credential store. They are never written to `.ai-spec`, logs, or synced data.

"Must be possible locally" is a limit on the design. It does not mean each capability exists today.

## What already follows this

- `ai-spec-check` runs locally, makes no network requests, and has no account or usage reporting.
- Its schemas are bundled, and it refuses to fetch a remote schema reference.

The other capabilities in point 1 are not built yet.

## Alternatives

- **Hosted first, with a limited local mode.** Easier to operate, but private projects would get
  the weaker version.
- **Fully offline, with no remote AI providers.** The strongest privacy, but it would rule out the
  models most people use today.
- **Never let a hosted service receive source code.** A stronger promise, but it would rule out
  hosted code analysis for projects that want it.
- **Require every AI feature to work with a local model.** It could block useful features that local
  models cannot yet support.
- **Sync records by default and exclude only source files.** Convenient, but records can contain
  source excerpts and personal details.

## Consequences

- A hosted product can add collaboration, history, and policy, but cannot be the only way to get a
  core capability.
- Tools that use AI need a clear notice of what they send, and a way to choose the provider.
- Local checks can be skipped by the person running them. Enforcement belongs in CI.
- Some analysis may be slower or weaker on a local machine, and tools must say so rather than
  report an incomplete result as clean.

## Open questions

- Which record fields need redaction before syncing? See ADR-012.
