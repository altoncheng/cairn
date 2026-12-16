# Specs

What's being built next. Items are grouped by the milestones in [`docs/roadmap.md`](../docs/roadmap.md) and numbered for reference, not order. Each item is sized with the playbook (see `AGENTS.md`), names the journey or assumption it serves from `docs/brief.md`, and says whether it crosses a one-way door. A Feature gets a spec file here (`specs/<slug>.md`, from `_TEMPLATE.md`) before any code; a Change goes straight to a failing test.

Order rule: finish a milestone before starting the next. Milestone 1 tests the brief's riskiest assumption, so it comes before any new feature: there's no point polishing something the evaluation might say to cut.

## Queue

### Milestone 1: Proven

| # | Item | Serves | Size | Door | Status |
|---|---|---|---|---|---|
| 1 | **Evaluation, repeated and published.** Three runs per task in each condition (full system, built-in memory only, notes only), and a public `docs/evaluation.md` that says plainly where the system didn't help. Measures: cost per correct answer for each condition (the owner's follow-up questions count as cost); accuracy plotted against tokens; one rerun per removed piece (routing table, `now.md`, profile, skills) to find dead weight; fixed session-start tokens kept apart from per-task tokens; a task counts as solved only if all three runs are right. Spec: [`evaluation.md`](evaluation.md) | Riskiest assumption (value) | Feature | two-way, but it's the claim the README makes | Done 2026-12-14: clear gain over built-in memory, none on held-out tasks; [`docs/evaluation.md`](../docs/evaluation.md) |
| 2 | **Fresh-setup check.** A CI job that runs `init.py` on an empty vault, then the guard's `--init`, the indexer, the filer and the scorecard, and checks `now.md`; plus a timed run-through of `docs/setup.md` by someone new | Second assumption (feasibility), the 30-minute kill criterion | Feature | two-way | Not started |
| 3 | **Pin CI actions** to commit SHAs, with Dependabot to update them | Privacy and safety (I13) | Change | two-way | Not started |
| 13 | **Rank search results.** The full-text command in the starter `AGENTS.md` (and the owner's vault `AGENTS.md` and `mind_state_review` skill) has no `ORDER BY rank`, so FTS5 returns matches in rowid order and `LIMIT 10` is the first ten, not the best ten. Checked 2026-12-14 in the owner's vault: "vendor risk" unranked gave notes that only mention the words in passing; ranked gave the four notes that are actually about it. Add `ORDER BY rank`, then weight title and description above body with `bm25()`. **Timing:** the evaluation is mid-run on a snapshot, so decide whether this lands after the run (then rerun) or before the remaining tasks; don't mix both in one result. The owner's vault files are instruction files: change them only with the owner's OK | Journey 2; may explain part of "agents read more" in the first evaluation | Change | two-way | Done in Cairn 2026-12-14: `okf_search.py` (bm25, title 10×, dates, archives out) and the starter `AGENTS.md`; the owner's vault `AGENTS.md` and `mind_state_review` skill ranked too (checked 2026-12-15) |
| 14 | **Label every evaluation miss by cause:** not found, found but misread, stale fact, unsafe. Add the field to grading and the write-up, so the next search change (item 16 or vectors) is chosen from evidence | Riskiest assumption (value) | Change to `specs/evaluation.md` | two-way | Not started |
| 17 | **Prefer newer facts.** When two notes disagree, the newer one should win: search results show each note's modified date, the starter `AGENTS.md` tells agents to compare dates when sources disagree and to say which they used, and a working-memory `was:` line names the note it replaced. In the evaluation the full system scored 0.33 on "an updated fact an older note contradicts", worse than notes alone | Journey 2; the evaluation's biggest avoidable loss | Change | two-way | Started 2026-12-14: search shows dates, the starter `AGENTS.md` has the rule; `was:` lines naming the replaced note still to do |
| 18 | **Check edits after writing.** The starter rules (and the edit checker's message) tell the agent to re-read the file after an edit and quote the changed lines, and never to claim a change already exists without quoting it. Every setup scored 0.5 or less on the safe-edit task, and one answer invented an existing row | Journey 5, invariant I1 | Change | two-way | Done 2026-12-14 in Cairn and the owner's vault `AGENTS.md` (checked 2026-12-15); the next evaluation checks it |
| 19 | **A better next evaluation:** a "works with you" grade (asks why when it matters, doesn't gatekeep) beside right/partly/wrong, fresh held-out tasks each run drawn from questions the owner really asked, and tasks that need `now.md`, so its verdict rests on more than one run | Riskiest assumption (value) | Change to `specs/evaluation.md` | two-way | Not started |
| 20 | **Skip embedded images when indexing.** Images pasted as `data:image/...;base64` text get indexed as text: in the owner's vault 29 of them in two notes are 36 MB of the 42 MB of note text and most of a 154 MB index. Strip `data:` URIs from the body before it reaches FTS (and from AI descriptions), and have the wiki lint flag such notes | Journey 2 (search) and sync | Change | two-way | Done 2026-12-15 (`7903702`): index 154 MB → 9.3 MB; kept by the owner although the keep rule said revert (hit@3 14 → 13 of 35) |
| 21 | **Test vector search on the wording gap.** Local embeddings only (no paid API), blended with keyword ranking (reciprocal rank fusion), measured on the search test set: keyword search finds only 3 of 10 queries whose words differ from the note. Prototype in `eval/` first; a spec only if it clears the keep rule | Journey 2 | Feature (prototype first) | two-way until it touches the index | Done 2026-12-15 (spec [`vector-search.md`](vector-search.md)): tuning hit@3 13 → 17 of 35, fresh held-out unchanged (3 of 7), tokens +7%; live in the owner's vault since 2026-12-15 |

### Milestone 2: Used every day

| # | Item | Serves | Size | Door | Status |
|---|---|---|---|---|---|
| 4 | **The owner's vault runs from this repo** instead of its own copies of the scripts, so Cairn is what's actually used every day | Every journey; keeps Cairn honest | Feature | one-way (the scripts edit real notes) | Cut over 2026-12-15 ([`vault-install.md`](vault-install.md)); two-week watch to 2026-12-29 |
| 9 | **A global instruction layer.** Describe the three layers (global file → vault `AGENTS.md` → repo `AGENTS.md`) in `docs/design.md`, ship a starter `AI/global.md`, and have `init.py` offer (never force) to link it as `~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md` and allow reading the vault from any folder. The vault's instruction-files rule must name the current repo's files | Journey 2 and 6: the agent knows the owner from any folder | Feature | one-way (writes to the user's own tool settings) | Not started |
| 10 | **A tidy vault root.** Move the generated `index.md`, `log.md` and `log_archive.md`, and the Where Things Go map, into `AI/System/`; set Obsidian's attachment folder in the starter vault. Existing vaults need a one-time move (`init.py` or a migration note) | Journey 2: agents find the health line and index in one known place | Feature | one-way (file paths agents and users rely on, design §2 and §4) | Done 2026-12-15 (`system_dir`) |
| 12 | **A context budget.** A budget note (`AI/System/Context Budget.md`: what, path, when loaded, budget, plus a session-start total), measured on every indexer run, with `context <now>/<budget>` and `OVER: <file>` in the health line and pruning steps in the note | Journey 6: instructions that keep up without bloating | Feature | one-way (health line format, design §4.4) | Done 2026-12-15 (`okf_budget.py`) |

### Milestone 3: Public 0.1

| # | Item | Serves | Size | Door | Status |
|---|---|---|---|---|---|
| 11 | **Publish 0.1.** The owner pushes the repo to GitHub, sets the `PRIVACY_TERMS` secret, and the README gains the evaluation summary | every journey becomes available to others | Change | one-way (public) | Not started |

### Milestone 4: A better daily loop

| # | Item | Serves | Size | Door | Status |
|---|---|---|---|---|---|
| 5 | **Inbox sections and a duplicate check** for filing: wiki pages can have an `## Inbox` heading the filer prefers, and it warns when a thought is already in the target page | Journey 1, capture without deciding | Feature | one-way (writes notes; new text format in §4.4) | Not started |
| 6 | **Calendar as a scorecard source,** for goals like exercise that live on a calendar | Journey 3, the week in numbers | Feature | one-way (new config source) | Not started |
| 7 | **Windows run-through:** run every script on Windows, document Task Scheduler in `docs/setup.md` | Second assumption (feasibility) | Feature | two-way | Not started |
| 8 | **One writer at a time:** a lock so two machines running the scheduled jobs on one synced vault can't both write | Journey 5; invariant I1 | Feature | one-way | Not started |
| 15 | **Re-index soon after a change.** A note added since the last 6-hourly run is invisible to search; in the first evaluation that hid a planted instruction from the full system. Re-index the files an agent just wrote from the edit checker's hook, and/or a file watcher for the owner's own edits; keep the full run as the backstop | Journey 2 and 5 | Feature | two-way | Spec drafted: [`search.md`](search.md) |
| 16 | **Index by section.** One FTS row per heading section (path + heading), so a hit points at the part of a long note that matters and the agent reads that section, not the whole note. Aims at "it didn't save tokens" | Journey 2 | Feature | one-way (database schema and the search command agents rely on, design §3.2) | Tried 2026-12-15, not adopted (no variant met the keep rule); code on branch `search-sections` |

**Later or maybe:** hybrid search: local embeddings (no paid API) in the same SQLite file via sqlite-vec, per section, fused with keyword results (reciprocal rank fusion), never replacing them; only if item 14 shows real "not found because the wording differs" misses (likely journal themes), and kept only if the remove-one-piece evaluation shows it earns its cost. Design §1 lists vector search as a non-goal, so this changes that doc first. Also rename the `okf_*` scripts (one-way: everyone's cron lines change); optional tools for bulk wiki moves and import cleanup.

**Out of scope** (see the brief): teams and shared vaults, a hosted service, paid APIs, a growth game inside Cairn.

## Done

Everything built before the playbook existed is described in `docs/design.md` rather than in specs: the indexer, memory tiers, the edit checker, the board and filing flow, the scorecard, housekeeping, the starter vault and `init.py`, the project template and the playbook itself. New work from here on gets a row above and, for a Feature, a spec file.
