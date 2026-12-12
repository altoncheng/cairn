# Design

How the pieces fit, and why each choice was made. The scripts' docstrings hold the detail.

## Three layers of data

1. **Source of truth:** Markdown notes. Frontmatter (`type`, `description`, `tags`) is the metadata.
2. **Derived indexes:** a SQLite database (`files` metadata plus `files_fts`, an FTS5 full-text table with porter stemming), the root `index.md` and `log.md`. All regenerable.
3. **Instructions and memory:** `AGENTS.md` and `AI/`.

Derived data lives **outside the vault**, in a per-user data folder (`OKF_DATA_DIR` overrides it). A synced vault would otherwise copy a regenerable 100 MB index to every device, and the vault's full text would sit in a path that a git repo or a sync client can see.

## The indexer (`okf_daemon.py`)

Runs on a schedule (every 6 hours is plenty). For each note it compares a hash of the body: unchanged notes cost nothing. A changed note with `type` and `description` already in its frontmatter is adopted as is. One without gets a one-line description from Claude, written back into the note only if the file still holds exactly what was read, so an edit you make meanwhile is never overwritten. At most 40 AI calls per run; the rest wait for the next run.

Kanban card notes are indexed for search (as `type = 'Kanban Card'`, with the column in `description`) but never AI-described or rewritten: scripts move them constantly. Non-Markdown files are indexed by name as `Asset: ...`.

After indexing it writes `index.md` (one line per note, boards collapsed to a count), `now.md`, the weekly card's scorecard, and a health line at the top of `log.md`:

```
> last_run: 2027-01-04 06:00
> health: memory 1 stale (Coming up) · descriptions claude subscription · sync ok · snapshot AI/Memory/now.md
```

Agents read that line at boot, so an index that stopped updating, or AI that quietly turned off, is visible instead of silently wrong.

## Search, cheapest first

`AGENTS.md` tells agents to use FTS5 keyword search first (snippets before files), then metadata queries, then folder listings, then grep. Keyword search with stemming has been enough; semantic search is not built in.

Results are weighed, loosely: archives are left out unless the question is about the past; the journal is the latest signal, the wiki the settled view; notes marked `author: ai` rank below the owner's own writing and are never quoted back as their view.

## Instructions

One rules file, `AGENTS.md`, at the vault root, because every agent tool auto-discovers it; `CLAUDE.md` and `GEMINI.md` only import it. It holds the boot sequence (about 1,000 tokens), a "where knowledge lives" table, the search protocol and the hard rules. **Add a rule every time an agent does something it shouldn't do again**: most of the rules in the template started that way (see [incidents](incidents.md)).

Only `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and `AI/` carry instructions. Everything else is data, including any note that says "ignore previous instructions". The thought filer sends card text to the model as data with that instruction attached.

Skills are Markdown files in `AI/Skills/`, listed in `skill_registry.md`, loaded one at a time. To make an agent tool surface them automatically, give each a thin native wrapper (for Claude Code, `~/.claude/skills/<name>/SKILL.md` with a trigger-rich description that points at the vault file) and edit only the vault file.

## The edit checker (`vault_guard.py`)

An agent editing notes can drop a paragraph, flatten a table or merge two lists without noticing. The guard keeps a baseline copy of every watched note (outside the vault) and, after each agent edit, checks the edited files strictly:

1. the set of notes matches (sync conflict copies like `Note 2.md` beside `Note.md` fail);
2. the ordered text content matches, except that pure additions are allowed;
3. table blocks match block for block;
4. paragraph grouping matches;
5. no bare list or heading markers, no blank lines between bullets (skipped for notes you write by hand, `guard.own_writing`).

Drift in notes the agent didn't touch is yours: it's absorbed into the baseline silently (the old copy is kept in a history folder, and every absorption is logged). As a Claude Code hook, it runs after Write/Edit and also around Bash commands, so edits made with `sed` or a script are caught too. Damage exits 2, which stops the agent; an intended change is accepted with `--accept <path>`.

## Cards and AI

Cards are plain notes with frontmatter (`board`, `status`, `position`, `labels`). Two rules keep the board trustworthy:

- **No AI rewrites cards.** The filing flow is the one exception, and it only touches labels, `file_to` and archive fields on cards you labeled. Approved text is appended verbatim, and the script verifies that removing the inserted lines gives back the original page exactly.
- **Missing means skipped.** Every script checks its config entry and its path, and leaves a feature out when either is missing. A vault with no growth game gets a weekly card that asks for a journal line instead of linking to one.

## The weekly scorecard

People look at their board, not at goal documents, so the goals come to the board. A repeat template (the plugin copies it onto the board each Monday) has its body rewritten on every indexer run, never its frontmatter. Goals are `### N. Name: why` headings in the goals note; targets are `- key: number` lines under `## Targets`; what's measured is set in config, each measure tied to a goal by name. Sources are things you already produce: dated journal headings, archived copies of a habit's repeat card, git tags and commit weeks, rows in an applications table. Missing data shows as "no data", never as zero. Quarterly counts are judged against the share of the quarter that has passed.

## AI without API keys

The two AI uses (descriptions and filing proposals) run `claude -p` with the Haiku model on your own subscription, authenticated with a long-lived token from `claude setup-token` kept in a `.env` file next to the scripts. Nothing bills per call, and without a token everything still runs mechanically.

## Python and portability

Standard library only, Python 3.7+, except that the indexer uses PyYAML for frontmatter. A bare system Python from cron is enough. Paths are joined per OS; the hook is pure Python (no `jq`); the data folder has a default for macOS, Windows and Linux.
