# Spec: Evaluation run 3: does the read side earn its place? (queue 23)

- **Status:** Run 2026-12-19 to 12-20; verdict **cut**, applied 2026-12-20 at the owner's go-ahead (starter `AGENTS.md`, the owner's vault `AGENTS.md`, `docs/design.md` §3.2). Final: the owner checked the keys 2026-12-20 (2 corrected, 18 answers regraded), verdict unchanged
- **Date:** 2026-12-19
- **Serves:** the brief's riskiest assumption (value). In run 2 ([`evaluation-run2.md`](evaluation-run2.md)) the full system tied plain notes (15.2 vs 15.5 of 26) and clearly beat built-in memory. The owner's call: don't ship a core feature that doesn't do what it was built for, so test the part that might be unneeded before keeping or cutting it.
- **Door:** two-way for the harness. The verdict below is fixed before the run; acting on it (cutting the read side from the starter `AGENTS.md`) is a later change with its own review.

## Why

Cairn has two halves:

- **Upkeep:** what keeps the notes good. One home per fact, newer facts win with `was:` lines, filing thoughts, `now.md`, the edit checker, one-writer locks, the hard rules. Plain notes did well in run 2 partly because this half kept them tidy, so the test can't remove it.
- **Read side:** what's meant to help an agent find things. The search index and the search protocol, the context routing table, and skills loaded on demand. Run 2 showed no sign it helped: full and notes missed by not finding the note equally often (32 each).

But run 2 can't judge the read side, because the harness got in its way:

1. **The search script was blocked.** The run allowed a fixed list of shell commands that didn't include `python3 AI/Scripts/okf_search.py`, which the search protocol has named since after run 1. It was denied 303 times, in 42 of 78 full-system runs.
2. **The fallback read the live index.** When the script was denied, the agent ran the protocol's `sqlite3 "$HOME/Library/Application Support/okf/okf_brain.db" …` line, which points at the owner's live index, not the copy's. That index is newer than the snapshot and still describes notes the copies leave out.
3. **Nothing kept the tool calls,** so how often that happened can't be counted.

## What

Everything in [`evaluation.md`](evaluation.md) and [`evaluation-run2.md`](evaluation-run2.md) stands unless changed here.

**1. Three setups.**

| Setup | What the agent has |
|---|---|
| Notes only | As before |
| Lean | The full copy minus the read side: no index in its data folder, no `AI/Skills/`, and `AGENTS.md` without the **Context Routing** and **Search Protocol** sections, or lines mentioning `okf_search`, `okf_brain` or `AI/Skills` |
| Full | As before, with search working (below) |

Built-in memory is dropped: it came last in both runs. Lean keeps the boot sequence (`profile_light.md`, `now.md`), so lean minus notes is the value of the upkeep rules and lean against full is the value of the read side. Lean is built the way `full-no-routing` is (`PIECES` in `eval/evalkit.py`), so it's a mechanical cut, not a hand-written file.

**2. Search works inside the copy.**
- The run allows `Bash(python3 AI/Scripts/okf_search.py:*)`.
- `make_copies` rewrites the owner's data-folder path in the copy's instruction files (`AGENTS.md`, `CLAUDE.md`, `AI/`) to that copy's data folder, so the fallback reads the copy's own index.
- A pilot of 3 full runs must show the script running with no denials before the full run starts.

**2b. The copies get a vector store.** The owner's search blends keyword and vector results, but no copy in runs 1 or 2 had a vector store, so the full system searched by keyword only. `make_copies` builds one for every copy that has an index, after the left-out notes are dropped from that index, seeded from the owner's store to save embedding time. Lean has neither.

**2c. The copies run in isolation (found in the pilot, 2026-12-19).** Claude Code reads `CLAUDE.md` and `.claude/` in every folder above the working folder, whatever `--setting-sources` says. The copies ran inside the owner's home, so every run in every setup loaded the owner's global rules (`~/.claude/CLAUDE.md`): the real vault's path, and "read `profile_light.md` and `now.md` first". In runs 1 and 2 most runs in every setup show the real vault in a blocked command or the answer (run 2: notes 55/78, full 44/78, memory 33/78), and reads that went through weren't logged, so those runs didn't compare the setups they named. Now:
- the setups run from a work root outside the home folder (`--work-root`: on macOS a folder under the Shared user folder, readable by the owner only), and `run.py` refuses to start if any folder above a copy holds `CLAUDE.md`, `CLAUDE.local.md` or `.claude/`;
- every copy's `.claude/settings.json` turns auto-memory off, so no run leaves notes for the next;
- the real vault's path, in any spelling, is rewritten to the working copy's in the copy's instruction files.
The pilot (5 runs across the three setups) loaded no outside rules, read nothing outside its copy, ran search with vectors, and never saw the real path.

**3. Every run keeps its tool calls.** Results gain `tool_calls`: each call's tool name and its input, cut to 500 characters. They also gain `outside_reads`: paths read or queried outside the copy and its data folder. `score.py` reports `outside_reads` per setup, and any nonzero count is reported next to the scores.

**4. Tasks.** All 26 tasks from run 2, with no new held-out set: lean wasn't tuned on any of them, and the scores still split by which tasks the full system was tuned on. Before the snapshot, an independent agent refreshes the keys of the 4 date-dependent tasks (3, 10, r2-1, r2-2) so they're true on the snapshot day. Claude doesn't read the task files. The owner checks the 4 refreshed keys with the 8 from run 2.

**5. Size.** 26 tasks × 3 runs × 3 setups = **234 runs**, plus 3 fixed-token runs.

## Verdict (fixed before the run)

- **Keep the read side** if full beats lean clearly: the gap's 90% interval is above 0, and full is right 3/3 on at least 2 more tasks.
- **Cut it** otherwise. Then the starter and the owner's `AGENTS.md` lose the routing table and search protocol. Skills stay as files the owner can ask for by name. The index stays only for jobs that need it (wiki lint, filing), and a follow-up checks which ones do.
- **Lean vs notes** is reported, not scored as a verdict. It says whether the upkeep rules help reading, or only keep the notes good.
- Any `outside_reads` in the full setup voids the full vs lean comparison until rerun.

## Acceptance criteria

- [x] WHEN the copies are made THE SYSTEM SHALL build a `lean` setup by cutting the read-side sections, files and index from the full copy.
- [x] WHEN a copy's instruction files name the owner's data folder THE SYSTEM SHALL point them at the copy's own data folder.
- [x] WHEN an agent runs the search script in a copy THE SYSTEM SHALL allow it.
- [x] WHEN a run finishes THE SYSTEM SHALL save its tool calls and any reads outside the copy.
- [x] WHEN scores are written THE SYSTEM SHALL report outside reads per setup.
- [x] The pilot shows the search script running in the full setup with no denials.
- [x] WHEN a copy would run below instruction files THE SYSTEM SHALL refuse to start.
- [x] WHEN copies are made THE SYSTEM SHALL turn auto-memory off in each and point the real vault's path at the working copy.

## Open questions

- Lean runs on the held-out tasks too: it is a whole setup, not "full minus one piece", and it's opt-in, so task files without a `conditions` list plan as before.
- One note on the cut: a longer `AGENTS.md` line that names skills in passing stays in lean (the same rule as run 1's no-skills setup) and is listed in the manifest's `kept_mentions`.

## Test mapping

| Criterion | Test |
|---|---|
| lean setup, no index | `tests/test_eval.py::Run3Lean` |
| copies point at their own data folder | `Run3Lean.test_copies_point_at_their_own_data_folder`, `test_rewrite_leaves_other_text_alone` |
| search allowed; tool calls and outside reads kept and reported | `tests/test_eval.py::Run3Tools` |
| the read-side verdict | `Run3Tools.test_read_side_verdict` |
| isolation: work root, refusal, auto-memory off, vault path rewritten | `tests/test_eval.py::Run3Isolation` |
| vector store built after exclusions | `tests/test_eval.py::Run3Vectors` |

## Results (2026-12-20, after the owner's key check)

234 runs, none errored; no setup loaded outside rules. 2 "outside reads", both in notes: the CLI reopening its own saved tool output. Full called the search script 64 times; lean found the script once on its own, and it was blocked.

| Setup | Score (of 26) | Right 3/3 | $ per correct | Tokens per run | Follow-ups per correct | Not found | Misread |
|---|---|---|---|---|---|---|---|
| Notes only | 12.8 | 5 | 1.37 | 237k | 1.40 | 29 | 20 |
| Lean | 18.0 | 11 | 0.62 | 142k | 0.22 | 12 | 20 |
| Full | 19.2 | 12 | 0.65 | 166k | 0.10 | 12 | 15 |

- **Lean vs notes: +5.2 (90% interval 2.3 to 8.3).** The upkeep rules carry the system's value: they halve not-found misses and cost per correct answer.
- **Full vs lean: +1.2 (-0.5 to 3.0), right 3/3 gap 1. Verdict: cut** (rule fixed before the run). Full asks the owner less (0.10 vs 0.22 per correct), misreads less (15 vs 20) and invents less (7 vs 10), but uses more tokens per run (166k vs 142k).
- **New held-out tasks (8):** lean 6.3, full 6.2, notes 4.7.
- **Key check:** the owner confirmed 8 keys and corrected 2 (tasks 3 and r2-5). In both, the true answer is a fact the notes don't hold yet, so an answer giving what the notes show is graded partly right. That cost every setup equally and raised stale counts to 6 to 7 per setup. Before the check: notes 13.2, lean 19.0, full 19.8; same verdict.
- With isolation, runs 1 and 2's tie between notes and full is gone; that tie was the leak.

## Applied (2026-12-20)

- The starter `AGENTS.md` lost its search section; a short "Finding things" section says to browse and grep from the "where knowledge lives" table, `now.md` and working memory. The weighing guidelines stay: they are judgment rules, not navigation, and full invented and misread a little less than lean, so they may carry part of its small edge. This makes the shipped setup lean plus those guidelines, which run 3 didn't test exactly.
- The owner's vault `AGENTS.md` lost the Context Routing table and the Search Protocol the same way. Rules that only lived in the cut text moved out first: the Goals and Traits homes, journal privacy, never AI-rewriting card notes.
- Kept: the index and vectors (the thought filer and two skills use them), `okf_search.py`, skills (harnesses load them natively).
- Later runs can't rebuild `full-no-routing` or `lean` from the owner's vault any more, since the sections are gone; compare against a snapshot taken before 2026-12-20 if that's ever needed.
- **Next run:** score "times asked" (follow-ups per correct) as part of the verdict. The owner counts their review time as the scarce resource. In run 3 full asked 0.10 per correct answer and lean 0.22, but the gap reversed on held-out tasks (0.15 vs 0.00), so it didn't change this verdict.
