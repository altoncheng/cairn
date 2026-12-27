# Spec: Cairn reviews itself (queue 25)

- **Status:** Agreed 2026-12-26; the script is on hold until a second review by hand
- **Date:** 2026-12-26
- **Serves:** Journey 6 (instructions that keep up)
- **Door:** one-way once the script ships (a new note, a new history file, a new flag); the hand-run first review is two-way

## Targets

T2, the owner's time, and T3, tokens: find parts that cost something and aren't used. Known by proposals the owner accepts and by whether the number each one named moves by the next review. Cost: about 10 minutes of the owner's time a month and one agent session. Privacy floor: counts and file names only, on this machine only; nothing is sent anywhere.

## Why

Cairn's evaluation says whether answers are right. Nothing says whether the system is *used*. Two of the starter's four repeating cards turned out to add little, and a wrong scorecard number (0 weeks with commits, really 4) had gone unnoticed. A regular look at Cairn's own numbers should catch both. This replaces the monthly Wiki health card, whose report becomes one input.

## What

**Monthly, or whenever asked** ("review Cairn"). Two parts, like the journal review:

**1. A script gathers facts** (`okf_self_review.py`, no AI). It writes one page, `AI/System/Cairn Review.md`, with this month beside last month:

| Question | Numbers | Where from |
|---|---|---|
| Are the cards used? | per repeat card: made, archived, still open, oldest open | the board |
| Is filing used? | thoughts filed, waiting for approval, waiting over 7 days | the board |
| Are check-ins answered? | offered weeks, answers by kind | `check_ins.md` |
| Is memory kept current? | stale sections and for how long; past items not cleared | working memory |
| Are the instructions lean? | each file against its budget | the context budget |
| Does the edit checker earn its place? | edits stopped, changes accepted | a new count, kept from now on |
| Are the notes healthy? | broken links, empty notes, sync warnings | the wiki and sync reports |
| Do the scheduled jobs work? | failures per job | the run records behind the health line |
| Can the numbers be trusted? | sources that gave nothing, and any measure stuck at 0 or "no data" for a month | all of the above |

**2. An agent assesses** (skill `cairn_review`): at most **three** proposals, each with the number behind it, the target it should move, what it costs, and one of *cut*, *fix*, *change*. It opens with what became of last month's proposals. "Nothing worth changing" is a good result and is said in one line.

**The owner decides.** Cairn never changes itself: accepted changes to instructions or cards are made then, changes to Cairn's code become a queue row. Declined proposals are recorded with the reason and not raised again unless their number changes clearly.

**How it comes up:** when a month has passed since the last review, `now.md` shows `- Cairn review due`, offered under the same manners as the [weekly check-in](weekly-check-in.md) and never in the same session as one.

**Unused isn't useless.** The edit checker might stop one edit a year and be worth it. A low number earns a question, not a cut, and safety parts are judged against the floors (design §1), not use.

## Order of work

1. **A first review by hand** in the owner's vault, using the files that exist today. It shows which numbers lead to a decision.
2. Only the numbers that did go into the script, then the tests and code below. If the first review yields no proposal the owner accepts, stop here and keep it as something to ask for.
3. Ship after it has run twice in the owner's vault. It doesn't hold up 0.1.

**Kill criterion:** three reviews in a row with no accepted proposal: drop the monthly prompt and keep it on request.

## Contracts and invariants

- New generated note `AI/System/Cairn Review.md`; monthly counts in `<data dir>/self-review/YYYY-MM.json` (I7); the edit checker keeps a count of stops and accepts, with no note text.
- I5 (a missing source is named, never shown as 0), I8 (the script uses no AI), I14 (scripts don't write instructions), I13.

## Non-goals

- Changing anything without the owner.
- Sending usage data anywhere, including to Cairn's authors.
- Reading the journal, or judging the owner. It reviews Cairn, not the person.
- Replacing the evaluation, which tests whether answers are right.

## Acceptance criteria

Settled after the first review by hand; these hold whatever it finds.

- [ ] WHEN the script runs THE SYSTEM SHALL write the review page and this month's counts, with last month's beside them when they exist.
- [ ] WHEN a source is missing or can't be read THE SYSTEM SHALL name it as missing, never as 0.
- [ ] WHEN it runs twice in a month THE SYSTEM SHALL replace that month's counts, not add to them.
- [ ] THE page and counts SHALL contain no card text, note text or journal text.
- [ ] WHEN the edit checker stops or accepts an edit THE SYSTEM SHALL add one to that month's count, and a failure to count SHALL never change its verdict.
- [ ] WHEN a month has passed since the last review THE SYSTEM SHALL show one line in `now.md`, and none otherwise.
- [ ] THE `cairn_review` skill SHALL cap proposals at three and require a number, a target and a cost for each.

## Test mapping

| Criterion | Test |
|---|---|
| page, counts, missing sources, reruns, no text | `tests/test_self_review.py::Gather` |
| edit checker counts | `tests/test_self_review.py::GuardCounts` |
| `now.md` line | `tests/test_self_review.py::NowLine` |
| skill rules | `tests/test_self_review.py::Skill` |

## Decisions

- **Session logs** (the owner, 2026-12-26): the review may count what agents open from Claude Code's session logs, as an opt-in setting that is off by default. It reads only tool names and paths inside `AI/`, and keeps only counts.

## Open questions

- Is the script worth building? The first review (2026-12-26) led to three accepted proposals, all from file sizes, job logs and session counts. Two weeks of data were too few to judge which skills or files earn their place, so a second review by hand comes first.
