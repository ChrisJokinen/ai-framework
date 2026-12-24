# ADR-001: `.ai-spec` as vendor-neutral specification

- Status: Accepted
- Decision date: 2026-12-23

## Context

`.ai-spec` is meant to be useful to any project, with any AI provider, source-control host, or
language. A hosted product is being built on the same ideas (ADR-008), so the format needs clear
limits on what that product, or any other, can put into it.

[RULE-001](../../../.ai-spec/rules/foundation.yaml) already states the principle. This record
says how it is kept.

## Decision

1. **The public definition lives here.** The schemas and guidance in this repository define the
   shared format. A tool or service may build on them but cannot redefine them privately.
2. **Changes happen in public first.** A change to a shared format is proposed, reviewed, and
   merged here before any product depends on it. A product's needs can motivate a change, but the
   change must make sense without that product.
3. **Core fields name no vendor.** A core field, kind, or relationship type must not refer to a
   particular AI provider, source-control host, language, or database.
4. **Extensions are marked and optional.** Vendors and projects add kinds and relationship types
   with a namespace, such as `acme:playbook`, and keep their own data in `payload`. A tool that
   does not know an extension must preserve it and report it as not understood. A record's core
   fields must be accurate without it.
5. **Projects keep their own layout.** No directory layout, ID prefix, or vocabulary is required
   to use the framework's tools (ADR-009).
6. **Compatibility is versioned.**
   - Before 1.0, a release may reject records that an earlier one accepted. The release notes must
     list what changed and how to fix it.
   - From 1.0, that requires a new major version and a migration guide.

The maintainer of this repository approves changes to the format. Once another organization depends
on the format, or at 1.0, whichever comes first, approval must also involve someone else.

## What already follows this

- The document envelope rejects kinds and relationship types that are neither built in nor
  namespaced.
- `ai-spec-check` reads two projects with different layouts, IDs, and file formats.
- [`schemas/README.md`](../../../schemas/README.md) lists the records rejected since 0.1.

## Alternatives

- **Let the hosted product define the format and publish it afterwards.** Faster for the product,
  but outside users would always be adapting to decisions already made.
- **Allow any unrecognized field.** More flexible, but a misspelled field would look like an
  extension.
- **Move the format to a separate standards body now.** Stronger independence, but there are too
  few users to justify it.

## Consequences

- Some product features will wait for a public change, or use a namespaced extension.
- One maintainer controls both this repository and the hosted product. For now, independence rests
  on public changes and these rules, not on separate people.
- The envelope does not check `payload`, so vendor data there is separated by convention only.

## Open questions

- Should vendor data inside `payload` also need a namespace? Revisit when a real vendor extension
  exists.
- Who joins the maintainer in approving changes, and how, once that is required?
