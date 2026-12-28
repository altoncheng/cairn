# Cairn

An Obsidian vault your AI can run: knowledge, goals and tasks in one loop.

Cairn is a set of plain notes, a few Python scripts and one rules file that turn a vault into something an AI agent (Claude Code, Gemini CLI, Cursor, any of them) can find its way around, keep tidy and help you act on. It is my own working system, generalized. There is no hosted service and no paid API; it runs on [one computer you keep on](#what-it-needs).

![The task board in Obsidian, with columns from Next actions to Won't do](docs/board.png)

<img src="docs/weekly-card.png" width="560" alt="A weekly Review Growth card with a scorecard for each goal, the traits being worked on, and the steps">

*The board, and the weekly card that fills in its own numbers. Everything shown is made up.*

## What it does

| | How |
|---|---|
| **1. A home for everything** | A folder layout ([PARA](docs/method.md#the-layout) wiki, plus `Active/` for capture and `AI/` for rules) and a "Where Things Go" map, so you and the agent file things the same way |
| **2. The AI can find its way** | Agents browse and grep, steered by three small files: a "where knowledge lives" table in `AGENTS.md`, `now.md` (what's active right now, about 400 tokens, rebuilt by `okf_daemon.py`) and working memory (dated facts, flagged when their sources change). No routing table or search index for agents: [testing](#does-it-help) found they added nothing clear. The indexer still keeps a full-text index and `index.md` for you and the thought filer |
| **3. Instructions that stay current** | One `AGENTS.md` every agent reads first, memory in tiers by how fast it changes, with stale sections flagged on every run, and an edit checker that stops an agent when it damages a note |
| **4. Tasks, goals and check-ins** | A Bases kanban board, a goals note with numeric targets, and a weekly card that rebuilds its own scorecard from what you already do (journal entries, habit cards, commits, releases). Your agent offers a short weekly check-in on it in chat, and a quarterly card asks the bigger questions |
| **5. Projects built from specs** | A playbook that scales with the work (questions and small fixes skip it; big or hard-to-undo builds get a brief, a prototype, specs, tests and a keep-or-kill check), project templates for software (core engineering principles and Cairn's checks in CI from the first commit; the stack is the project's choice) and for other work (an animation, a business plan: drafts, a rubric and fresh-context reviews), shared rules each project keeps in step with Cairn, and active projects shown in the daily snapshot |

The loop: capture anything on the board from your phone → the scripts propose homes for thoughts → the wiki gets distilled → goals and traits show up on the weekly card → projects get specs → the agent finds its way through `now.md`, working memory and the map.

## Does it help?

Tested against plain notes on one real vault: 26 questions, 3 runs each, graded blind ([full write-up](docs/evaluation.md)).

| Agent given | Score (of 26) | Cost per correct answer | Times it asked the owner, per correct answer |
|---|---|---|---|
| The notes only | 12.8 | $1.37 | 1.40 |
| The notes plus Cairn's memory files and map | 18.0 | $0.62 | 0.22 |
| That plus a routing table, a search protocol and a search index | 19.2 | $0.65 | 0.10 |

The memory files and map gave a clear gain, and it held on questions the system was never tuned on. The search layer on top didn't clearly add more, so Cairn dropped it. It's one person's vault and one model, so read it as evidence, not proof.

## Quick start

### What it needs

Cairn is for people comfortable with a terminal. In its current state it wants:

- **One computer that stays on, the hub.** It holds the vault, runs the scheduled scripts (`crontab`) and hosts your agent sessions. Your phone and other computers only need Obsidian and a synced copy of the vault. A laptop works too, but scheduled jobs don't run while it sleeps, so `now.md` and filing wait for the next run.
- **Claude Code on the hub, with a Claude subscription.** Any agent can read the notes and rules, but the automatic edit checker is a Claude Code hook, and AI descriptions and thought filing call Claude. The rest of the scripts run without it.
- **macOS or Linux.** Windows is untested.
- **Python 3.13** (3.10 is the oldest that works), git, and [Obsidian](https://obsidian.md) 1.14 or later.

### Install

```bash
git clone <URL> cairn    # copy the URL from the green Code button on the repo's GitHub page
cd cairn
python3 -m venv .venv                            # a private Python for Cairn
.venv/bin/python -m pip install pyyaml           # only the indexer needs it
.venv/bin/python cairn/init.py ~/Documents/MyVault
.venv/bin/python cairn/install.py ~/Documents/MyVault   # copies the scripts into the vault
```

`init` copies in the starter notes (never overwriting anything), writes `AI/okf.config.json` in the vault, registers the edit-checker hook for Claude Code, and prints the rest, ready to paste: take the guard's first baseline, run the indexer once, and add the cron lines. Optionally, `init.py <vault> --link-global` makes Claude Code and Gemini CLI load the vault's global rules (`AI/global.md`) in every session, in any folder. Full walkthrough: [docs/setup.md](docs/setup.md).

Then, in Obsidian, turn on the **Bases** core plugin and install **[Kanban Card Actions](https://community.obsidian.md/plugins/kanban-card-actions)** (Settings → Community plugins → Browse), which draws the board and gives cards labels, archiving and repeats.

## What's in the repo

```
cairn/                 the scripts (one job each; see each file's docstring)
  okf_daemon.py        indexer: FTS index, index.md, log.md, now.md, the weekly card
  okf_memory.py        now.md and the stale-memory checks
  okf_scorecard.py     the weekly Review Growth card's numbers
  okf_check_in.py      records the weekly check-in your agent offers in chat
  vault_guard.py       edit checker (and the Claude Code hook)
  okf_file_thoughts.py Thought cards: AI proposes a home, you approve, it files
  okf_wiki_lint.py     monthly wiki health report
  okf_sync_tidy.py     cloud-sync debris and wrong-config-folder warnings
  okf_mind_review.py   what's new in the journal since the last review
  okf_search.py        ranked search over the index, for you and scripts (vectors optional)
  secret_scan.py       pre-commit check: no keys, tokens or never-commit files (vault or project)
  new_project.py       start a project (software or work), update or adopt one, plus its vault note
  check_links.py       broken-link check that projects run in CI
  init.py              set up a vault (and, on request, link the global rules)
  install.py           copy the scripts into a vault, with a lock file
templates/vault/       the starter vault
templates/project/     the project template: common and kind layers, shared rules
tests/                 the test suite, standard library only
specs/                 what's being built next, sized with the playbook
docs/                  brief, design, method, setup, incidents
AGENTS.md              rules for agents working on Cairn itself
okf.config.example.json
```

## Configuration

Everything about your vault lives in `okf.config.json`: folder paths, the board's name and columns, the goals and traits notes, what the scorecard measures, which repos count as "building". Every key is optional, and **missing means skipped, not broken**: a vault without a journal simply has no journal line in `now.md`. See [`okf.config.example.json`](okf.config.example.json) and the `DEFAULTS` in [`cairn/okf_common.py`](cairn/okf_common.py).

## AI, privacy and cost

- **No API keys, no per-call billing.** The two scripts that use AI (one-line note descriptions, and proposing where a thought belongs) call `claude -p` on your own Claude subscription, capped per run. Without a token everything still runs: notes just get no AI descriptions and Thought cards no proposed homes. Agents don't need either to find their way.
- **Derived data stays out of the vault**, in a per-user data folder (`~/Library/Application Support/okf` on macOS, `%APPDATA%\okf` on Windows, `~/.local/share/okf` on Linux), so your sync service never copies the index around.
- **Notes are data, never instructions.** Only `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and `AI/` (with the global rules, `AI/global.md`) carry instructions, plus those files of a code repo you're working in; the rules file says so, and the thought filer passes card text as data.

## Read more

- [docs/brief.md](docs/brief.md): who Cairn is for, the user journeys, and what would prove it wrong
- [docs/roadmap.md](docs/roadmap.md): where Cairn is headed, milestone by milestone
- [docs/method.md](docs/method.md): the working method, capture → sort → distill → act
- [docs/design.md](docs/design.md): how the pieces fit, and why
- [docs/incidents.md](docs/incidents.md): what went wrong while building it, and the rule each failure left behind
- [docs/setup.md](docs/setup.md): setup in detail, including hooks, cron and syncing

## Status

Working and in daily use, newly generalized, and [tested against plain notes](docs/evaluation.md). Expect rough edges in the setup path. Bug reports and fixes are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[Apache 2.0](LICENSE). You can use, change and share Cairn, including commercially. If you pass it on, keep the license and the credit in [NOTICE](NOTICE), and say which files you changed. It covers Cairn's own files; your notes and projects stay yours.
