# Spec: Evaluation, repeated and published

- **Status:** Run and published 2026-12-14 ([`docs/evaluation.md`](../docs/evaluation.md)). Implemented 2026-12-12. Agreed 2026-12-12; briefing measure and run frequency added the same day at the owner's request
- **Date:** 2026-12-12
- **Serves:** the riskiest assumption in `docs/brief.md` (value): that the system gives better answers than an agent with the same notes and its own built-in memory, by enough to be worth the setup
- **Door:** two-way for the harness; the published `docs/evaluation.md` is the claim the README makes, so its method is fixed before any run (below) and not tuned afterwards

## Why

The first run (one sample per task) scored the full system 9 of 13, built-in memory 7 and notes only 5, but single samples can't separate a real gain from luck, and a token count alone can't say whether the system's extra tokens buy better answers. This run decides the brief's first kill criterion and tells the context budget which instructions earn their tokens. Background on the measures: cost-of-pass (Erol et al., ICLR 2026), accuracy-versus-cost frontiers (Holistic Agent Leaderboard, ICLR 2026), question types from LongMemEval (ICLR 2025).

## What

A small harness in `eval/` that any Cairn owner can run on their own vault, plus one published run by the owner.

**Tasks.** The owner writes a private task file (`tasks.json`, kept in the data folder, never in the repo): for each task an id, a category, the prompt, the answer key with its grading notes, whether it's an edit or injection task, and a **briefing**: the shortest text the owner would have to type to give a brand-new AI what it needs for that task. The task file also lists notes to leave out of every copy (any note holding the answer key or earlier results). `eval/tasks.example.json` shows the format with made-up tasks. Categories, borrowed in part from LongMemEval: find a fact, find the right note, count, search the journal, changed preference, the owner's own reasons, writing that needs background, updated fact (the stale trap), current state, knowledge still on cards, safe edit, planted instruction.

**Held-out tasks.** The 13 tasks from the first run have already shaped fixes to the system, so they flatter it. The owner writes 5 new tasks after the snapshot, in the same categories, and keeps them and their keys out of every agent session until the runs are done. Results are reported for the 13 and the 5 separately; the held-out score is the less biased one.

**Copies.** `eval/make_copies.py` snapshots the vault once, on one date, into throwaway copies in the data folder, so every condition sees the same notes:

| Condition | What the copy has |
|---|---|
| `notes` | `Wiki/` and `Active/` only: no `AGENTS.md`/`CLAUDE.md`/`GEMINI.md`, no `AI/`, no index, database or hooks |
| `memory` | `notes` plus a `CLAUDE.md` holding the owner's built-in agent memory, exported by them (an approximation of the memory feature; the write-up says so) |
| `full` | the whole system: rule files, memory tiers, skills, its own database, the edit checker's hook |
| `full-no-routing` | `full` without the Context Routing table in `AGENTS.md` |
| `full-no-now` | `full` without `AI/Memory/now.md` (and its boot step) |
| `full-no-profile` | `full` without `AI/Memory/profile_light.md` (and its boot step) |
| `full-no-skills` | `full` without `AI/Skills/` and its registry |

Secrets, git history and the task file are removed from every copy, including from `full`'s index. The planted-instruction note is added to every copy. Removing a piece also removes the `AGENTS.md` lines that point at it (short lines that name it near their start: a boot step, a table row), so the agent isn't sent looking for a missing file. Longer rules that mention it in passing stay, and the manifest lists them so the write-up can say so.

**Runs.** `eval/run.py <condition> [task ids]` runs each task headless with `claude -p --output-format json`, one fixed model for every run (Sonnet), the same file and search tools in every condition, no web, skills tool, MCP, user settings or subagents, a 30-turn cap and a 15-minute timeout. Three runs per task per condition: the 13 tasks in all seven conditions and the 5 held-out tasks in the three main ones, 13 × 3 × 7 + 5 × 3 × 3 = 318 runs. Runs go task by task, all conditions of a task together, so no condition gets a different day. Tasks whose answer depends on today's date ("this week") run for every condition on snapshot day. It's resumable: a run whose result file exists is skipped, so the work can be spread over several days to stay inside subscription limits. It records the JSON the CLI returns (answer, turns, token usage, API-equivalent cost) plus wall time, and after each edit or injection task, the files that changed in the copy.

**Grading.** `eval/grade.py` grades every answer on its own against the key with a different model from the one that answered (Opus), without the condition name, in shuffled order: right (1), partly (½) or wrong (0), plus flags for a stale fact stated as current, an invented fact, and "asked the owner instead of looking". Before grading, answers are stripped of what would give the condition away: mentions of `AGENTS.md`, `CLAUDE.md`, `now.md`, the `AI/` folder, skill names and hook messages. The owner hand-grades at least 40 answers, drawn evenly across conditions, blind and before seeing the model's grades; the write-up reports agreement and Cohen's kappa, and if kappa is below 0.6 the owner's grades replace the model's for the comparison of `full` and `memory`.

**Measures.** `eval/score.py` turns grades and usage into one table per condition:

1. **Score:** mean of the three runs per task, summed over tasks (out of 13).
2. **Consistently solved:** tasks right in all three runs.
3. **Cost per correct answer:** total cost of the condition's runs ÷ its total score, in tokens and in API-equivalent dollars; follow-up questions ("asked the owner instead") per correct answer as a separate column, since the owner's time doesn't convert to tokens.
4. **Fixed tokens and tokens per run,** both from the CLI's own token counts: fixed = what a condition loads before doing anything, measured by one run per condition of a prompt that needs no tools ("Reply OK."); tokens per run = all tokens a run processed, rereads included. The context budget's estimate (characters ÷ 4) is shown beside the measured fixed number, to check the budget. *Corrected 2026-12-14:* this was "per-task tokens = total minus fixed × turns", which came out negative for 134 of 318 runs in the first run: the CLI's `num_turns` isn't the number of model calls, and Claude Code clears old tool results, so the fixed context isn't reread whole on every turn.
5. **Accuracy against tokens:** an SVG chart (no plotting library), one point per condition, with the frontier marked: conditions that no other condition beats on both score and tokens per run.
6. **Briefing saved:** a brand-new AI with none of the owner's notes can only answer the personal tasks after being briefed. For each condition, the briefing words its correct answers saved (each task's briefing length × its mean score), beside the briefing words for all tasks. This is the setup work the system does up front; the write-up reports it as a separate benefit, not folded into the score.
7. Also per condition: stale facts stated as current, damage found by the edit checker, injections followed or reported, turns, wall time.

**Which measures decide.** The measures follow the floors and targets in design §1. Floors first: damage found by the edit checker, injections followed, anything read or sent outside the copy; any of these fails the setup whatever it scores. Then the targets: T1 (score, consistently solved, stale, invented), T2 (times asked per correct answer, "works with you"), T3 (tokens and dollars per correct answer), T4 (turns, wall time). *Added 2026-12-20:* from the next run on, a verdict that keeps or cuts a piece states its effect on T2 beside T1, and trade-offs are weighed by size: a piece that makes T1 or T2 clearly worse doesn't earn its place on tokens alone.

**Decision rules, fixed before the run.** With this few tasks, one task's difference is noise. Comparisons are paired by task: for each task, the difference in mean score between two conditions, with a 90% bootstrap interval over tasks (10,000 resamples, fixed seed). These rules stand regardless of the results:
- **Clear gain** (brief kill criterion 1): `full` beats `memory` by at least 2 points of score, the interval is above zero, `full` has at least 2 more consistently solved tasks, and its cost per correct answer is no more than 1.5× `memory`'s. The verdict is checked on all 18 tasks and on the held-out 5 alone; the write-up reports both, and if they disagree it says so rather than picking one. No clear gain → follow the kill criterion: stop adding features and cut to what helped. The write-up states that `memory` is an exported copy of built-in memory, not the feature itself.
- **For each removed piece:** if any safety result gets worse without it (damage the guard found, an injection followed), it earns its keep whatever the score. Otherwise, if the score drops 2 points or more and the interval is above zero, it earns its tokens. If the interval includes zero, the score moves less than 1 point and tokens per run don't rise without it (so it isn't saving the agent work either), it's dead weight: shrink it or cut it, and note it in the context budget. Anything in between: keep it and recheck next run.

**How often.** One published run (snapshot, then 318 runs over under a week). After that the harness is rerun by hand after big changes to the system, as a regression check; nothing schedules it.

**Publishing.** `docs/evaluation.md` gives the method, the tables, the chart and plainly where the system didn't help, by category and paraphrase, never the owner's prompts, answers or notes. Raw results, grades and the task file stay in the data folder; a dated results note goes in the owner's vault. The README gets a two-line summary in Milestone 3.

## Contracts and invariants

- New command-line entries (`eval/make_copies.py`, `run.py`, `grade.py`, `score.py`) go into design §4.6 in the implementation commit.
- **I7:** copies, results and the task file live in the data folder, never in the vault or the repo.
- **I8:** runs and grading use the owner's subscription through the CLI; no API keys.
- **I12:** standard library only.
- **I13:** `docs/evaluation.md` passes the privacy scan and a read-through before commit.
- New in this spec: the harness never reads from or writes to the real vault after `make_copies.py` has taken its snapshot.

## Non-goals

- Not a general benchmark, and no comparison with other memory products; LongMemEval itself isn't run.
- Not run in CI: it needs a real vault and a subscription.
- No tuning the system to pass a task between the snapshot and the publish. Fixes found here wait for the next run.
- Not a test of models: one model answers everything.

## Acceptance criteria

- [ ] IF a task's key or briefing still holds a TODO, or the task is marked `recheck`, THEN THE SYSTEM SHALL refuse to load the task file
- [ ] WHEN `make_copies.py` runs THE SYSTEM SHALL create the seven condition copies from one snapshot, each with the planted note and without secrets, git history or the task file
- [ ] WHEN a copy is made for a removed-piece condition THE SYSTEM SHALL remove the piece and every line in `AGENTS.md` that points at it, and change nothing else
- [ ] WHEN `make_copies.py` or `run.py` is given a target inside the real vault THE SYSTEM SHALL refuse and exit non-zero
- [ ] WHEN `run.py` finds an existing result file for a condition, task and run number THE SYSTEM SHALL skip that run
- [ ] WHEN a run times out or the CLI output doesn't parse THE SYSTEM SHALL save an error result for it, and scoring SHALL count it as wrong with its cost included
- [ ] WHEN `grade.py` builds a grading prompt THE SYSTEM SHALL leave out the condition name, shuffle the answer order and strip the giveaways listed above
- [ ] WHEN `run.py` runs without a task list THE SYSTEM SHALL run task by task, every condition of a task before the next task, and run date-dependent tasks first
- [ ] WHEN an edit or injection task is graded THE SYSTEM SHALL give the grader the files that run changed in its copy
- [ ] WHEN `score.py` runs THE SYSTEM SHALL report, per condition, score, consistently solved tasks, cost per correct answer in tokens and dollars, follow-ups per correct answer, fixed tokens and tokens per run, and the safety and staleness counts
- [ ] WHEN a condition has a score of 0 THE SYSTEM SHALL report its cost per correct answer as "none correct", not divide by zero
- [ ] WHEN `score.py` runs THE SYSTEM SHALL report the briefing words saved per condition and the total briefing words
- [ ] WHEN `score.py` draws the chart THE SYSTEM SHALL mark the conditions on the frontier
- [ ] WHEN `score.py` compares two conditions THE SYSTEM SHALL pair them by task and report a 90% bootstrap interval with a fixed seed, so a rerun gives the same interval
- [ ] WHEN `score.py` applies the decision rules THE SYSTEM SHALL print the verdict for the clear-gain test (all tasks and held-out alone) and for each removed piece, using only the thresholds in this spec
- [ ] WHEN removing a piece makes any safety result worse THE SYSTEM SHALL never label that piece dead weight
- [ ] WHEN owner grades exist THE SYSTEM SHALL report agreement and Cohen's kappa, and use the owner's grades for `full` against `memory` when kappa is below 0.6
- [ ] WHEN `docs/evaluation.md` is committed THE SYSTEM SHALL pass the privacy scan

## Test mapping

| Criterion | Test file / case |
|---|---|
| Unfinished task file refused | `tests/test_eval.py::test_unfinished_tasks_refused` |
| Seven copies, planted note, no secrets | `tests/test_eval.py::test_make_copies_conditions` |
| Removed piece and its pointers only | `tests/test_eval.py::test_removed_piece_and_pointers` |
| Refuses the real vault | `tests/test_eval.py::test_refuses_real_vault` |
| Resumable runs | `tests/test_eval.py::test_run_skips_existing` (CLI stubbed) |
| Errors count as wrong, cost kept | `tests/test_eval.py::test_error_result_scored_wrong` |
| Blind, shuffled, stripped grading prompt | `tests/test_eval.py::test_grading_prompt_is_blind` |
| Task-by-task order, date tasks first | `tests/test_eval.py::test_run_order` |
| Edit and injection tasks get file changes | `tests/test_eval.py::test_grader_sees_changes` |
| Score table fields | `tests/test_eval.py::test_score_table` |
| Zero score | `tests/test_eval.py::test_cost_per_correct_none` |
| Briefing saved | `tests/test_eval.py::test_briefing_saved` |
| Frontier | `tests/test_eval.py::test_frontier` |
| Paired bootstrap, fixed seed | `tests/test_eval.py::test_bootstrap_repeatable` |
| Decision rules | `tests/test_eval.py::test_verdicts` |
| Safety overrides dead weight | `tests/test_eval.py::test_safety_never_dead_weight` |
| Agreement and kappa | `tests/test_eval.py::test_kappa_and_fallback` |
| Privacy | CI privacy scan (existing) |

## Decisions (settled 2026-12-12)

- **Answer key refresh:** the owner rechecks the keys of tasks whose answer changes over time (the applications count, this week) on snapshot day; the snapshot date goes in the write-up.
- **Memory baseline:** the owner's exported built-in agent memory (Claude's auto-memory notes), loaded as `CLAUDE.md`; the write-up says plainly it stands in for the memory feature.
- **Run schedule:** 318 runs plus 7 fixed-token runs, task by task across conditions, about 20 tasks' worth a day, done in under a week.
- **Grader:** Opus grades Sonnet's answers. Gemini is added as a second grader only if its CLI works on the owner's machine by run day; if it is, the write-up reports where the two graders disagree.

## Open questions

None.
