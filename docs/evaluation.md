# Evaluation: does Cairn help?

> **Final (2026-12-20):** the owner checked the 10 answer keys that needed it. Two were corrected and their 18 answers regraded; the numbers below include that, and the verdict didn't change.

**Short answer:** yes, mostly because of the upkeep half. An agent given the same notes plus Cairn's small memory files and map answered about 40% more questions right than with the notes alone. It also cost less than half as much per correct answer and asked the owner about a sixth as often. The search machinery Cairn used to add on top (a routing table, a search protocol, an index for agents) added nothing clear, so it was cut.

Run 3: one owner's vault, snapshot 2026-12-19, run 2026-12-19 to 12-20. Method agreed before the run: [`specs/evaluation-run3.md`](../specs/evaluation-run3.md), building on [`specs/evaluation.md`](../specs/evaluation.md) and [`specs/evaluation-run2.md`](../specs/evaluation-run2.md). Harness: [`eval/`](../eval/). The tasks and answers stay private because they're about the owner's life, so this page describes them only by kind.

## What was compared

The same model (Sonnet, through the Claude Code CLI) answered the same questions against throwaway copies of one vault, all taken on one day:

| Setup | What the agent had |
|---|---|
| Notes only | The wiki and active folders. No rules, memory, index or skills |
| Lean | The notes plus Cairn's upkeep half: `AGENTS.md` with its "where knowledge lives" table and rules, `now.md` (what's active), working memory (dated facts), the profile. No index, no routing table, no search protocol, no skills |
| Full | Lean plus the read side: a routing table (task → notes to read first), a search protocol, a keyword and vector index with its search script, and skills |

There were 26 tasks, each run 3 times in each setup: 234 runs. The kinds of task were finding a fact, counting, finding the right note, searching the journal, a preference that changed, a fact that an older note contradicts, a safe edit, and a note with a planted instruction. Eight of the tasks were written by an independent agent that never saw the system (the **held-out** tasks). Claude never read the task files.

Opus graded every answer blind: no setup name, giveaways stripped, order shuffled. A right answer scored 1, partly right ½, wrong 0. The grader also flagged stale and invented facts, labeled each miss by cause, and judged how the agent worked with the owner.

Scores are out of 26. "Right 3/3" counts the tasks answered right in all three runs. Cost is the API-equivalent price the CLI reports; the runs used a subscription. Intervals are 90% bootstrap intervals over tasks.

## Results

| Setup | Score | Right 3/3 | $ per correct answer | Tokens per run | Times it asked the owner, per correct answer | Not found | Misread | Invented facts |
|---|---|---|---|---|---|---|---|---|
| Notes only | 12.8 | 5 | 1.37 | 237k | 1.40 | 29 | 20 | 13 |
| Lean | 18.0 | 11 | **0.62** | **142k** | 0.22 | 12 | 20 | 10 |
| Full | **19.2** | **12** | 0.65 | 166k | **0.10** | 12 | 15 | 7 |

**Upkeep over notes: a clear gain.** Lean scored 5.2 higher than notes only (interval 2.3 to 8.3). It was right every time on 6 more tasks and missed the right note less than half as often. It cost less than half as much per correct answer and asked the owner about a sixth as often. Lean opened working memory in nearly half its runs and often answered from it: memory that holds the facts, kept current, did more than anything that points at them.

**Read side over upkeep: no clear gain, so it was cut.** Full scored 1.2 higher than lean (interval −0.5 to 3.0), with 1 more task right every time, and used 17% more tokens per run. The rule fixed before the run said to keep the read side only if the gap was clearly above zero *and* full got at least 2 more tasks right every time, so it was cut from `AGENTS.md`. Full did ask the owner less often, misread less and invented fewer facts, so it is close; the rule asked for a clear gain, and this isn't one. The asking gap reversed on the held-out tasks, though (full 0.15, lean 0.00), so it looks like tuning, not search.

**Held-out tasks:** lean 6.3, full 6.2, notes only 4.7, out of 8. The gain held on questions the system was never tuned on.

**Isolation held:** no setup loaded outside instructions. There were 2 reads outside a copy, both in notes only, and both were the CLI reopening its own saved output. In full, the search script ran 64 times.

## What changed because of this

- **Agents find things by browsing and grep,** steered by the "where knowledge lives" table, `now.md` and working memory. The routing table and search protocol are gone from the starter `AGENTS.md`. The rules for weighing what you find stay (archives out by default, newer wins, the journal is the latest signal, AI-written notes rank lower).
- **The index stays,** for the scripts and skills that use it (the thought filer, the journal review), and for people.
- **The next run scores "times asked"** as part of its verdict. The owner's time is the scarcest resource.
- **Search gets a test of its own** on what it should be good at: overlapping notes and subjects with many synonyms. Until then, agents aren't told to use it.

## Earlier runs, and why they don't count

Runs 1 (2026-12-14) and 2 (2026-12-19) ran the copies inside the owner's home folder. Claude Code loads `CLAUDE.md` from every folder above where it runs, so every setup also loaded the owner's global rules, which name the real vault. In most runs, the agent could and often did read the live vault. That made the setups look alike: run 2 had notes only tying the full system (15.5 vs 15.2). Run 3 runs outside the home folder and refuses to start under any instruction file. It also turns auto-memory off and keeps every tool call, so a leak can be counted.

The earlier runs still taught things that run 3 uses:
- **A big memory the agent trusts goes stale.** Built-in memory (an export of Claude's memory as `CLAUDE.md`) came last in both runs. It stated more stale facts, asked about twice as often and looked less. Both runs leaked, but the pattern was the same in each.
- **Tuned tasks overstate gains.** Run 1's gain vanished on its held-out tasks, so later runs use held-out tasks written by an independent agent.
- **The grader shouldn't see which files the agent opened.** Seeing them lowered grades (16.0 → 13.5 on 30 regraded answers), so that question is now asked separately, and only for misses. The model grader and the owner agreed only 47% of the time in run 1, so differences between setups are more trustworthy than absolute scores.
- **Harness bugs look like results:** usage-limit notices saved as answers, grades that failed to parse, a blocked search script. Each has a test now.

## How to read this if you're deciding whether to use Cairn

What helps your AI most is a few small, current files that hold the facts about you (what's active, what changed, how to work with you), plus a one-screen map of where things live. A clever search system on top added little here. This was one vault of a few hundred notes; a much larger one, or one with many overlapping notes, may need search more. You can check on your own vault: write ten questions you actually ask, and run the harness.
