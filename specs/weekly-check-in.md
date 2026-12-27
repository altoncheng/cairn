# Spec: The weekly check-in comes to you (queue 24)

- **Status:** Implemented 2026-12-26 (agreed by the owner the same day); Verified when the trial ends
- **Date:** 2026-12-26
- **Serves:** Journey 3 (the week in numbers)
- **Door:** one-way for the starter vault (cards people copy) and a new record note; the trial in the owner's vault is two-way

## Targets

T2, the owner's time: a one-sentence answer instead of a card to open and work through, and two fewer repeating cards. Known by the trial below. Cost: one line in `now.md` (T3, about 40 tokens a session while a check-in is due). Privacy floor: the check-in names goals and numbers only; it never brings up traits or journal text unless the owner does.

## Why

In testing, the Distill thoughts card added little and the Wiki health check had no clear action. Review Growth is worth having, but a card is easy to skip: it has to be remembered, opened and read through, with every goal's numbers and every trait. Someone who already talks to an agent most days can do the review there.

## What

**1. The agent runs the check-in.** While a Review Growth card is open on the board, `now.md` shows one line that says a check-in is due and names the skill, which holds the manners: once a day, after the owner's request is done. The agent then says, in under 80 words:

1. one thing that went well, with its number;
2. the one goal that most needs attention, with its number;
3. one question: act on it, change the target, or let it go this week?

It is offered at the end of an answer, never before the owner's own request and never during project work in a code repo. If the owner ignores it or says "not now", it isn't raised again that day: `okf_check_in.py --offered` writes `- YYYY-MM-DD: offered` to the record, and the skill has the agent run it just before offering, and stop if it says today's was already offered. The record then also shows how many were offered.

**2. The answer closes it.** Through `okf_check_in.py`, the agent adds a dated line to `AI/Memory/check_ins.md` (`- YYYY-MM-DD: <goal>: act | retarget | let go: <the owner's words, short>`), makes a card or changes the target if that was the answer, and archives the Review Growth card. The answer is the owner's OK for those steps. The card's text is never changed (I2).

**3. One extra line at most,** only when something needs the owner: a broken link or empty note in the last wiki report. Otherwise silence.

**4. Quarter weeks.** While the quarterly card is open there is no weekly check-in; the quarterly one covers it.

**5. Two cards go.** The starter vault drops:
- *Distill thoughts:* people clear Next actions anyway, and the thought filer handles anything labeled `Thought`.
- *Wiki health check:* the monthly report still runs and feeds [`self-review.md`](self-review.md).

Existing vaults keep their cards; `docs/setup.md` says how to stop one. In the owner's vault both are moved to `Repeats/Stopped/`, and open copies are archived.

## The trial

In the owner's vault first, four check-ins, skipping the week of the quarterly card.

- **Keep and ship** if the owner answers at least 2 of the 4.
- **Cut** the weekly review if fewer. The scorecard stays readable on request and the quarterly check-in stays.

Dropping the two cards doesn't wait for the trial.

## Contracts and invariants

- New line in `now.md` and new note `AI/Memory/check_ins.md` (design §4.4). `okf_check_in.py` creates the note at the first offer or answer; nothing else does.
- `weekly_review` skill rewritten. No new rule in `AGENTS.md`: the `now.md` line and the skill carry it, so sessions pay for it only when one is due. In the owner's vault skills are instruction files: changed only with their OK (I14).
- New script `okf_check_in.py` and config key `scorecard.quarterly` (default: the starter's quarterly card).
- I2 (card text is the owner's; this may archive the weekly card), I5 (no board or no card means no line).

## Non-goals

- Notifications, email or a scheduled agent session.
- Judging or encouraging. Numbers, one question, done.
- Changing the quarterly check-in.

## Acceptance criteria

- [x] WHEN an open copy of the scorecard's repeat card is on the board THE SYSTEM SHALL show one check-in line in `now.md` with the card's date.
- [x] WHEN several copies are open THE SYSTEM SHALL show one line, for the newest.
- [x] WHEN a card or the record can't be read THE SYSTEM SHALL skip it and still build `now.md`.
- [x] WHEN a second session tries to offer it the same day THE SYSTEM SHALL refuse and write nothing.
- [x] WHEN no copy is open, or the board or template is missing, THE SYSTEM SHALL show no line.
- [x] WHEN a quarterly check-in card is open THE SYSTEM SHALL show no weekly line.
- [x] THE starter vault SHALL ship only the Review Growth and Quarterly check-in repeat cards.
- [x] WHEN a check-in was offered today THE SYSTEM SHALL show no line until tomorrow, and take it out of `now.md` at once.
- [x] WHEN the owner's answer is recorded THE SYSTEM SHALL add one dated line and archive every open weekly card with its text unchanged.
- [x] IF the goal is missing or blank, or the answer is missing or unknown, THEN THE SYSTEM SHALL write nothing.
- [x] THE `weekly_review` skill SHALL name the three parts, the 80-word limit, the record line and the traits-and-journal limit.
- [x] WHEN the fresh-setup check runs THE SYSTEM SHALL pass without the two dropped cards.

## Test mapping

| Criterion | Test |
|---|---|
| offered today; recording; archiving; bad input | `tests/test_check_in.py::NowLine`, `Answer` |
| `now.md` line: open, several, none, quarterly | `tests/test_check_in.py::NowLine` |
| starter cards and skill | `tests/test_check_in.py::Starter` |
| fresh setup | `tests/test_fresh_setup.py` |
| the agent offers it well | the trial; not a unit test |

## Open questions

- None.
