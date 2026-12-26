---
type: Skill
description: "The weekly check-in, offered in chat: one thing that went well, the goal that needs attention, one question. Also for \"how am I doing\"."
---
# Weekly check-in

**Use when:** `now.md` says a weekly check-in is due, or the owner asks "how am I doing" or "how's my week".

## Offering it

- Finish the owner's own request first, then offer it at the end of that answer. Never during project work in a code repo.
- Offer it **once** a day, across all sessions. Run `python3 AI/Scripts/okf_check_in.py --offered` first: if it says it was already offered today, stop there. If the owner ignores it or says "not now", drop it.

## What to say (under 80 words)

Read the newest open Review Growth card on the board for the numbers; the repeat template has fresher ones if the card is days old.

1. One thing that went well, with its number.
2. The one goal that most needs attention, with its number.
3. One question: act on it, change the target, or let it go this week?

Add one more line only if `now.md` shows broken links or empty notes in the wiki.

## When the owner answers

1. Run `python3 AI/Scripts/okf_check_in.py --goal "<goal>" --answer act|retarget|letgo --note "<their words, short>"`. It records the answer in `AI/Memory/check_ins.md` and archives the card.
2. **act:** add a card for the action they named. **retarget:** change that goal's line under `## Targets` in [[Goals]].
3. If the card has a **Projects** block, ask keep, change or kill for each project in it, and write the answer in that project note's status log.

## Rules

- Goals and numbers only. Don't bring up traits or journal text unless the owner does.
- Numbers first, no pep talk and no scolding. "Let it go" is a good answer.
- A measure at 0 or "no data" may be broken: check its source before calling a goal behind.
- The owner's answer is the OK for these steps and nothing more. Never change a card's text.
