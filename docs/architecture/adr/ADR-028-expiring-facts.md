# ADR-028: Expiring external facts

- Status: Accepted
- Decision date: 2026-12-27

## Context

A result goes out of date when a file or a specification changes (ADR-023). Some results depend on neither. A
water supplier's written confirmation can stop being true while nothing in the repository changes.

SecondStart needs such facts before it may admit anyone. Its launch checks rely on answers from a water
supplier, a parole office, and others, and admissions pause when one stops being true. Its Texas profile lists
11 facts, each with "Who can confirm" and "Last checked".

Before this decision, we wrote its water check as a check with a passing result, in a throwaway project
with a gate that lets only `passing` through:

| The check | The result | Gate |
| --- | --- | --- |
| Has no `affected_by`, which is accurate, because no file affects the water supply | A week old | Blocked: "not known to be current" |
| Lists an unrelated file in `affected_by` | Dated 2019 | Open |
| Lists an unrelated file in `affected_by` | Dated 2031, which is in the future | Open |

So a confirmation either never counted, or counted forever.

## Decision

### The check says how long an answer lasts

1. **A check can have `valid_for_days`.** A result counts through that many days after its `ran_at`, and is
   out of date from the next day.
2. **`affected_by: []` says that no project file can change the outcome.** Files are then not compared. Such a
   check must have `valid_for_days`, and `settled_by`, which says who can confirm the fact:

   ```yaml
   payload:
     method: review
     procedure: Ask the supplier in writing whether it can serve the added residents, also in a drought.
     passes_when: It confirms this without conditions.
     required_evidence: [The date of the answer, The role of the person who gave it]
     affected_by: []
     valid_for_days: 180
     settled_by: The town's water supplier
   ```

   Leaving out `affected_by` still means "not known". A check can also have both a list of files and
   `valid_for_days`, and then either can make its results out of date.
3. **`settled_by` names a role or an organization where possible,** because records should not hold personal
   data (ADR-017).

### The result can end sooner

4. **A result can have `valid_until`, the last day it counts,** for an answer with its own end date, such as a
   price quote. The earlier of the two dates applies, so a result cannot outlast what its check allows. It
   cannot be before `ran_at`.
5. **For an outside fact, `ran_at` is the day it was confirmed,** not the day someone wrote it down. Otherwise an
   old letter would count as new.
6. **Asking again adds a new result.** Results are never edited (ADR-022), so an end date cannot be moved.

### What the checker does

7. **An expired result is `out of date`,** with the date as the reason. There is no new status, so gates and
   reports work as they do now. Failures expire in the same way: an expired failure is not a pass.
8. **A result that can expire but is dated in the future is `not known`.** One day is allowed for time zones.
9. **The report shows the last day** of each passing result that can expire. Nearing that day is not a
   warning, because `--strict` would then fail on a date nobody chose.
10. **`--as-of 2027-03-01` judges expiry as of that day.** It answers "will the launch gate still be open
    then?" and repeats an earlier run. The output names the day, so that a gate opened with an old date is
    visible. Days are counted in UTC.

## What already follows this

- The envelope has `valid_for_days` and `settled_by`, results have `valid_until`, and `ai-spec-check` applies
  the rules above. It cannot tell whether `ran_at` is really the day of the confirmation, or `settled_by` a role.
- We ran the water check again. A confirmation from a week ago opens the gate until its last day, and those
  dated 2019 and 2031 do not.

No check in this repository depends on an outside fact, so only samples use these fields so far.

## What this does not cover

- **Facts in knowledge records or in Markdown tables,** such as the Texas profile. A fact counts here once a check
  confirms it.
- **Approvals.** Whether they can expire stays open in ADR-019.
- **Reminders.** The checker notices only when it runs. A project that must react to a lapsed fact has to run it on
  a schedule.

## Alternatives

- **Give every result a time limit.** Nothing to configure, but a test of unchanged code does not get weaker with
  age. ADR-023 rejected this, and it still holds for checks without `valid_for_days`.
- **Only `valid_until` in results.** One field fewer, but whoever records the answer would decide how long it lasts,
  and forgetting the field would make it last forever.
- **Treat a missing `affected_by` as "no files" when `valid_for_days` is present.** Shorter, but a forgotten list
  would look the same as a deliberate one.
- **A separate status, `expired`.** It separates "ask again" from "run again", but every gate that lists statuses
  would need it added. The reason already tells them apart.
- **Let failures last forever.** A failure could not disappear by waiting, but an old failure would come back
  whenever a later pass expired.
- **Open the source and compare it.** This could work for some web pages, but not for a letter, and the
  checker does not use the network (ADR-002).

## Consequences

- SecondStart's launch checks could be written as records, and its gate would close when a confirmation lapses.
- **The same files can pass today and fail tomorrow.** This happens only to projects that use these fields, and
  `--as-of` makes a run repeatable.
- A gate that blocks only `failing` lets an expired failure through. For a launch, use a gate without `blocks`.
- A fact can change the day after it was confirmed. The limit bounds how long that goes unnoticed; it does not
  detect it.
- The checker cannot tell whether a time limit is sensible, or whether the confirmation is real.
- In an approved check, changing the limit needs approval again (ADR-020).
- The record schemas change, so the format version becomes 0.8. Records that fit 0.7 still fit.

## Open questions

- Should facts in knowledge records expire by date too? No project keeps them yet.
- Should a table column such as "Last checked" be able to have a time limit?
