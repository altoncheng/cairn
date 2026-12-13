# Specs

What's being built next. Items are grouped by the milestones in [`docs/roadmap.md`](../docs/roadmap.md) and numbered for reference, not order. Each item is sized with the playbook (see `AGENTS.md`), names the journey or assumption it serves from `docs/brief.md`, and says whether it crosses a one-way door. A Feature gets a spec file here (`specs/<slug>.md`, from `_TEMPLATE.md`) before any code; a Change goes straight to a failing test.

Order rule: finish a milestone before starting the next. Milestone 1 tests the brief's riskiest assumption, so it comes before any new feature: there's no point polishing something the evaluation might say to cut.

## Queue

### Milestone 1: Proven

| # | Item | Serves | Size | Door | Status |
|---|---|---|---|---|---|
| 1 | **Evaluation, repeated and published.** Three runs per task in each condition (full system, built-in memory only, notes only), and a public `docs/evaluation.md` that says plainly where the system didn't help. Measures: cost per correct answer for each condition (the owner's follow-up questions count as cost); accuracy plotted against tokens; one rerun per removed piece (routing table, `now.md`, profile, skills) to find dead weight; fixed session-start tokens kept apart from per-task tokens; a task counts as solved only if all three runs are right. Spec: [`evaluation.md`](evaluation.md) | Riskiest assumption (value) | Feature | two-way, but it's the claim the README makes | Harness built (`eval/`), not yet run |
| 2 | **Fresh-setup check.** A CI job that runs `init.py` on an empty vault, then the guard's `--init`, the indexer, the filer and the scorecard, and checks `now.md`; plus a timed run-through of `docs/setup.md` by someone new | Second assumption (feasibility), the 30-minute kill criterion | Feature | two-way | Not started |
| 3 | **Pin CI actions** to commit SHAs, with Dependabot to update them | Privacy and safety (I13) | Change | two-way | Not started |

### Milestone 2: Used every day

| # | Item | Serves | Size | Door | Status |
|---|---|---|---|---|---|
| 4 | **The owner's vault runs from this repo** instead of its own copies of the scripts, so Cairn is what's actually used every day | Every journey; keeps Cairn honest | Feature | one-way (the scripts edit real notes) | Not started |
| 9 | **A global instruction layer.** Describe the three layers (global file → vault `AGENTS.md` → repo `AGENTS.md`) in `docs/design.md`, ship a starter `AI/global.md`, and have `init.py` offer (never force) to link it as `~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md` and allow reading the vault from any folder. The vault's instruction-files rule must name the current repo's files | Journey 2 and 6: the agent knows the owner from any folder | Feature | one-way (writes to the user's own tool settings) | Not started |
| 10 | **A tidy vault root.** Move the generated `index.md`, `log.md` and `log_archive.md`, and the Where Things Go map, into `AI/System/`; set Obsidian's attachment folder in the starter vault. Existing vaults need a one-time move (`init.py` or a migration note) | Journey 2: agents find the health line and index in one known place | Feature | one-way (file paths agents and users rely on, design §2 and §4) | Not started |
| 12 | **A context budget.** A budget note (`AI/System/Context Budget.md`: what, path, when loaded, budget, plus a session-start total), measured on every indexer run, with `context <now>/<budget>` and `OVER: <file>` in the health line and pruning steps in the note | Journey 6: instructions that keep up without bloating | Feature | one-way (health line format, design §4.4) | Built in the owner's vault, not yet in Cairn |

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

**Later or maybe:** rename the `okf_*` scripts (one-way: everyone's cron lines change); optional tools for bulk wiki moves and import cleanup.

**Out of scope** (see the brief): teams and shared vaults, a hosted service, paid APIs, a growth game inside Cairn.

## Done

Everything built before the playbook existed is described in `docs/design.md` rather than in specs: the indexer, memory tiers, the edit checker, the board and filing flow, the scorecard, housekeeping, the starter vault and `init.py`, the project template and the playbook itself. New work from here on gets a row above and, for a Feature, a spec file.
