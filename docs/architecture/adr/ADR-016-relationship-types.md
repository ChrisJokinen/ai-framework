# ADR-016: Relationship types

- Status: Accepted
- Decision date: 2026-12-24

## Context

The document envelope had a fixed list of ten relationship types, but nothing said what each one
meant, which way it pointed, or what it could connect. ADR-010 left those questions open.

As a result, the checker accepted links that make no sense: a record that supersedes itself, a
feature implemented by a question, or a rule that supersedes a source file. A project that used the
envelope could also forget to configure the check, and then a link to an undefined record passed.

The list also did not match how projects link their records. In OpenApprentice:

| Link | Uses | Built-in type at the time |
| --- | --- | --- |
| Feature or work item to a rule that applies to it | 215 | None; `constrains` points the other way |
| Rule to a feature it applies to | 0 | `constrains` |
| Feature or work item to one it depends on | 80 | None |
| Feature to its code | 177 | `implemented_by` |
| Feature to its tests | 93 | `verified_by` |

## Decision

1. **A relationship reads as a sentence: this record, type, target.** "FEATURE-046 is `verified_by`
   this test."
2. **Each link is written once, on the record that relies on it.** Tools work out the reverse view.
   No type has a built-in opposite, because two copies of a link can disagree.
3. **There are nine built-in types:**

   | Type | This record... | Target |
   | --- | --- | --- |
   | `constrained_by` | must respect the target | Rule, requirement, architecture, or decision |
   | `depends_on` | needs the target to be in place first | Record of any kind |
   | `derived_from` | took its content or idea from the target; this is not evidence that it is true | Record or file |
   | `satisfies` | is meant to deliver what the target asks for | Feature, requirement, or rule |
   | `implemented_by` | is carried out by the target | File |
   | `verified_by` | is meant to be checked by the target; this does not say the check ran or passed | File, or a `check` record (added by ADR-021) |
   | `supported_by` | has the target as evidence | Record or file |
   | `supersedes` | replaces the target | Record of the same kind |
   | `conflicts_with` | cannot hold together with the target; written on either record | Record of any kind |

   "File" includes a folder, such as a package that implements a feature.
   "Rule" and "requirement" include security requirements. A project's own kinds, such as
   `acme:playbook`, are allowed as the target of any type that accepts records.
4. **`constrained_by` replaces `constrains`.** Adding a feature then changes only the feature. With
   `constrains`, it would change a rule, which needs human approval (RULE-004).
5. **`affected_by` and `disposition_of` are removed for now.** Impact is something a tool works out
   from changes (AF-B19), and dispositions need review records that do not exist yet (AF-B13). Each
   can return with the work that gives it a meaning.
6. **Any record may have many links of any type, and be the target of many.** The same type and
   target may not appear twice on one record. A record may not link to itself, and `depends_on`,
   `derived_from`, and `supersedes` may not form a loop.
7. **A link belongs to the version of the record it is written in.** `target_version` names the other
   end (ADR-015), so no separate source version is needed.
8. **A link may say how sure it is and why.** `confidence` stays optional, and leaving it out claims
   nothing. A new optional `evidence` list names the files or records that support the link.
   `confidence: known` requires it (RULE-002).
9. **The checker applies these rules to every set that uses the envelope schema**, with no further
   configuration. Projects with their own format are unaffected. A link to a record in a project's own
   format gives a warning if the type needs a certain kind, because that kind is not known.

A project can still add its own types as `namespace:type`. The checker confirms that their targets
exist, but not what they mean.

## What already follows this

- The envelope has the nine types and the `evidence` list.
- `ai-spec-check` checks targets, duplicates, self-links, loops, and evidence as described above.

No project keeps its records in the envelope format with relationships yet, so this has been tested
only on sample records.

## Alternatives

- **Keep `constrains` and add `constrained_by`.** Authors could write either, so the same link could
  be recorded twice, or in two places that disagree.
- **Keep `constrains` and let tools reverse it.** Every feature would need an edit to each rule that
  applies to it.
- **Define meanings but do not check them.** Less work, but the meaningless links above would still
  pass.
- **Let each project configure the allowed targets.** Flexible, but the same type could then mean
  different things in two projects.
- **Keep the two unused types.** Nothing would break, but people would use them with different
  meanings before one is agreed.

## Consequences

- A tool can answer "which rules apply to this feature?" and "which features does this rule affect?"
  from the same links.
- Records that use `constrains`, `affected_by`, or `disposition_of` stop being valid. None of the
  three known projects uses them.
- Records with `confidence: known` on a link and no evidence also stop being valid.
- A project that uses the envelope may see new problems reported when it upgrades.
- The types describe intent. A `verified_by` link is not a test result; results belong to AF-B10.

## Open questions

- How does a link point to one acceptance criterion inside a feature? Settled in
  [ADR-021](ADR-021-verification-contracts.md).
- Can a verification report be the target of `verified_by`? Settled in ADR-021: no, only the check can.
- Should a link to a deprecated or withdrawn record give a warning? Settled in ADR-019: it does.
