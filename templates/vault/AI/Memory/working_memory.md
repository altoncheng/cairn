---
type: Memory
description: Durable working facts for every AI agent, one section per topic, each with a verified date, review period and sources.
tags:
- AI
- memory
---
# Working Memory

Facts that change over weeks to months. Every agent reads and writes this file, so a fact learned in one tool is known in all of them.

**Rules for agents**
- Read only the sections your task touches; `now.md` and the `> health:` line in `AI/System/log.md` list stale ones.
- **Stale section + your task touches it:** re-read its sources, fix the facts, set `verified` to today.
- **Learned a durable fact or preference?** Write it here (or in `profile_light.md` if it's slow-changing behavior).
- Freshness line, directly under each heading: `> verified YYYY-MM-DD · review every N days · sources: [[Note]], [[Folder/Note]]`. A section is stale when a source changed after the verified date, a source is missing, or the review period has passed.
- One fact, one home: if a note already holds the detail, point to it.

## How to work with me
> verified {{TODAY}} · review every 90 days

- Example: decide from precedent; once a pattern is set, apply it instead of asking again.

## Coming up
> verified {{TODAY}} · review every 7 days

- Dated commitments only, one per line as `- YYYY-MM-DD: what`. `now.md` shows the next 14 days and flags past items; delete them once done.

## Task system
> verified {{TODAY}} · review every 60 days

- The board is `Active/Tasks`; Next actions is the inbox. I clear it every day or two.
