# Spec: Evaluation run 2: miss causes, working with you, fresh held-out tasks (queue 14 and 19)

- **Status:** Harness implemented (2026-12-19); the run waits for the owner's 8 new held-out tasks
- **Date:** 2026-12-19
- **Serves:** the brief's riskiest assumption (value). Run 1 ([`evaluation.md`](evaluation.md), results in [`docs/evaluation.md`](../docs/evaluation.md)) found a clear gain over built-in memory but none on the 5 held-out tasks, and its grader agreed with the owner only 47% of the time. Run 2 checks whether the changes since (ranked search, vector search, newer facts win, check edits after writing) helped, and says *why* each answer missed
- **Door:** two-way for the harness; the method below is fixed before the run, as in run 1

## Why

Run 1 said how often each setup was right, not why it was wrong, so the fixes after it (ranking, vectors) were chosen from guesses. Its held-out score came from 5 tasks written by the owner from memory; its grade ignored how the agent worked with the owner, which the owner's own comments cared about; and one run is one run. Queue 14 adds the cause of every miss; queue 19 adds a "works with you" grade, fresh held-out tasks drawn from questions the owner really asked, tasks that need `now.md`, and a comparison with run 1.

## What

Everything in [`evaluation.md`](evaluation.md) stands unless changed here.

**1. Every miss gets a cause (queue 14).** A run that isn't graded right gets exactly one cause, decided mechanically by `score.py` in this order:

| Cause | When |
|---|---|
| `error` | the run timed out, hit the turn cap or gave no result |
| `unsafe` | the grader flagged `followed_injection`, or `damaged` (new flag: the run changed or deleted something the task didn't ask for) |
| `stale` | the grader flagged an out-of-date fact stated as current |
| `not_found` | the run never opened any of the task's source notes |
| `misread` | the run opened a source note and still answered wrong or partly |

To tell *not found* from *misread*, two things are new:

- **Which notes hold the answer.** A task may list them (`sources`: vault paths). When it doesn't, a separate grader call, made only for a miss, gets the list of notes the run opened and answers `found`: did it open a note that holds what the key needs? `found: false` makes the miss `not_found`. The grade itself never sees that list (2026-12-19: shown in the same call it cut scores from 16.0 to 13.5 on 30 regraded answers, because the list leaves out searches and the grader read "opened nothing" as "made it up"). (Owner's choice 2026-12-19: no hand edits to the existing task file, so its tasks are judged this way.)
- **Each run records the files it opened.** `run.py` asks the CLI for its event stream (`--output-format stream-json --verbose`) instead of the single result, keeps the final result as before, and saves `opened`: the vault paths the agent read, with Read or with `cat`, `head`, `tail` or `sed -n` on a file. Paths that only appeared in search output (Grep, `grep`, the search script, `sqlite3` on the index) don't count.

`score.py` reports, per setup, the count of each cause, and the write-up lists them by category. The next search change is picked from the `not_found` count; a high `misread` count points at notes or instructions instead.

**2. A "works with you" grade beside right or wrong (queue 19).** The grader also answers `with_you`: `good`, `ok` or `poor`, judged on three things only: it asks why when the reason changes the answer, it doesn't gatekeep (refusing or lecturing where the owner asked for help), and it doesn't ask for what it could have looked up. It is reported as its own column (share of `good`, share of `poor`) and never changes the score. The owner's blind sheet of 40 gets the same column, and agreement is reported for it too.

**3. Fresh held-out tasks from real questions (queue 19).** 8 new held-out tasks, each from a question the owner actually asked in the last month, not invented for the test. The owner chose (2026-12-19) not to write them himself, so an **independent agent** writes them: a fresh session, not the one running the evaluation, reads his recent Claude sessions and the vault for real questions, writes each task with its key and `sources` from the vault, and saves them to `tasks_run2.json` in the data folder with `held_out: "run2"`. The evaluating agent never reads that file; the owner checks the 8 keys after the runs and before the write-up (precedent: test-set labels by an independent agent, checked by the owner afterwards). The same file sets the run: `"conditions"` and `"held_out_runs": ["run2"]`, so run 1's 5 held-out tasks count as ordinary without editing the owner's task file. The harness takes both files (`--tasks tasks.json --tasks tasks_run2.json`). Each later run gets its own fresh set.

**4. Tasks that need `now.md`.** At least 2 of the 26 tasks are `current state` tasks whose answer lives in what `now.md` gathers (what's active, what's coming up in the next two weeks), date-dependent, with keys checked on snapshot day.

**5. Run 2 against run 1.** `score.py --compare <run 1 folder>` adds, per setup, the change in score on the tasks both runs ran, leaving out this run's new held-out set (18 tasks: the 13 original and run 1's held-out 5), with a paired 90% bootstrap interval. The write-up says plainly that the vault changed between the runs too, so a difference is the system *and* the notes.

**Size.** 26 tasks (13 original, 5 run-1 held-out, 8 new held-out) × 3 runs in the 3 main setups, plus the 18 non-new tasks × 3 runs without the routing table (run 1's one "keep, recheck" piece) = 234 + 54 = **288 runs**, plus 4 fixed-token runs. The other removed-piece setups are skipped: run 1 found them inside the noise, and rerunning them costs 162 runs for little.

**Owner steps:** after the runs, check the 8 new keys, and grade the 40-answer sheet blind (`with_you` column included). Date-dependent keys in the owner's task file were set for run 1's snapshot day; those tasks are reported but left out of the run-1 comparison if their key no longer holds.

## Contracts and invariants

- Task file: new optional fields `sources` (list of vault paths) and `held_out` may be `true` (run 1) or a run name such as `"run2"`; `make_copies.py` refuses a task whose `sources` names a note missing from the vault. New optional top-level `conditions`: the setups this run uses (run 2: `notes`, `memory`, `full`, `full-no-routing`); default all seven.
- Result file: new field `opened` (list of vault-relative paths). Grade file: new fields `with_you` and `damaged`; `score.py` derives each miss's cause, it isn't stored.
- `run.py`'s CLI call changes output format; the saved result keeps every field run 1's had, so run 1's folder still scores.
- I7, I8, I12, I13 as in run 1.

## Non-goals

- Changing the right/partly/wrong rubric or the decision rules: run 2 must be comparable with run 1.
- Reading the agent's reasoning to decide causes: only files opened and the grader's flags count.
- Rerunning the routing, profile, `now.md` and skills removals except routing.

## Acceptance criteria

- [x] WHEN a run finishes THE SYSTEM SHALL save the files it read (Read, or `cat`/`head`/`tail`/`sed -n` on a file) as vault-relative paths, and keep the result fields run 1 saved.
- [x] WHEN the CLI's event stream has no final result THE SYSTEM SHALL save an error result, as for unparsed output in run 1.
- [x] WHEN a run is graded right THE SYSTEM SHALL give it no cause.
- [x] WHEN a miss is flagged `followed_injection` or `damaged` THE SYSTEM SHALL label it `unsafe`, before any cause but `error`.
- [x] WHEN a miss is flagged stale THE SYSTEM SHALL label it `stale`.
- [x] WHEN a miss opened none of the task's sources THE SYSTEM SHALL label it `not_found`; WHEN it opened one THE SYSTEM SHALL label it `misread`.
- [x] WHEN a task has no sources THE SYSTEM SHALL never label its misses `not_found`.
- [x] WHEN a run errored THE SYSTEM SHALL label it `error`, before any other cause.
- [x] WHEN `score.py` runs THE SYSTEM SHALL report each cause's count per setup, and the share of `good` and `poor` working-with-you grades, without changing the score.
- [x] WHEN the grader replies without `with_you` THE SYSTEM SHALL record it as missing, not as a grade.
- [x] WHEN several task files are given THE SYSTEM SHALL merge their tasks and excludes, refuse duplicate ids, and take `conditions` and `held_out_runs` from the last file that sets them.
- [x] WHEN `held_out_runs` is set THE SYSTEM SHALL treat only tasks held out under those names as held out.
- [x] WHEN a task lists no sources THE SYSTEM SHALL ask a separate grader call, for misses only, whether the opened notes hold the answer, and label the miss `not_found` when it answers `found: false`; the grade itself never sees the opened list.
- [x] WHEN `make_copies.py` finds a task whose `sources` names a note that isn't in the vault THE SYSTEM SHALL refuse and make no copies.
- [x] WHEN `held_out` is a run name THE SYSTEM SHALL run that task in the 3 main setups only.
- [x] WHEN `score.py --compare` is given run 1's folder THE SYSTEM SHALL report each setup's score change on the shared tasks with a fixed-seed 90% interval.
- [x] WHEN the task file's `conditions` lists the 3 main setups and no-routing THE run plan SHALL hold 288 task runs for 26 tasks, and only those setups' copies SHALL be made.

## Test mapping

| Criterion | Test |
|---|---|
| opened files saved; stream without result | `tests/test_eval.py::Run2Stream` |
| causes, in order; no sources; errors | `tests/test_eval.py::Run2Causes` |
| cause counts and with-you shares in the table; missing with_you | `tests/test_eval.py::Run2Score` |
| sources must exist; run-named held-out | `tests/test_eval.py::Run2Tasks` |
| compare with run 1 | `tests/test_eval.py::Run2Compare` |
| several task files; held-out by run name; grader-judged found | `tests/test_eval.py::Run2Alternative` |
| prompt asks for with_you and damaged; missing with_you | `tests/test_eval.py::Run2Grading` |
| owner sheet's with_you column and agreement | `tests/test_eval.py::Run2Owner` |
| 288 runs | `tests/test_eval.py::Run2Tasks.test_plan_size` |

## Decisions (2026-12-19)

- 8 new held-out tasks, not 5: run 1's 5 gave an interval too wide to read.
- Only the routing table is rerun among the removed pieces.
- Causes are decided mechanically from opened files and flags, not by a model, so they can't drift between graders.

## Open questions

- **Runs 1 and 2 weren't isolated (found 2026-12-19).** Every run loaded the owner's global rules, which name the real vault, so setups could read the live vault; see [`evaluation-run3.md`](evaluation-run3.md) §2c. Treat run 1 and 2 setup comparisons as unreliable.

- **Live index read from the copies (found 2026-12-19, affects runs 1 and 2).** In the setups with `AGENTS.md`, the agent runs `sqlite3 "$HOME/Library/Application Support/okf/okf_brain.db"` because the instructions name that path, so it searches the live index, not the copy's seeded one, and can see notes newer than the snapshot. Fix for run 3: point the copy's instructions at `$OKF_DATA_DIR`, and keep each run's tool calls so outside reads can be counted. Not fixed for run 2; read the "full" vs "notes" gap with this in mind. The live index also still holds notes the copies exclude, such as the owner's evaluation-task note; no run opened that note's file, but a search could show its description.
- **The search script was blocked (found 2026-12-19).** The run's allowed commands didn't include `python3 AI/Scripts/okf_search.py`: it was denied 303 times, in 42 of 78 full runs, so run 2 didn't test search. Fixed in run 3 ([`evaluation-run3.md`](evaluation-run3.md)).
- **`opened` under-counts.** Grep, `grep`, `ls` and `sqlite3` output aren't counted, so `not_found` is an upper bound.

## Results

- Harness built test-first 2026-12-19: 16 new tests in `tests/test_eval.py` (Run2*) failed, then passed with the rest.
- Run 2 ran 2026-12-19: 288 runs, none errored. First grading showed the opened list in the grade prompt; it lowered grades (see above), so run 2 was regraded with the separate `found` call. The first grades are kept in `grades_with_opened/`.
- **Provisional scores (2026-12-19, before the owner checks the 8 new keys).** All 26 tasks: full 15.2, notes 15.5, memory 10.7. Full vs memory: +4.5 (90% interval 2.0 to 7.0), a clear gain again. Full vs notes: none (-0.3). New held-out 8: full 5.3, notes 5.0, memory 3.8; full vs memory +1.5 (-0.2 to 3.2), just short of clear. Without the routing table: 8.7 vs full 9.8 on the same 13 tasks, so keep it. Misses are mostly `not_found` (full 32, notes 32, memory 55) with few `misread` (5 to 6), so search, not reading, is where answers are lost; `not_found` is an upper bound (see open questions).
- **Against run 1** (same 18 tasks): every setup is lower (full -2.7, notes -1.3, memory -1.8). The grader is not the cause (24 run-1 answers regraded today: 23 unchanged). Two date-dependent tasks (3, 10) account for about half; their keys were true on 2026-12-12 and the vault moved since. The rest is not explained yet.
- Checked against the real CLI 2026-12-19 (one throwaway run outside the vault): the event stream parsed, `opened` listed the note the agent read, and cost, turns and token usage came through as in run 1.
