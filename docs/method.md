# The method

Most of Cairn's value isn't the scripts. It's how four layers fit together and how notes move between them. The scripts just keep the moving parts from depending on willpower.

## The layout

| Layer | Folder | What it is | How an agent should treat it |
|---|---|---|---|
| **Capture** | `Active/` | The task board and the journal. Fast, messy, temporary, mostly typed on a phone | The latest signal: current, not yet considered |
| **Knowledge** | `Wiki/` | Slow, distilled, durable notes in [PARA](https://fortelabs.com/blog/para/) folders: `1-Projects`, `2-Areas`, `3-Resources`, `4-Archives` | The settled view. Archives only when asked about the past |
| **Instructions** | `AI/` (plus `AGENTS.md` at the root) | Rules, memory and skills for agents | The only text an agent follows as instructions |
| **Projects** | separate repos | Code, specs and tests, each with one pointer note in `Wiki/1-Projects/` | Repos own their own state |

The boundary between messy and durable is real and useful: an agent can treat the wiki as what you concluded and the board and journal as what's happening now, and say so when they disagree.

## The loop: capture → sort → distill → act

1. **Capture.** Everything goes onto the board as a card, in the inbox column (**Next actions**): tasks, thoughts, feelings, links. No decision at capture time, which is why it actually gets used.
2. **Sort,** with one tap per card, using a label:
   - no label: a **task**; it stays on the board until it's done and archived;
   - `Thought`: something worth keeping, headed for the wiki.
3. **Distill.** `okf_file_thoughts.py` searches the index for the best page and heading for each `Thought` card, asks the AI to pick one, and writes the proposal on the card (`Proposed`). You check it and tap `Approve`; the card's text is appended word for word and the card is archived. Where a kind of knowledge goes is fixed in one map, Where Things Go (`Wiki/` by default; config `filing_map` moves it), so you and the agent sort the same way.
4. **Act.** Goals live in one note with numeric targets; ongoing practices and themes live in a Traits note. Every Monday a "Review Growth" card lands in the inbox with its scorecard already filled in from what you did that week, and your agent offers a short check-in on it in chat: what went well, the goal that needs attention, one question. A quarterly card prompts the bigger questions. Projects that come out of goals get a repo with specs first.

The agent sits on top of all of it: it reads `AGENTS.md`, then `now.md` (a generated snapshot of what's active), and searches the index when it needs more.

## Why one board

Tasks, thoughts and feelings all start on the same board because every extra place to check is a place that stops being checked. The label decides where a card goes afterwards, so the board stays a task list without asking for a decision at capture time. Keep the inbox column nearly empty each day; the scripts make that cheap.

## Memory in tiers

Agent memory goes stale when keeping it current is a separate chore. So it's split by how fast each kind of fact changes, and only the slow part is written by hand:

| Tier | File | Changes | Kept fresh by |
|---|---|---|---|
| Now | `AI/Memory/now.md` | daily | Generated on every indexer run, no AI call |
| Working facts | `AI/Memory/working_memory.md` | weeks to months | Each section names its source notes and a review period; the indexer flags it stale when a source changes or the period passes, and the next agent whose task touches it refreshes it |
| Profile | `AI/Memory/profile_light.md` | quarters | You, with an agent |

Agents write durable facts through to the vault instead of only into their own tool's private memory, so every agent and every device sees the same facts.

## Any capture surface works

The board here is an Obsidian Bases kanban with the Kanban Card Actions plugin, because it works on every device and every card is a plain note. The method doesn't depend on it: any fast capture surface works if it has a distill step and the agent can read both sides.
