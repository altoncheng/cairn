# Spec: <feature name>

- **Status:** Draft | Agreed | Implemented | Verified
- **Date:** <YYYY-MM-DD>
- **Serves:** <journey from docs/brief.md>
- **Door:** one-way (<what's expensive to undo>) | two-way

## Targets

<Which of Cairn's targets (design §1: T1 right answers, T2 the owner's time, T3 tokens, T4 speed) this should move, how you'll know (an evaluation measure, or a check you can run), and what it costs on the others. If it touches privacy or safety, name the floor's bar and how it stays met. A feature that moves no target needs a reason here, or it shouldn't be built.>

## Why

<1-3 sentences: the problem this feature solves in that journey. Link the vault note if the reasoning lives there.>

## What

<What the feature does, from the user's perspective. Constraints and key design decisions.>

## Contracts and invariants

<Only if the repo has docs/design.md: the formats this reads or writes and the invariants it keeps, by name or number. Anything it would change goes in the design doc in the same commit.>

## Non-goals

- <What this deliberately does NOT do — the scope fence.>

## Acceptance criteria

One behavior each, written so it maps onto one test. Each unchecked box becomes a failing test in `tests/` before implementation starts.

- [ ] WHEN <condition or event> THE SYSTEM SHALL <behavior>
- [ ] WHEN <edge case> THE SYSTEM SHALL <behavior>
- [ ] IF <failure> THEN THE SYSTEM SHALL <safe outcome>

## Test mapping

| Criterion | Test file / case |
|---|---|
| <criterion 1> | `tests/...` |

## Open questions

- <Anything unresolved. Empty this section before moving Status to Agreed.>
