---
type: Skill
description: File captured thoughts (not tasks) from the board's inbox into the right wiki notes, using the Thought/Proposed/Approve labels.
---
# Organize inbox thoughts

**Use when:** thoughts pile up in Next actions, or the owner asks to file or clean up notes on the board.

## Steps

1. List the inbox cards that are thoughts, not tasks (no action verb, no deadline; an idea, a quote, an observation).
2. Ask the owner to label them `Thought`, or with their go-ahead add the label yourself; touch no other part of the card.
3. `okf_file_thoughts.py` (every 30 minutes) proposes a home for each one (`file_to` on the card, label `Proposed`). The owner checks it and labels it `Approve`, or edits `file_to` first.
4. On `Approve` the script appends the card's text word for word under the chosen heading and archives the card.

## Rules

- Never rewrite card text, and never file a card the owner didn't approve.
- Homes follow [[Where Things Go]].
