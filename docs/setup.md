# Setup

Do this on the **hub**: the one computer that stays on, runs the scheduled scripts and hosts your agent sessions ([what Cairn needs](../README.md#what-it-needs)). Other devices only need Obsidian and a synced copy of the vault; don't repeat these steps there.

## 1. Get the code

```bash
git clone <URL> cairn    # copy the URL from the green Code button on the repo's GitHub page
cd cairn
python3 -m venv .venv
.venv/bin/python -m pip install pyyaml
```

Use `git clone`, not a downloaded ZIP: `install.py` records which version it installed, and it reads that from git.

Install Python 3.13 first; 3.10 is the oldest that works, and it no longer gets security updates. Check yours with `python3 --version`.

The `.venv` folder is a private copy of Python for Cairn. Many Homebrew and Linux Pythons refuse `pip install` outside one ("externally-managed-environment"), and it gives the scheduled jobs a Python that is new enough and has PyYAML, which the indexer needs. On Debian or Ubuntu, `python3 -m venv` may first ask for `sudo apt install python3-venv`. Keep the `cairn` folder where it is after setup, because the scheduled jobs use the Python inside it.

## 2. Set up a vault

```bash
.venv/bin/python cairn/init.py ~/Documents/MyVault --dry-run   # see what it would write
.venv/bin/python cairn/init.py ~/Documents/MyVault
```

It works on a new folder or on a vault you already use. It only creates files that don't exist, and it never overwrites or deletes anything. It writes:

- the starter notes (`AGENTS.md`, `AI/` memory and skills, the task board, the journal, Goals, Traits, Where Things Go), with today's dates filled in;
- `AI/okf.config.json` in the vault, your settings (it travels with the vault);
- `<vault>/.claude/settings.json` with the edit-checker hooks, if the vault doesn't have one.

`init` ends by printing the remaining commands with your paths filled in, so you can paste those instead of the ones below.

Then install the scripts into the vault: `.venv/bin/python cairn/install.py ~/Documents/MyVault`. It copies them to `AI/Scripts/` with a lock file; run it again after you update Cairn. Don't edit the installed copies: the next install stops on a hand edit, and the health line flags it.

When the indexer runs from a checkout it also restores any missing system file (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, working memory, profile, skill registry) on each run, again never overwriting. It never creates user data such as boards or the journal.

**Existing vault?** Point the config at your own folders instead of the starter ones: the board, the journal, the goals and traits notes. Anything you leave out is skipped.

## 3. Obsidian

1. Open the vault. In Settings → Core plugins, turn on **Bases**.
2. Install **[Kanban Card Actions](https://community.obsidian.md/plugins/kanban-card-actions)** (Settings → Community plugins → Browse). It draws `Active/Tasks.base` as a board and adds labels, archiving and the repeat cards in `Active/Tasks/Repeats/`.
3. Open `Active/Tasks.base`.

To stop a repeat card, move its template from `Active/Tasks/Repeats/` into a `Stopped/` folder there.

## 4. The edit checker

```bash
python3 "<vault>/AI/Scripts/vault_guard.py" --init     # first baseline
python3 "<vault>/AI/Scripts/vault_guard.py"            # strict check of every watched note
```

The hooks `init` wrote are:

```json
{"hooks": {
  "PreToolUse":  [{"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/AI/Scripts/vault_guard.py\" --hook"}]}],
  "PostToolUse": [{"matcher": "Write|Edit|MultiEdit|NotebookEdit|Bash", "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/AI/Scripts/vault_guard.py\" --hook"}]}]
}}
```

If your vault already had `.claude/settings.json`, add them yourself. Accept an intended change with `python3 "<vault>/AI/Scripts/vault_guard.py" --accept "<vault-relative path>"`.

### Global rules in every session (optional)

`init` copies `AI/global.md`: a short rules file with your vault's path, what to read at the start of a session (`profile_light.md`, `now.md`), and the few rules that hold everywhere. To have Claude Code and Gemini CLI load it in every session, in any folder, link it into your home folder:

```bash
python3 cairn/init.py "<vault>" --link-global --dry-run   # see what it would do
python3 cairn/init.py "<vault>" --link-global
```

It links `~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md` to the vault's file. If either already exists as your own file (or a link to one), it leaves it alone and prints what to add: for Claude Code an `@` import with spaces escaped, and for both a sentence telling the agent to read the file (Gemini CLI's imports can't reach a file outside its own folder). A link whose target is gone is replaced, and the message names where it pointed. If you move the vault, run `--link-global` again and edit the **Vault:** line at the top of `AI/global.md`; `--link-global` warns when that line names another place. On Windows it prints these steps instead of linking. It also prints a snippet for `~/.claude/settings.json` that lets sessions in other folders read the vault without asking; Cairn never edits that file, so merge it yourself. Edit the rules in the vault, never through the links. If you delete `AI/global.md`, it stays deleted; run `init.py` again to get the starter back.

### If the vault is a git repo

Install the secret check as its pre-commit hook (after `install.py`, from the vault root):

```bash
python3 AI/Scripts/secret_scan.py --install-hook
```

It blocks keys, tokens and never-commit files (databases, plus `secrets.never_commit` in your config; a list you set replaces the default `.env`, `credentials.json`, `token.json`, so repeat those). If you already have a pre-commit hook, it leaves it alone: add `python3 AI/Scripts/secret_scan.py --staged` to it yourself.

## 5. AI descriptions and filing (optional)

```bash
claude setup-token
```

Put the token it prints in `<vault>/AI/Scripts/.env` as `CLAUDE_CODE_OAUTH_TOKEN=...` (keep it out of any git repo; `secret_scan.py` blocks it). Without it, everything runs; notes just don't get AI descriptions and Thought cards aren't proposed homes.

## 6. Run it, then schedule it

`<cairn>` is the full path of the folder you cloned.

```bash
"<cairn>/.venv/bin/python" "<vault>/AI/Scripts/okf_daemon.py"
```

Then `crontab -e` (on Windows, which is untested, Task Scheduler):

```
0 */6 * * *  "<cairn>/.venv/bin/python" "<vault>/AI/Scripts/okf_daemon.py"
*/30 * * * * "<cairn>/.venv/bin/python" "<vault>/AI/Scripts/okf_file_thoughts.py"
0 * * * *    "<cairn>/.venv/bin/python" "<vault>/AI/Scripts/okf_sync_tidy.py"
0 3 1 * *    "<cairn>/.venv/bin/python" "<vault>/AI/Scripts/okf_wiki_lint.py"
```

Cron doesn't run while the computer sleeps, and it doesn't make up missed runs, so keep the hub awake or expect `now.md` and filing to wait for the next run. If a second computer could ever run these jobs on the same synced vault, set `jobs_machine` in `AI/okf.config.json` to the hub's name: the jobs then exit at once anywhere else.

`init` prints these with your paths filled in. Every script that changes notes takes `--dry-run`.

### Search for yourself (optional)

Agents don't need the index (they browse from `AGENTS.md`, `now.md` and working memory), but you and your scripts can search it:

```bash
python3 "<vault>/AI/Scripts/okf_search.py" "vendor risk"
```

For matches whose wording differs from the note, you can add local vector search (no API; about 60 MB of libraries and a 90 MB model you download once): see [vectors.md](vectors.md). Without it, search is keyword only.

## 7. Make it yours

1. `AI/Memory/profile_light.md`: who you are and how agents should talk to you.
2. `Wiki/2-Areas/Growth/Goals.md`: your goals (`### N. Name: why`) and targets.
3. `okf.config.json` → `scorecard.measures`: what the weekly card counts for each goal.
4. Where Things Go (`Wiki/Where Things Go.md` unless config `filing_map` says otherwise): where each kind of knowledge lives for you. To keep the map, or the generated `index.md` and `log.md` (`system_dir`), somewhere else, set those keys in `AI/okf.config.json` before running `init.py`.
5. `AGENTS.md`: add a rule each time an agent does something it shouldn't do again.

## Running the tests

```bash
python3 -m unittest discover -s tests -v
```

Every test runs in a throwaway vault and data folder with AI turned off, so it never touches yours. One of them is the fresh-setup check, which you can also run on its own (Python 3.10+): it follows this guide on an empty vault and runs every installed script.

```bash
python3 scripts/fresh_setup_check.py
```

## Optional: a growth game

`growth.game_dir` and `growth.camp_link` let the weekly card link to a game's camp screen, and the indexer writes a `Main Quests.md` note (goals and measures as properties) into that folder for the game to show. Cairn works the same without one.
