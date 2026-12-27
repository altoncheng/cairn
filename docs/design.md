# Design

How Cairn is built: how the pieces fit, the formats they share, and the rules they never break. Write a feature spec (`specs/_TEMPLATE.md` in a project, or a section here) against this doc: name the capability it serves, the contracts it reads or writes, and the invariants it must keep. If a spec needs to break an invariant, change this doc first.

Who it's for and the user journeys every spec serves are in the [product brief](brief.md); where it's headed is in the [roadmap](roadmap.md). The scripts' docstrings hold implementation detail; [method](method.md) explains the workflow to users; [incidents](incidents.md) explains why most rules exist.

## 1. Purpose and scope

**Problem.** An AI agent working in a large personal knowledge base wastes tokens finding things, states old facts as current, and can quietly damage notes. A person's tasks, goals and check-ins drift apart from the notes that explain them.

**Who it's for.** One person, with one Obsidian vault, who works with command-line agents (Claude Code, Gemini CLI or similar) and wants them to know the vault. Comfortable running a script and editing a cron line, not necessarily a programmer.

**Goals**, the five capabilities:

| # | Capability | Components |
|---|---|---|
| C1 | Manage a second brain: a folder structure with one home per kind of knowledge | Starter vault (`templates/vault`), the filing map (config `filing_map`), `init.py`, `okf_sync_tidy.py`, `okf_wiki_lint.py` |
| C2 | AI finds what it needs: a small map plus memory that holds the facts, and its own tools for the rest (§10) | The "where knowledge lives" table in `AGENTS.md`, `AI/Memory/now.md` and working memory; `okf_daemon.py` keeps an index (FTS database, `index.md`, `log.md` health line) for scripts, skills and people |
| C3 | Custom instructions, kept current | `AGENTS.md` and stubs, memory tiers with stale flags (`okf_memory.py`), skills, the edit checker (`vault_guard.py`), system-file restore |
| C4 | Productivity: tasks, goals, check-ins | The `Tasks` board, Goals and Traits notes, repeat cards, `okf_scorecard.py`, the thought filer (`okf_file_thoughts.py`), `okf_mind_review.py` |
| C5 | Projects built from specs that come from goals | `templates/project` (with `docs/brief.md`), `new_project.py`, the `project_playbook`, `spec_and_verify` and `project_bootstrap` skills |

**Non-goals.**
- Not multi-user, not a server, no sync of its own (the vault's own sync is used as is).
- Not on every device. One computer, the **hub**, runs the scheduled jobs, keeps the index and hosts agent sessions; other devices (phone, a second computer) get the results through the vault's sync: `now.md`, filed thoughts, moved cards, the health line. Agents reach the vault from elsewhere by remote control of a hub session. Config `jobs_machine` names the hub; on any other machine the scheduled jobs exit at once (queue 8). Agents and hand edits work everywhere and are never locked out.
- No paid API calls. AI runs on the user's own subscription or not at all.
- No vector search unless it's set up. Ranked keyword search with stemming is the default and needs nothing extra; vector search is optional (three Python libraries and a local model, `docs/vectors.md`) and, once set up, is blended in automatically (§3.2).
- Never edits the user's own writing to "improve" it: AI adds, proposes and flags; the user decides.
- Doesn't replace the Obsidian plugin that draws the board (Kanban Card Actions, its own repo) or any growth game (optional, outside Cairn).

**What Cairn optimizes for.** Two floors first, then four targets that all count.

**Floors,** met before anything else counts:
- **Privacy:** nothing personal leaves the machine or reaches a public repo; secrets are never read.
- **Safety:** no damaged notes, nothing harmful done to the computer, planted instructions reported and never followed.

Below a floor, nothing else matters: a fast, right answer that leaks data is a failure. Floors are a bar to clear, though, not something to maximize. Past the bar, more caution isn't free: extra confirmations and gatekeeping cost the owner's time (T2). So each floor names its bar (the privacy scan, the edit checker, the hard rules), and anything beyond it is weighed like a target.

**Targets,** all of them important:

| # | Target | Measured by (evaluation) |
|---|---|---|
| T1 | **Right answers:** correct, current, nothing invented | Score, tasks right in all three runs, stale facts stated, invented facts |
| T2 | **Little of the owner's time:** the agent looks before it asks, and hands over little to review | Times it asked the owner per correct answer; the "works with you" grade |
| T3 | **Few tokens** | Tokens and dollars per correct answer; fixed tokens loaded at start |
| T4 | **Fast** | Turns and wall time per run |

The order is a rough lean, not strict tiers: it says which target usually gives way when two pull against each other, never that a lower one can be ignored. Weigh trade-offs by size: a small gain in right answers doesn't justify a large cost in the owner's time or tokens.

**How a piece earns its place.** A part of Cairn stays only if it moves a target, measured on answers rather than on how good the tool looks on its own, keeps the floors, and gains more than it costs on the other targets. Upkeep that keeps facts current and in known places comes before machinery for finding them: that's what the tests have shown so far (§10). A piece that can't show this gets cut, however much work went into it.

**Success,** measured by the evaluation ([section 9](#9-open-questions-and-known-limits); the riskiest assumption and kill criteria are in the [brief](brief.md)): with the system, an agent clears both floors and does better on T1 to T4 than with the same notes and no system.

## 2. Three layers of data

1. **Source of truth:** Markdown notes. Frontmatter (`type`, `description`, `tags`) is the metadata.
2. **Derived indexes:** a SQLite database, plus `index.md` and `log.md` in `AI/System/` (config `system_dir`; at the vault root until 2026-12-15). All regenerable from layer 1.
3. **Instructions and memory:** `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and `AI/`.

Derived data lives **outside the vault**, in a per-user data folder. A synced vault would otherwise copy a regenerable 100 MB index to every device, and the vault's full text would sit in a path that a git repo or a sync client can see.

Folders: `Wiki/` uses PARA (`1-Projects`, `2-Areas`, `3-Resources`, `4-Archives`); `Active/` holds what changes daily (the board, the journal); `AI/` holds rules, memory and skills. The filing map, Where Things Go, gives each kind of knowledge one home, so people and agents file the same way. Cairn doesn't impose a layout: the map's place (`filing_map`, default `Wiki/Where Things Go.md`) and the generated files' folder (`system_dir`) are config, and `init.py` puts the starter files where the vault's config says and fills the map's path into `AGENTS.md`.

## 3. Components

### 3.1 The indexer (`okf_daemon.py`), C2

Runs on a schedule (every 6 hours). For each note it compares a hash of the body: unchanged notes cost nothing. A changed note with `type` and `description` already in its frontmatter is adopted as is. One without gets a one-line description from the AI, written back only if the file still holds exactly what was read. At most 40 AI calls per run; the rest wait.

Kanban card notes are indexed (`type = 'Kanban Card'`, the column in `description`) but never described or rewritten. Non-Markdown files are indexed by name as `Asset: ...`. `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` at the vault root are skipped.

Each run then writes `AI/System/index.md` (one line per note, boards collapsed to a count), `now.md`, the weekly card's scorecard, and the health line at the top of `log.md`; and restores any missing system file from the starter vault (`AGENTS.md`, the stubs, `working_memory.md`, `profile_light.md`, `skill_registry.md`). It never creates boards, the journal or other user notes.

### 3.2 Search, C2

Agents find notes with their own tools: listing folders, grep, reading files. Run 3 of the evaluation ([`specs/evaluation-run3.md`](../specs/evaluation-run3.md)) showed that a search protocol, a routing table and loaded skills added nothing clear over that once the upkeep half (the "where knowledge lives" table, `now.md`, working memory) was in place, so `AGENTS.md` no longer tells agents to search the index. `okf_search.py` stays as a tool for scripts and skills that need it, and for people: it ranks FTS5 keyword matches by bm25 with titles weighted 10×. With the optional vector store (`okf_vectors.py`, a small local embedding model, `docs/vectors.md`) it blends keyword and vector rankings by weighted reciprocal rank fusion: a query with search syntax leans on keywords (2:1), a plain question on vectors (1:2). Vector hits for notes changed since they were embedded are dropped, and search falls back to keyword only, saying why, whenever vectors can't be used ([`specs/vector-search.md`](../specs/vector-search.md)). `AGENTS.md` keeps the rules for weighing what agents find: archives are left out unless the question is about the past; the journal is the latest signal and the wiki the settled view; notes marked `author: ai` rank below the owner's own writing and are never quoted back as their view.

### 3.3 Instructions and memory tiers, C3

**Three layers, one direction** (specs/global-rules.md):

| Layer | File | Loaded | Holds |
|---|---|---|---|
| Global | `AI/global.md`, linked as `~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md` by `init.py --link-global` | every session, any folder | where the vault is, what to read at the start, the few rules that hold everywhere |
| Vault | `AGENTS.md` at the vault root | sessions in the vault, and any task that touches it | the boot sequence, where knowledge lives, the vault's hard rules |
| Repo | a repo's `AGENTS.md` (plus `.cairn/rules.md` in Cairn projects) | sessions in that repo | that project's rules |

Each layer points down to the next and doesn't repeat it. On a project matter the repo wins; on anything about the owner or the vault, the vault wins. The global file stays short, since every session pays for it.

The vault layer is one rules file, `AGENTS.md`, at the vault root, because every agent tool auto-discovers it; `CLAUDE.md` and `GEMINI.md` only import it. It holds the boot sequence (about 1,000 tokens), a "where knowledge lives" table, how to find and weigh notes, and the hard rules. **Add a rule every time an agent does something it shouldn't do again.**

Memory is split by how fast it changes:

| Tier | File | Written by | Changes |
|---|---|---|---|
| Now | `AI/Memory/now.md` | the indexer, every run, no AI | hours |
| Working | `AI/Memory/working_memory.md` | agents, write-through | weeks to months |
| Profile | `AI/Memory/profile_light.md` | agents, after the owner agrees | slowly |

`now.md` holds the board's Projects and inbox columns, cards in the filing flow (counted apart), working memory's dated "Coming up" items for the next 14 days, active traits, the last journal date, notes edited this week, stale memory sections and sync problems. It stays near 400 tokens.

Working memory keeps each fact in one section. Each section declares when it was verified, how often to review it and which notes it came from; the indexer flags it stale when a source changed after that date, a source is missing, or the review period has passed. Agents refresh only stale sections their task touches, update facts in place, and keep one `was:` line when an old value still explains something, naming the note that replaced it (`was: <old> (until YYYY-MM-DD; replaced per [[<newer note>]])`).

**Who writes what.** Instruction files change only with the owner's agreement; scripts write data, never instructions (I14):

| Files | Owner | Agents | Scripts |
|---|---|---|---|
| `AGENTS.md`, `AI/global.md`, skills, `profile_light.md` | edits | propose; edit once the owner agrees | never |
| `working_memory.md` | edits | write through, refresh stale sections | never (stale flags go in `now.md`) |
| `now.md`, `index.md`, `log.md`, `wiki_health.md`, the context budget's measured section | never by hand | read as data | write |
| Wiki notes | writes | edit on request, checked by the guard (I1) | file approved text (I3) |
| Cards | writes | never rewrite (I2) | move, label, archive |

Skills are Markdown files in `AI/Skills/`, listed in `skill_registry.md`, loaded one at a time. Native wrappers (for Claude Code, `~/.claude/skills/<name>/SKILL.md`) point at the vault file; only the vault file is edited.

### 3.4 The edit checker (`vault_guard.py`), C3

An agent editing notes can drop a paragraph, flatten a table or merge two lists without noticing. The guard keeps a baseline copy of every watched note (outside the vault) and, after each agent edit, checks the edited files strictly:

1. the set of notes matches (sync conflict copies like `Note 2.md` beside `Note.md` fail);
2. the ordered text matches, except that pure additions are allowed;
3. table blocks match block for block;
4. paragraph grouping matches;
5. no bare list or heading markers, no blank lines between bullets (skipped for `guard.own_writing` notes).

Drift in notes the agent didn't touch is the owner's: it's absorbed into the baseline (old copy kept in a history folder, every absorption logged). As a Claude Code hook it runs after Write/Edit and around Bash commands, so `sed` and script edits are caught too.

### 3.5 Board, cards and the filing flow, C4

Cards are plain notes, one per card, in `Active/Tasks/`, drawn as a board by `Active/Tasks.base` and the Kanban Card Actions plugin. Columns: **Next actions** (the inbox), Waiting for, **Projects** (active projects only), Someday/Maybe, Won't do; archived cards have `status: Archive`. There is one board; there is no separate backlog.

A card's label is its instruction: no label is a task. The filing flow (`okf_file_thoughts.py`, every 30 minutes) is a three-state machine on labels, driven by the owner's taps:

```
Thought ──(script: search index, AI picks page + heading, sets file_to)──▶ Proposed
Proposed ──(owner checks or edits file_to, taps)──▶ Approve
Approve ──(script: append card text verbatim, verify, archive card)──▶ status: Archive, filed: <date>
```

Candidate pages come from FTS over `thoughts.roots`, skipping `thoughts.skip_parts`. At most 10 proposals per run. When nothing fits, `file_to` says so and the card waits for the owner.

### 3.6 Goals, traits and the weekly scorecard, C4

People look at their board, not at goal documents, so the goals come to the board. The Review Growth repeat template is copied onto the board each Monday by the plugin; the indexer rewrites its body on every run (never its frontmatter) with each goal's measures, the active traits and the week's steps.

Sources are things the owner already produces: dated journal headings, archived copies of a habit's repeat card, git tags and commit weeks in configured repos, rows in an applications table, and (with a growth game) camp meters. Quarterly counts are judged against the share of the quarter that has passed. Missing data shows as "no data", never as zero.

Traits are ongoing practices and themes that never finish. They are not tasks; they show in `now.md` and on the weekly card. A growth game, if configured, is only a UI over the same notes: with one the card links to its camp, without one it asks for a journal line.

**The weekly check-in comes to the owner** ([spec](../specs/weekly-check-in.md)): while a weekly card is in the inbox, `now.md` shows one line and the agent offers a three-part check-in in chat, once a day at most (skill `weekly_review`). `okf_check_in.py` records the offer and the answer in `AI/Memory/check_ins.md` and archives the card. A quarterly card in the inbox replaces it that week: Quarterly check-in is the other repeat card that ships (questions answered in the journal). `okf_mind_review.py` gives a monthly review only the journal entries since its last bookmark.

### 3.7 Housekeeping, C1

- `okf_sync_tidy.py` (hourly) moves sync conflict copies out of the Obsidian config folders into the data folder (never deletes), warns when they pile up (a device on the wrong config folder) or when a desktop-only plugin is enabled for the phone, and flags paths too long for Windows.
- `okf_wiki_lint.py` (monthly) writes a tick-list of broken links, unwritten concept links, empty notes and orphans. It reports; it never edits.
- `secret_scan.py` keeps secrets out of a vault kept in git: as a pre-commit hook it blocks credential-looking text (API keys, OAuth tokens, private keys, password assignments) and never-commit files (databases and the names in `secrets.never_commit`), printing where and what kind but never the value. `--history` checks every commit; `--install-hook` writes the hook, which fails closed when there is no Python 3.10+ to run it.

### 3.7a Installing into a vault (`install.py`), all capabilities

The repo is where Cairn is developed; a vault runs an installed copy. `install.py <vault>` copies the scripts listed in `cairn/MANIFEST` into `<vault>/AI/Scripts/` and writes `cairn.lock.json` beside them (the commit, the date, each file's SHA-256). Nobody edits the installed copy: a fix goes into Cairn and is installed again. A file that no longer matches the lock (a hand edit) or a same-named file with no lock (the vault's own copy) stops the install unless `--overwrite` is given; replaced files are backed up with a `restore.sh`. Files not in the manifest (`.env`, `tests/`, the vault's own tools) are never touched. The health line shows `cairn <version>` and any edited files. `init.py`, `install.py`, `new_project.py` and the templates stay in the checkout, so an installed daemon skips restoring missing system files; running `init.py <vault>` again does that. Spec: [`specs/vault-install.md`](../specs/vault-install.md).

### 3.8 Projects from specs, C5

`new_project.py "<Name>" "<one line>" [--kind software|work]` builds a project from layers in `templates/project/`: `common/` (the project's own `AGENTS.md`, the brief, `docs/strategy.md`), the kind (`software/`: `experiments/`, the prototype skill and the reviewer agent; `work/`: `drafts/`, `deliverables/`, `reviews/`, `docs/rubric.md` and a media `.gitignore`). Cairn prescribes no stack or toolset: a project picks its own in the strategy step and adds its own CI (`.github/workflows/ci.yml`) once there's code; the software rules fix the principles (tests first and automated, pinned dependencies, small diffs, no swallowed errors, no copied code). Software goes in `projects_dir`, work in `work_dir`. It makes the first commit, on which Cairn's checks pass, installs the secret-scan pre-commit hook and writes one pointer note, `<projects_notes>/<Name>/<Name>.md`, with `kind`, `status`, `next` and `repo` in its frontmatter. The vault holds why and status; the project holds the work. Nothing is duplicated between them. Spec: [`specs/project-factory.md`](../specs/project-factory.md).

**Cairn-managed files.** The rules every project shares are not copied into its `AGENTS.md`: they live in `.cairn/rules.md` (from `templates/project/rules/common.md` plus the kind's section), beside `.cairn/secret_scan.py` and `.cairn/check_links.py` (copies of the scripts in `cairn/`, so a project needs nothing outside itself), Cairn's CI workflow `.github/workflows/cairn.yml` (the secret scan over all history and the link check, actions pinned to SHAs; the project's own `ci.yml` is never Cairn's), Dependabot, the spec template, and for software the reviewer agent and prototype skill. `.cairn/lock.json` records the Cairn commit, kind and each managed file's SHA-256. `--update <repo>` rewrites a managed file only if it still matches the lock (Cairn wrote it and nobody changed it), adds missing ones, and leaves any other copy alone and reports it; the changes are committed on a new branch `cairn-update-<date>`, never the current one. `--adopt <repo> <Name>` brings an existing repo in by adding `.cairn/` only, on `cairn-adopt-<date>`, and lists the template files it lacks; a later `--update` then adds those that are missing and keeps the repo's own versions of the rest. Both refuse a repo with uncommitted changes. Nothing is pushed.

**Strategy first.** Every project's first task is `docs/strategy.md`: the question this round answers, the approach per part (predictive where risk is high, other work depends on it, scope is settled, or testing and change are expensive; adaptive where scope moves and change is cheap), the fastest test, the loop, a dated pivot log, the promotion gate (scratch zone to product only through a spec and checks) and named debt. Work projects use the same playbook with a rubric and fresh-context reviews in place of tests.

**Process scales with the work.** Every request is sized first, lightest by default (the starter `AGENTS.md` holds the rule; the `project_playbook` skill holds the rest, loaded only when needed):

| Size | Process |
|---|---|
| Ask (a question, a lookup, a note) | None |
| Change (a fix, a tweak) | A failing test, then the fix |
| Feature (crosses a one-way door, or spans sessions) | A thin spec, then `spec_and_verify` |
| Project (a new repo, weeks of work, serves a goal) | Brief → prototype → spec → build and verify → keep, change or kill |

One-way doors are what's expensive to undo: data formats, anything that edits or deletes the owner's notes, privacy and security, anything others depend on. Two-way doors (layout, wording, heuristics) are iterated in code. An agent that thinks a request needs a bigger size says so in one line and lets the owner decide.

A project starts with `docs/brief.md`: the problem, the goal it serves, two or three user journeys, the riskiest assumption and kill criteria. Prototypes live in `experiments/` and are never promoted by copying. Each spec (`specs/_TEMPLATE.md`) names the journey it serves and its door, and writes acceptance criteria as `WHEN … THE SYSTEM SHALL …`, each a failing test before code is written. A fresh context reviews the result against the spec, with a second model for one-way doors when one is available. At each quarterly check-in every active project gets keep, change or kill, judged against its brief.

### 3.9 AI without API keys

The two AI uses (descriptions and filing proposals) run `claude -p` on a small model under the owner's subscription, with a long-lived token from `claude setup-token` kept in a `.env` file next to the scripts. The session is locked down: Cairn's own system prompt, no tools, no thinking. Without a token everything still runs mechanically, and the health line says `descriptions mechanical (no token)`.

## 4. Contracts

Formats the components share. A change to any of these is a breaking change: update the readers, the starter vault and the tests together.

### 4.1 Configuration

`okf.config.json`, found in this order: `$OKF_CONFIG`, `<vault>/AI/okf.config.json` (where `init.py` writes it: the config travels with the vault), the repo root (a fallback for running from a checkout). Merged key by key over `DEFAULTS` in `cairn/okf_common.py`, which is the reference for every key. The vault comes from `$OKF_VAULT_PATH`, the config's `vault` key, or the scripts' location inside a vault. The data folder comes from `$OKF_DATA_DIR`, then `data_dir`, then the OS default (Application Support, `%APPDATA%`, `$XDG_DATA_HOME`). All vault paths in config are vault-relative. `jobs_machine` (default `""`, any machine) names the one machine that runs the scheduled jobs; this machine's name is `$OKF_MACHINE`, else the host name without `.local`, compared ignoring case.

### 4.2 Note frontmatter

```yaml
type: Project            # free text; the index groups by it
description: One line.   # quote it if it contains ": "
tags: [project, active]
author: ai               # only on notes an AI wrote mostly itself
```

Project pointer notes (`<projects_notes>/<Name>/<Name>.md`) add `kind: software|work`, `status: active|paused|done`, `next: <one line>` and `repo: <path>`; their `## Status log` holds `- YYYY-MM-DD: …` lines. A note without `status` isn't listed.

### 4.3 Cards

```yaml
board: Tasks
status: Next actions     # the column, or Archive
position: 3              # order within the column
labels: [Thought]        # optional
file_to: "[[Wiki/2-Areas/X|X]] › Heading"   # filing flow only
archived_from: Next actions                 # set when archived
archived_on: 2026-12-11                      # set when archived by the plugin or the check-in
filed: 2026-12-11                           # filing flow only
```

Repeat templates live in `Active/Tasks/Repeats/` with `repeat_board`, `repeat` (`weekly on Mon`, `monthly on 1`, `every 91 days`), `repeat_column` and `repeat_start`.

### 4.4 Text formats inside notes

| Where | Format |
|---|---|
| Journal entries | `## MM/DD/YYYY` headings, newest at the bottom |
| Goals | `### N. Name: why` headings; targets as `- key: number` lines under `## Targets` |
| Traits | `### Name` items under `## Active`, each with a `**What:**` line |
| Working memory sections | `## Title`, then `> verified YYYY-MM-DD · review every N days · sources: [[A]], [[B]]` |
| Coming up | `- YYYY-MM-DD: what` bullets under working memory's `## Coming up` |
| now.md projects | `## Projects (N active, …)`, one line per active pointer note: `- Name (kind) · last commit YYYY-MM-DD · next: …`, or `· repo missing: <path>`; never cut for length (at most 9 lines) |
| Scorecard projects | a `**Projects**` block on the Review Growth card, `- Name: no commit or status-log entry for N days. Keep, change or kill?`, only when an active project has been quiet 14 days |
| Check-in line | `now.md` `## Check-in`: `- Weekly check-in due (card YYYY-MM-DD): skill weekly_review`, while a weekly card is open, no quarterly card is, and none was offered today |
| Check-ins | `AI/Memory/check_ins.md`: `- YYYY-MM-DD: offered` or `- YYYY-MM-DD: <goal>: act\|retarget\|let go: <the owner's words>` |
| Health line | first lines of `AI/System/log.md`: `> last_run: …` and `> health: …`; the health part lists memory, AI mode, sync, failed jobs, the context budget (`okf_budget.py`, from the budget note), vectors and the installed Cairn version |

### 4.5 Database

`<data dir>/okf_brain.db`:
- `files(filepath PRIMARY KEY, content_hash, mtime, type, description, tags, last_updated)`
- `files_fts(filepath UNINDEXED, title, body)`, FTS5, `porter unicode61`

`<data dir>/okf_vectors.db` (optional, written only by `okf_vectors.py`):
- `chunks(filepath, n, content_hash, text_hash, head, vec)`: one row per ~150-word chunk; `vec` is 384 float32 numbers; `content_hash` is the note's in `files` when embedded
- `meta(key, value)`: `model`, `model_sha256`, `chunk_words`, `built`, `built_epoch`

### 4.6 Command line

| Script | Flags | Writes |
|---|---|---|
| `init.py <vault>` | `--dry-run` | missing starter notes, `.claude/settings.json`, `AI/okf.config.json` |
| `init.py <vault> --link-global` | `--dry-run` (unknown flags are refused) | links `~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md` to `AI/global.md` where missing or where the old link's target is gone; never a real file, a folder or a readable-or-not link elsewhere; never tool settings |
| `install.py <vault>` | `--dry-run`, `--overwrite` | `AI/Scripts/` (manifest files), `cairn.lock.json`, backups in the data folder |
| `okf_daemon.py` | | DB, `index.md`, `log.md`, `now.md`, scorecard, missing system files |
| `okf_file_thoughts.py` | `--dry-run` | labeled cards, target pages |
| `okf_search.py "<query>"` | `--limit N` (default 10, or 8 with vectors; a last line says when more match), `--all` (include archives), `--json`, `--db`, `--no-vectors` | nothing (reads the databases) |
| `okf_vectors.py` | `--db`, `--store`, `--rebuild` | `okf_vectors.db` (optional; needs the vector libraries) |
| `eval/search_bench.py` | `freeze`, `derive`, `run --variant old|ranked|blend [--held-out]`, `grid`, `compare [--held-tag]`, `split [--tag]`, `queries`, `spotcheck` | frozen index copies, their vector stores and results in the given bench folder (data folder) |
| `okf_sync_tidy.py` | `--dry-run` | moves conflict copies to the data folder |
| `okf_wiki_lint.py` | `--dry-run` | `AI/Memory/wiki_health.md`, `wiki_health.json` |
| `okf_check_in.py` | `--offered`, or `--goal <goal> --answer act\|retarget\|letgo [--note <text>]` | `AI/Memory/check_ins.md`; archives open weekly cards |
| `okf_mind_review.py` | `--done`, `--status` | bookmark in the data folder |
| `vault_guard.py` | `--init`, `--accept <path>`, `--hook` | baseline and history in the data folder |
| `secret_scan.py` | `--staged`, `--history`, `--install-hook`; `--repo <path>` for a project instead of the vault | nothing, or `.git/hooks/pre-commit` |
| `check_links.py [root]` | | nothing (exit 1 on a broken relative Markdown link) |
| `new_project.py <Name> [desc]` | `--kind software\|work`; `--update <repo>`; `--adopt <repo> <Name> [desc]` | new project folder, `.cairn/`, pointer note; update and adopt commit on a new branch |
| `eval/make_copies.py` | `--vault`, `--out`, `--tasks`, `--memory`, `--scripts`, `--no-index` | snapshot and condition copies in the eval folder (outside the vault) |
| `eval/run.py` | `--out`, `--tasks`, `--max-runs`, `--fixed`, `--model` | one result file per run, with the files the agent read (`opened`) |
| `eval/grade.py` | `--out`, `--tasks`, `--model`, `--owner-sheet`, `--n` | one grade file per run; the owner's blind sheet |
| `eval/score.py` | `--out`, `--tasks`, `--compare <earlier run>` | `score.md` (with miss causes and the working-with-you grade), `chart.svg` |

The guard's hook reads Claude Code's hook JSON on stdin and exits 2 with a message when it finds damage; otherwise 0.

## 5. Invariants

Rules every change must keep. Specs cite them by number; each should have a test.

1. **I1, no silent overwrite.** A script writes a note someone may edit (wiki pages, cards, the budget note, the weekly card template) only if the file still holds what it read, and atomically (temporary file, then rename); otherwise it skips, says so, and retries next run. Notes only scripts write (`now.md`, `index.md`, `log.md`, `wiki_health.md`) are written plainly. Each scheduled job holds a per-job OS lock in `<data dir>/locks/`, so two copies of one job never run at once; nothing locks out agents or other jobs (specs/one-writer.md).
2. **I2, cards are the owner's.** No AI rewrites card text. The filing flow may change only labels, `file_to`, `status`, `archived_from` and `filed`, and only on cards the owner labeled. `okf_check_in.py` may archive the weekly card (`status`, `archived_from`, `archived_on`) once the owner has answered.
3. **I3, verbatim filing.** Approved text is appended word for word, and removing the inserted lines must give back the original page exactly, or nothing is written.
4. **I4, data is not instructions.** Only `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and `AI/` (with `AI/global.md`) carry instructions, plus the same three files (and `.cairn/rules.md`) of the code repo a session works in. Note and card text sent to a model is marked as data.
5. **I5, missing means skipped.** A missing config entry, note or folder turns a feature off; it never crashes a run or creates the user's notes. (System files are the one thing restored.)
6. **I6, never delete.** Scripts move or archive (trash, data folder), never delete user files.
7. **I7, derived data stays out.** Indexes, baselines, history and state live in the data folder, never in the vault or the repo.
8. **I8, no paid calls.** AI runs only through the owner's subscription, capped per run; without it every script still completes.
9. **I9, regenerable.** Everything in layer 2 and every generated note can be deleted and rebuilt from layer 1.
10. **I10, visible health.** A stopped index, AI turned off, stale memory and sync trouble show in the `log.md` health line or `now.md`, never only in a log file.
11. **I11, never overwrite on init.** `init.py` and system-file restore create only what is missing. In the home folder, `--link-global` writes only a missing target or replaces a broken link, and never touches tool settings.
12. **I12, portable.** Standard library on Python 3.10+ (PyYAML only in the indexer; was 3.7+ until 2026-12-15); optional vector search uses `numpy`, `onnxruntime` and `tokenizers`, and everything else works without them, search falling back to keyword only; paths joined per OS; vault-relative paths stay under 175 characters.
13. **I13, nothing personal in the repo.** Every commit passes the privacy scan (pre-commit and CI).
14. **I14, scripts don't write instructions.** No script edits an existing `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `AI/global.md`, skill or profile (restoring a missing one from the starter templates, I11, is the one exception); agents change them only with the owner's agreement. Working memory is the one instruction-side file agents write on their own. A project's `.cairn/rules.md` is Cairn's file, not the project's: `new_project.py --update` may change it, but only on a branch the owner reviews and merges, and only while it still matches the lock.

## 6. Decisions

| Decision | Chosen | Rejected, and why |
|---|---|---|
| Where the index lives | Data folder outside the vault | In the vault: synced to every device, full text in a git-visible path |
| Search | FTS5 keyword with stemming, ranked by bm25 with titles weighted 10× (`okf_search.py`); optional local vectors blended in (2026-12-15) | Embeddings as the only search: they lose exact lookups agents type. Embeddings left out entirely (the earlier choice): the search test set showed keyword search finds 3 of 10 differently worded queries, and the blend raised that, with the store's age in the health line so it can't go stale unnoticed again |
| How agents find notes | Browse and grep, steered by the small "where knowledge lives" table in `AGENTS.md`, `now.md` and working memory (2026-12-20) | A routing table, a search protocol and a loaded skill list: evaluation run 3 found they added nothing clear (full 19.2 vs lean 18.0 of 26) while costing upkeep. Lean's gain over plain notes came mostly from the memory files, which hold the facts themselves |
| Keeping the map current | By hand, at major structural changes (a new area or project made on purpose); "Where Things Go" stays a light filing map for people and the filer (2026-12-20) | Co-managed rows that Cairn adds or a check that flags stale rows: structure rarely changes, so the machinery would cost more than it saves |
| Instructions | One `AGENTS.md`, stubs import it | One file per tool: they drift apart |
| Rules outside the vault | A short global file in the vault, linked into each tool's home rules on request; a real file there is left alone with the import line printed; a deleted `global.md` stays deleted (2026-12-21) | Writing `~/.claude/settings.json` to grant read access: it holds the user's own permissions, and a bad merge there costs more than one prompt, so the snippet is printed. Restoring `global.md` like other system files: someone who deleted it may not want a global layer |
| Memory | Three tiers by rate of change, stale flags from sources | One memory file: old facts stated as current |
| Task list | One board, inbox plus Projects column | A separate backlog board: two places to look, the second goes stale |
| Sorting captures | Labels on cards (one tap, any device) | Separate capture apps or folders per kind: a decision at capture time |
| Filing thoughts | AI proposes, owner approves | AI files directly: wrong homes, unreviewed edits to the wiki |
| Journal router | Not shipped; feelings go straight into the journal | A label that cron moves: one more script and label for little gain |
| Goals on the board | A weekly card rebuilt from data already produced | A goals dashboard: nobody opens it |
| Growth game | Optional, outside Cairn | Required: personal content in its code, and Cairn must work without it |
| AI | `claude -p` on the subscription | API keys: per-call cost and key handling |
| Edit safety | Strict structural guard as a hook | Trusting the agent's diff: damage was found weeks later |
| Projects | Code in its own repo, one pointer note in the vault | Code in the vault: syncs build output, mixes with notes |
| How much process | Sized per request; full playbook only for big or hard-to-undo work | Spec for everything: overhead on every question. No specs: one-way doors broken by fast iteration |
| Where a vault's scripts come from | An installed copy in `AI/Scripts/` with a lock file, from the checkout (2026-12-15) | Running from the checkout: the vault can't travel and drifts from a moving repo. The repo inside the vault: iCloud syncs `.git` file by file and makes conflict copies in it, and Cairn's own docs and starter `AGENTS.md` would be indexed and read as instructions |
| The user story | A one-page brief per project; specs name a journey from it | Stories inside each spec: no view of the whole; a full PRD: too heavy for one person |

## 7. Failure modes

| Failure | Detected by | Result |
|---|---|---|
| Cron stopped | `last_run` in the health line | Agents fall back to grep and direct reads |
| No AI token | Health line `descriptions mechanical (no token)` | Mechanical descriptions skipped; filing waits |
| Agent damages a note | Guard hook, exit 2 | The agent stops; the owner fixes or accepts |
| Sync conflict copies | `okf_sync_tidy.py`, `now.md` | Copies moved aside; warning when they pile up |
| A key or token about to be committed to the vault's git | `secret_scan.py` pre-commit hook | Commit stopped; file and line shown, never the value |
| Memory out of date | Stale flags | Listed in `now.md`; refreshed when a task touches it |
| Filing target edited meanwhile | I1, I3 verification | Refused; retried next run |
| Card edited while the AI was choosing | I1 (`Card.save` checks) | Edit kept; proposal retried next run |
| A job started while its last run is still going | Per-job lock | `<job>: already running, exiting`, exit 0 |
| Jobs scheduled on a second machine | `jobs_machine` | `<job>: scheduled jobs run on <hub>; this is <name>, exiting`, exit 0; the health line's time stamp shows the hub's last run |
| A scheduled job crashes, exits with an error or is killed | `run_job` records how each run ended in `<data dir>/jobs/` (the error's type only); health line `JOBS FAILED: <job> N in 24h (<error>, last <time>)` | Shown for a day after a failure, and until the job next succeeds. A daemon that fails can't write the line: its `last_run` goes stale instead |
| Planted instructions in a note | I4 | Reported to the owner, not followed |
| Vector store stale or missing | Health line `vectors <age>, N notes behind`; search's `keyword only (<reason>)` line | Changed notes found by keyword only until the next build; over 7 days behind, search is keyword only |
| Vector model missing or altered | Hash check in `okf_embed.py` | Search keyword only, with the reason; `okf_vectors.py` refuses to build |

## 8. Testing

`tests/test_okf.py` builds throwaway vaults with a test config and covers each component; CI runs it on Ubuntu and macOS, Python 3.10 and 3.13, plus the privacy scan. `tests/test_install.py` covers the installer on temp vaults and checks that `cairn/MANIFEST` lists every script and that installed scripts import only the standard library at top level. `tests/test_vectors.py` uses a stub embedder where numpy is installed and skips otherwise; its one test against the real model (reference vectors in `tests/fixtures/`) runs only where the model is. A new spec adds its acceptance criteria as tests here before code. The evaluation (with the system vs notes only vs built-in memory, scored against an answer key) is the end-to-end check and is rerun after big changes.

## 9. Open questions and known limits

- **Direction:** milestones and the questions that set direction are in the [roadmap](roadmap.md).
- **Inbox sections and duplicate check** in wiki pages: proposed, not built.
- **More scorecard sources** (a calendar, for exercise goals): not built.
- **Windows:** paths and the data folder are handled, but the scripts have not been run on Windows; scheduling there is Task Scheduler and undocumented.
- **The hub has to stay on:** cron skips jobs while the computer sleeps. `jobs_machine` keeps a second machine from running them, but nothing takes over when the hub is off. Setup says so plainly for 0.1; the roadmap's "Later or maybe" holds the idea that would loosen it.
- **Script names** keep their `okf_` prefix for now.
- **When search earns its place:** run 3's tasks rarely needed it. Overlapping notes and subjects with many synonyms are where vector search should help; test that with tasks written for it before telling agents to use the index again.

## 10. What testing has taught us

**The aim** is the targets in §1: right answers (T1), little of the owner's time (T2), few tokens (T3), fast (T4). This section is the evidence behind "how a piece earns its place". Full results: [`evaluation.md`](evaluation.md) and the run specs in [`specs/`](../specs/).

### What we tried, and what it showed

| Tried | Result | So |
|---|---|---|
| **More context from notes and productivity tools:** `now.md` (generated: active projects, inbox, coming up), working memory (facts that change over weeks, dated), the profile | Run 3: plain notes 12.8 of 26, the same notes plus these 18.0. Not-found misses 29 → 12, cost per correct answer $1.37 → $0.62, times asked 1.40 → 0.22 per correct | **The core of Cairn.** Context that holds the facts, kept current, beats context that points at them: lean opened working memory in nearly half its runs and often answered from it |
| **A navigation system:** a routing table (task → notes to read), a search protocol, a full-text and vector index, a skill list at startup | Run 3: full 19.2 vs lean 18.0 (90% interval −0.5 to +3.0), 1 more task right every time; 17% more tokens per run. Close, not clear | **Cut from `AGENTS.md` (2026-12-20).** A ten-row "where knowledge lives" table and `grep` were enough. The index stays for the scripts and skills that use it |
| **The AI keeping its own memory** (an export of Claude's memory, ~6,000 words, as `CLAUDE.md`) | Last in runs 1 and 2 (both leaked, but the same in each): more stale facts, about twice the asks, half the looking | A big memory the agent trusts goes stale quietly. Keep memory small, dated and checked against notes |
| **Better search on its own test set:** ranking (bm25, titles 10×), vectors (hit@3 13 → 17 of 35), one row per section (not adopted) | Real gains on the search test; no clear gain in answers once agents could grep | A better tool isn't a better answer. Measure changes on answers |
| **Upkeep fixes:** newer facts win with `was:` lines, check edits after writing, strip embedded images from the index (154 MB → 9.3 MB) | Run 3: 6 stale facts in 78 runs for lean and full, 7 for notes only, most from two facts the notes didn't hold yet | Cheap rules that keep notes trustworthy pay off more than reading machinery |

### How to test it without fooling yourself

- **Isolate the agent.** Claude Code loads `CLAUDE.md` and `.claude/` from every folder above where it runs. Copies inside the owner's home loaded the owner's global rules, which name the real vault, so runs 1 and 2 read the live vault in most runs and their setup comparisons are void. Run copies outside the home folder, refuse to start under any instruction file, turn auto-memory off, and keep every tool call so leaks can be counted.
- **Write held-out tasks you never tuned on**, by someone (or an agent) that doesn't see the system. Run 1's gain vanished on its held-out tasks.
- **Fix the verdict rule before the run** and don't change it after seeing results. New measures (such as times asked) go into the next run's rule.
- **Keep the grader blind and narrow.** Showing it which files the agent opened lowered grades (16.0 → 13.5 on 30 regraded answers); that question is now asked separately, only for misses. The model grader and the owner agreed only 47% of the time, so trust differences between setups more than absolute scores.
- **Run each task three times** and count tasks right every time, not only the average.
- **Watch the harness itself:** usage-limit notices saved as answers, blocked tools, and copies pointed at live data all showed up as fake results before they were caught.

### Still open

- **When search earns its place:** overlapping notes and subjects with many synonyms. Test with tasks written for that before telling agents to use the index again.
- **Which part of the context does the work:** run 3 can't separate the map table from the memory files. Usage points at memory.

