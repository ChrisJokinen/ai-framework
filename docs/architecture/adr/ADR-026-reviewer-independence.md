# ADR-026: Reviewer independence

- Status: Accepted
- Decision date: 2026-12-26

## Context

ADR-013 sets the direction: the implementer does not approve its own work. It leaves open what makes a
reviewer independent. Before this decision, the records did not say it either:

- **A review by the author counts as a pass.** In a copy of this repository, we added a result for CHECK-004,
  a review, with the summary "I wrote this and I say it is fine." `ai-spec-check --strict --report` passed
  and showed AC-4 as `passing`. The real results are not much better: two of the three say in their summary
  that the review was not independent, the first says nothing about it, and the report showed none of this.
- **An agent can approve its own change.** In another copy, we weakened approved RULE-002 and approved it as
  "Claude Opus 5.6", with that day's date. `ai-spec-check --strict --since origin/main` passed. The checker
  could already prevent this with its `fields` setting, but this repository did not use it.

Git cannot answer the question. It names the maintainer as the author of this repository's commits, including
those an agent wrote. `ran_by` cannot either: a new session of the same agent has the same name as the session
that did the work.

## Decision

### What independent means

1. **A reviewer is independent if both are true:**
   - They did not write any of the work under review.
   - They did not start from the implementer's conversation or reasoning. They work from the records, the
     source, and the evidence.
2. **It applies to people and agents alike.**
   - Someone who asked for the work, or approved its specification, may review it if they did not write it.
   - A new session of the same agent may review it. It can share the blind spots of the first one, so the
     record must say that it was the same agent.
   - A subagent that was given the implementer's conclusions is not independent.
3. **A reviewer who changes the work is now one of its authors.** The changed part needs another reviewer.

### What a result records

4. **A result can state its `independence`,** with both of these fields:

   ```yaml
   ran_by: Claude Opus 5.6, in Claude Code
   independence:
     state: independent      # or not_independent, or unknown
     basis: >-
       New session, given only CHECK-004 and the commit. The same agent wrote the schemas.
   ```

   `basis` gives the reason, and anything that could bias the reviewer, such as having written the check.
   `ran_by` remains the reviewer's identity.
5. **It matters only for checks with the method `review`.** A test gives the same answer whoever runs it.
   The field is allowed on other results, but changes nothing there.

### What the report does with it

6. **A passing review counts only if it is stated to be independent.** `--report` gets a new status,
   `not independent`, for a criterion whose review passed but is `not_independent`, `unknown`, or says
   nothing. It ranks between `not run` and `passing`. For example:

   ```text
   AC-4  not independent  CHECK-004: RESULT-021 passed, but it does not say whether the reviewer was independent
   ```

7. **Such a pass never clears anything.** The latest other current result still decides, so an author cannot
   answer a reviewer's `failed` with a pass of their own. A failure counts whoever found it. The report still
   mentions a later pass that was not counted.
8. **The report still never judges.** There are no new errors or warnings. Requiring an independent review
   before a merge is for gates ([ADR-027](ADR-027-evidence-gates.md)).

### Approval

9. **A review is not an approval.** Only a person or body with authority approves (ADR-019), whatever the
   review says. If no independent reviewer is available, record the review as `not_independent`, and that
   person decides whether it is enough.
10. **A project should list who may approve,** with the existing setting. This repository does so:

    ```yaml
    rules:
      fields:
        approval.approved_by: {values: [Chris Jokinen]}
    ```

11. **Reviewers do not change approved records or earlier results.** `--since` already reports it if they do
    (ADR-020, ADR-022).

## What already follows this

- The `verification-result` schema has the field, and `ai-spec-check --report` applies points 5 to 7.
- This repository's configuration lists its approver.

## Not included

Findings, their severity, and how they are resolved belong to AF-B13. The order of steps from implementation
to approval belongs to AF-B14.

## Alternatives

- **Require a person, or a different AI model.** Fewer shared blind spots, but a project with one maintainer
  and one agent could then rarely get an independent review from an agent. `basis` shows the difference, and a
  project can ask for more in the check's `procedure`.
- **Name the implementer in the record and compare it with `ran_by`.** The checker could do this itself, but
  two sessions of one agent have the same name, and one person can be written in several ways.
- **Make `independence` required.** Nothing could be left out, but every existing result would become invalid,
  and results may not be edited.
- **Warn about each review that is not independent.** Harder to miss, but `--strict` would then block projects
  that honestly say so, which rewards saying nothing or claiming more.
- **Require independence for tests too.** A poor test can also hide a fault, but the fault is then in the test,
  not in who runs it. Reviewing the test finds it.

## Consequences

- A reader can tell an author's own review from someone else's.
- In this repository, AC-4 can no longer be `passing` until someone else reviews the schemas.
- The checker cannot tell whether `independence` or the name of an approver is true. Both show in review.
- Results that say nothing stay valid. Only their reviews count for less.
- The record format gets an optional field, so the format version becomes 0.7 (ADR-018).

## Open questions

- Who reviews the tests that an agent wrote for its own code?
- Should a project be able to require independence for its own methods, such as `acme:audit`?
