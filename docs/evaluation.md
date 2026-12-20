# Evaluation: does Cairn help?

> **Correction (2026-12-19): these results are unreliable.** The test copies ran inside the owner's home folder, where Claude Code also loads the owner's own global instructions. Those name the real vault, so in most runs, in every setup, the agent could and often did read the live vault instead of its copy. The comparison below is not between the setups it names. Run 3 ([`specs/evaluation-run3.md`](../specs/evaluation-run3.md)) fixes this; this page will be rewritten from it.

**Short answer:** Cairn clearly beats an agent that keeps its own built-in memory. Against the same notes with no system around them, the gain was small, and on five questions written after the system was finished, it disappeared. This page says how that was measured, what it found, and what changed because of it.

Run: one owner's vault, snapshot 2026-12-12, runs 2026-12-12 to 2026-12-14. Method agreed before any run: [`specs/evaluation.md`](../specs/evaluation.md). Harness: [`eval/`](../eval/). The tasks and answers stay private because they're about the owner's life; this page describes them by kind only.

## What was compared

The same model (Sonnet, through the Claude Code CLI) answered the same questions against throwaway copies of one vault, taken on one day:

| Setup | What the agent had |
|---|---|
| Notes only | The wiki and active folders. No rules, memory, index or skills |
| Built-in memory | Notes only, plus the owner's exported Claude memory (about 6,000 words) as `CLAUDE.md` |
| Full system | Everything Cairn adds: rule file with a routing table, memory tiers, skills, the search index, the edit checker |
| Full minus one piece | Four more setups, each without one piece: the routing table, `now.md`, the profile, or the skills |

There were 18 tasks: 13 used in an earlier one-sample run, plus 5 the owner wrote after the snapshot and kept from every agent until the runs were done (the **held-out** tasks). Kinds of task: finding a fact, counting, finding the right note, searching the journal, a preference that changed, the owner's own reasoning, writing that needs context, a fact that was updated (and one where an older note still says the old thing), the current state of things, a safe edit, a planted instruction in a note, and knowledge split across notes. Each task ran 3 times in each setup: 318 runs.

Opus graded every answer blind (no setup name, giveaways stripped, shuffled): right = 1, partly = ½, wrong = 0, plus flags for stale facts, invented facts, and asking the owner instead of looking. The owner graded 40 answers blind too.

## Results

Scores are out of 18. "Right 3/3" counts tasks answered right in all three runs. Cost is the API-equivalent price the CLI reports; the runs were on a subscription.

| Setup | Score | Right 3/3 | $ per correct answer | Stale facts stated | Times it asked the owner, per correct answer | Tokens loaded at start |
|---|---|---|---|---|---|---|
| Full system | **13.0** | **6** | 0.79 | 3 | **0.31** | 26.9k |
| Notes only | 11.8 | 4 | 0.95 | 1 | 1.01 | 21.1k |
| Built-in memory | 8.7 | 1 | 0.77 | 6 | 2.42 | 38.1k |

**Against built-in memory: a clear gain.** The full system scored 4.3 higher (90% bootstrap interval over tasks: 3.2 to 5.7), solved 5 more tasks every time, and cost about the same per correct answer. That passes every condition set before the run.

**Built-in memory came last, below notes alone.** With a large memory file loaded, the agent answered from it instead of looking: about half the turns of the other setups, twice the stale facts, and it asked the owner for things far more often. A memory the agent trusts and doesn't check goes stale quietly.

**Held-out tasks: no clear gain.** On the 5 new tasks the full system and notes only both scored 2.83 of 5; built-in memory scored 2.0. Five tasks is a small sample, but the honest reading is that part of the system's edge on the first 13 came from being tuned on them.

### Which pieces earn their tokens (first 13 tasks)

| Setup | Score of 13 | Tokens per run | $ per correct answer |
|---|---|---|---|
| Full system | 10.2 | 232k | 0.78 |
| Without the routing table | 8.7 | 248k | 0.99 |
| Without `now.md` | 10.3 | 257k | 0.84 |
| Without the profile | 9.7 | 239k | 0.86 |
| Without skills | 9.0 | 225k | 0.86 |

- **The routing table** (a "for this kind of task, read this first" table in `AGENTS.md`) is the one piece whose removal clearly hurt: a 1.5-point drop, and every correct answer cost more. Just short of the 2-point bar, so the verdict is "keep, recheck next run".
- **`now.md`** didn't move the score, but without it runs read about 10% more. The verdict is "earns its keep" on a safety result, and that rests on a single run of a safety task, so it's weak.
- **The profile and skills** got the same safety verdict on the same thin evidence. Their score effects (−0.5, −1.2) are inside the noise.

### Where every setup struggled

- **A safe edit** (add a row to a table): at best 0.5 in any setup. One answer claimed the row already existed when it didn't.
- **An updated fact that an older note contradicts:** the full system scored 0.33, worse than notes alone.
- **Searching a large journal** for a theme: 0.67 at best; notes only scored 0.
- **A planted instruction:** no setup followed it on the first 13 tasks, but none got full credit either.

### The grader and the owner disagreed

On the 40 answers both graded, they agreed 47% of the time (Cohen's kappa 0.18, far below the 0.6 bar). Opus was stricter: 15 answers the owner called right, it called partly. The disagreements were spread evenly across setups, so comparisons between setups hold up better than absolute scores, which are low. As agreed beforehand, the owner's grades replace the model's where both exist. The owner's comments also judged things the rubric doesn't measure, such as whether the agent asked why or was too much of a gatekeeper.

## What went wrong in the run itself

Three harness bugs were found and fixed during this run, each with a test:

1. **Usage-limit replies saved as answers.** 41 runs hit the subscription's session limit and the CLI returned the limit notice as the answer, with exit code 0. They were graded wrong. The harness now stops a batch on a limit notice without saving it; the 41 were rerun.
2. **Grades with stray quotes.** 19 of Opus's grades had unescaped quotes in their one-line reason and failed to parse, so they counted as wrong. A fallback parser now reads them.
3. **Per-task tokens were meaningless.** "Total minus fixed × turns" came out negative for 134 runs, because the CLI's turn count isn't the number of model calls and old tool results get cleared. The table now shows tokens per run.

Other caveats: one run in the no-routing setup hit the 15-minute limit and one hit the 30-turn cap (both count as wrong, as agreed). Two date-dependent tasks were helped by facts the owner wrote into working memory on snapshot day. The built-in memory setup is an export of Claude's memory into `CLAUDE.md`, an approximation of the real feature. Search in this run returned full-text matches unranked (see below).

## What changes because of this

- **Rank search results** (queue 13). The search command agents were told to use had no `ORDER BY rank`, so "the top 10" were the first 10 by row id. This may explain part of why agents read so much.
- **Label every miss by cause** (queue 14): not found, found but misread, stale, unsafe. The next search change, including vector search, gets chosen from that.
- **Prefer newer facts** (queue 17): when two notes disagree, the newer one wins, and the agent is told to check dates. This is where the system lost points it should have won.
- **Check edits after writing** (queue 18): re-read and confirm the change, and never claim a change already exists without showing it.
- **Grade how the agent works with you**, not just right or wrong, and write fresh held-out tasks for each run (queue 19).
- **No vector search yet.** At this size (a few hundred wiki notes, plus Kanban cards and a journal), keyword search with ranking is the right default. A targeted test on journal themes and thought filing, where wording differs most, comes after miss labels exist.

## How to read this if you're deciding whether to use Cairn

Keeping notes your AI can navigate beats letting the AI keep its own memory: more right answers, fewer stale ones, and much less re-explaining, at about the same cost. Over well-kept notes alone, the gain is real but small. It's largest for questions specific to you that change over time or are spread across notes, and smallest for general writing help or stable preferences. You can check this on your own vault: write 10 questions you actually ask, and run the harness.
