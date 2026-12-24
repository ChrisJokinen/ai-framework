# ADR-009: Checker language and configuration

- Status: Accepted
- Decision date: 2026-12-23

## Context

The framework needs a structural checker that people can run. OpenApprentice and SecondStart
each have a Python checker tied to their own file names, IDs, and formats. Copying either one
would turn one project's layout into a standard.

## Decision

- `ai-spec-check` is written in Python 3.10 or newer. Both existing checkers are Python, and
  Python has mature YAML and JSON Schema libraries.
- Its runtime dependencies are limited to PyYAML and `jsonschema`.
- Each project describes its records in a configuration file. The checker assumes no layout,
  ID prefix, or vocabulary.
- It is local, deterministic, and read-only. It uses no network and no AI provider.
- Anything it cannot read is reported as a problem. So is a configured field that no record has,
  unless it is marked optional.

This applies to this tool only. It does not choose a runtime for the framework.

## Alternatives

- **Go:** a single file to install, which suits teams without Python, but it means a rewrite
  and builds for each platform.
- **TypeScript:** strong schema support, but it needs Node, and neither checker uses it.

## Consequences

- Teams that do not use Python must still install it.
- Expected behavior is recorded in `tests/fixtures/checker.cases.json`, separately from the
  code, so another implementation could be tested against the same cases. Patterns use Python
  regular expression syntax, which another implementation would have to support.
- The configuration format is provisional. Its `version` changes only when existing
  configurations would stop working, and an unsupported version is refused with a clear message.
- Rules that belong to one project stay in that project's own checker.
