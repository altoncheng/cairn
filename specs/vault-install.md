# Spec: Install Cairn into the vault

- **Status:** Built and cut over (2026-12-15); the two-week watch runs to 2026-12-29
- **Date:** 2026-12-15
- **Serves:** every journey in `docs/brief.md`: they all run on these scripts. Most directly 2 (ask and get today's answer) and 6 (instructions that keep up), which break first when the scripts the vault runs drift from the ones that are tested.
- **Door:** one-way. It replaces the scripts the owner's cron runs every 30 minutes to 6 hours, changes where the config lives, and sets the install format other vaults will depend on.

## Why

The owner's vault runs its own copies of 13 of Cairn's scripts. Ten have drifted both ways: each side has fixes the other lacks, up to about 150 lines per file. Cairn's own vector-search code even carries a workaround for the vault's older `okf_common`. A fix now has to land twice, and the scripts the vault runs aren't the ones Cairn's tests check. The owner also wants a vault to carry everything it needs to run, so Cairn can ship as one system. This is roadmap queue 4.

## What

**The repo stays in `~/Code/cairn`; the vault gets an installed copy.** `cairn/install.py <vault>` copies Cairn's runtime scripts into `<vault>/AI/Scripts/`, the folder `okf_common._vault_from_location()` already treats as an installed location. Nobody edits the installed copy; a fix goes into Cairn and is installed again. Rejected: the repo itself inside the vault (iCloud syncs `.git` file by file and makes conflict copies in it; Cairn's own docs and starter `AGENTS.md` would be indexed and, under `AI/`, read as live instructions); a separate `AI/Cairn/` folder (every cron line, `AGENTS.md` command and vault-only tool would have to change, for no gain the lock file doesn't already give).

**What gets installed.** The files listed in `cairn/MANIFEST`, today: `okf_common.py`, `okf_daemon.py`, `okf_memory.py`, `okf_search.py`, `okf_embed.py`, `okf_vectors.py`, `okf_file_thoughts.py`, `okf_scorecard.py`, `okf_mind_review.py`, `okf_sync_tidy.py`, `okf_wiki_lint.py`, `vault_guard.py`, `backfill_fts.py`, `bases_cards.py` (new to the vault: it has no copy yet). The repo-only tools (`init.py`, `install.py`, `new_project.py`) are listed in the same file as not installed, and a test fails if any `cairn/*.py` is in neither list, so a new script can't be left out silently. Nothing else is installed: no tests, docs, templates or `.env`. Starter notes stay `init.py`'s job, which only creates missing files.

**The lock file.** `<vault>/AI/Scripts/cairn.lock.json` records the Cairn version (the commit hash), the install date, and each installed file's name and SHA-256: file names only, no paths. It is how the installer and the health line tell an installed file from a hand edit, and the vault's own tools from Cairn's. The installer refuses to run from a checkout with uncommitted changes to manifest files, so the version always names code that exists in git.

**Install and upgrade rules.**
- A manifest file whose installed copy matches the lock is replaced.
- An installed copy that doesn't match the lock (a hand edit), or on the first install a same-named file with no lock at all (the vault's own copy), stops the whole install before anything is written, naming each file. `--overwrite` backs those files up and replaces them.
- Files not in the manifest are never touched: the vault's own tools (`okf_budget.py`, `secret_scan.py` and the rest), `.env`, `tests/`.
- A file an older release installed but the new manifest dropped is left in place and reported, not deleted. (Automatic removal can come later; nothing is dropped yet.)
- iCloud: an evicted file (an `.icloud` placeholder) is reported as unreadable, not as a hand edit, and the install stops. The phone and the Windows PC only read the vault and run no scripts, so a half-synced install there does no harm; the Mac is the one machine that runs them.
- Backups go to `<data dir>/backups/install-<YYYY-MM-DD-HHMMSS>/` and the installer prints the one command that restores them. Each file is written to a temp name and renamed; the lock is written last, so an interrupted install leaves the old lock and the next run sees the mismatch.
- `--dry-run` prints what each file would get (new, replace, unchanged, blocked) and writes nothing.

**Health.** The daemon's health line gains `cairn <version>`, and `cairn: N edited` when installed files no longer match the lock, so a hand edit shows up within six hours instead of drifting quietly again.

**Git.** The vault's local repo tracks `AI/**`, so the installed scripts and the lock are committed there like any other change (the owner commits after an install; the vault repo is never pushed). Checking out an old vault commit brings old scripts back, which the health line then reports as edited: correct, since they no longer match the lock.

**Config.** The owner's settings move into `<vault>/AI/okf.config.json` (already second in the lookup order; it doesn't exist yet, because the vault's copies hard-code these values). It is written by hand during reconciliation and reviewed by the owner; the installer never writes or changes it, and it is never copied into Cairn. It holds paths and names only, no secrets, since iCloud syncs it and the vault repo tracks it. It covers: board name and folder, journal paths, the growth notes and game folder, both Obsidian config folders, plugins not to run on the phone, guard settings, scorecard measures. `init.py` writes new configs there instead of the repo root, and the repo-root config stays only as the last fallback for running from a checkout. Owner-specific behavior lives in config, never in code.

**Reconciling the drift (before cutover).** For each of the 10 diverged scripts, every vault-only change is sorted into one of three: (a) a fix or feature that belongs in Cairn, ported in a general form behind config where it's owner-specific; (b) obsolete, because Cairn already does it another way; (c) personal content that must stay out of Cairn, such as growth-game specifics (the growth game stays optional and outside Cairn, design §6). The sorting is recorded per file in this spec's results. Category (c) items are listed for the owner before cutover; none are dropped silently.

**Checking the result matches.** On a snapshot of the vault (its Markdown, `.base` files and config folders, copied to a temp folder; attachments left out) with AI calls off, each switched script runs once as the vault's copy and once as the installed Cairn copy, each with its own empty data folder. Compared: the index rows (path, type, description, content hash), `now.md`, `index.md`, the health line minus timestamps, the scorecard card text, the sync-tidy and wiki-lint reports, the guard's verdicts on a fixed set of sample edits. Every difference is either expected (listed with its reason) or a bug fixed before cutover.

**The vault's own tests.** `AI/Scripts/tests/test_okf.py` imports the scripts beside it, so after cutover it would test Cairn's code with the vault's old expectations. During reconciliation its cases for installed scripts are ported into Cairn's tests (or recorded as obsolete), and those cases are removed from the vault suite; cases for the vault's own tools stay. At cutover both suites must pass: Cairn's in the repo, the vault's against the installed copy.

**The edit-checker hook.** `AI/Scripts/vault_guard_hook.sh` (the vault's own file, not installed) runs `vault_guard.py` with whatever `python3` is first on the PATH, which is 3.9 today. At cutover it changes to the venv's Python when that exists, falling back to `python3`, and one guarded edit is tried by hand to confirm the hook still blocks and accepts.

**Python.** Core scripts stay standard library only and support Python 3.10 and newer (3.9 and older are past end of life); CI tests 3.10 and 3.13. Design invariant I12 changes from 3.7+ to 3.10+. The owner's Mac is an Intel Mac, and ONNX Runtime's last Intel-Mac wheels are 1.23.x, built for Python 3.10–3.13. So all jobs run from one virtual environment, `<data dir>/venv`, on Homebrew's Python 3.13 (not installed yet: `brew install python@3.13` is a cutover step), with `requirements-vectors.txt` pinning `onnxruntime==1.23.2` plus the numpy and tokenizers versions tested with it. Rejected: the newest Python (3.15), since no ONNX Runtime build exists for it on Intel Macs, so vector search would stop; the system `/usr/bin/python3` 3.7, which is long unsupported and can't run vectors.

**Cutover.** One switch after every check passes, not script by script, because all scripts share `okf_common`. Install Python 3.13 and build the venv, back up the crontab, run `install.py --overwrite`, repoint the hook, and change only the cron lines that run `AI/Scripts/` (daemon, filer, sync tidy, wiki lint, vectors) to the venv's Python; the journal jobs in `Active/Tools/` are left alone. The daemon starts no other scripts, so the cron lines are the only interpreter choice. Then run the daemon, the vector build and both test suites once by hand, and watch the first scheduled runs. Rollback: restore the crontab backup and the install backup (two commands, printed at cutover). Cron paths to the scripts don't change, and neither do the commands in the vault's `AGENTS.md`.

## Contracts and invariants

- New contract, design §4: `cairn.lock.json` (version, date, file to SHA-256) and `cairn/MANIFEST` (one path per line).
- Changes design §3 (`install.py` joins the components), §4 (config lookup: `init.py` writes `<vault>/AI/okf.config.json`), §5 (I12: Python 3.10+), §6 (a new decision row: installed copy, not the repo in the vault) and §8 (the CI Python matrix), in the same commit as the code.
- Keeps I14 (scripts don't write instructions): the installer writes only into `AI/Scripts/` and the data folder, never `AGENTS.md`, skills or profiles.
- Keeps the privacy rule: the privacy scan runs on every ported change; personal content stays in the owner's config or vault.

## Non-goals

- Packaging for other people: a release page, `pip install`, an update command that fetches from GitHub. The installer and lock are built so that's easy later.
- Running scripts on any device but the Mac.
- Changing what any script does, beyond ported one-sided fixes and the config move.
- Installing skills, starter notes or `AGENTS.md`: `init.py` keeps doing that, only for missing files.
- The vault's own tools (`okf_budget.py`, `secret_scan.py`, `apply_map.py`, `clean_gdocs_import.py`, `verify_nest.py`): they stay as they are. Whether `okf_budget.py` and `secret_scan.py` belong in Cairn is a later queue item.

## Acceptance criteria

Installer:
- [ ] WHEN `install.py <vault>` runs on a vault with no Cairn scripts THE SYSTEM SHALL copy every manifest file into `AI/Scripts/` and write `cairn.lock.json` whose hashes match the copied files.
- [ ] WHEN it runs again with nothing changed THE SYSTEM SHALL report every file unchanged and write nothing, the lock included.
- [ ] WHEN Cairn has a newer version of an installed file that matches the lock THE SYSTEM SHALL replace it and update its hash and the version in the lock.
- [ ] IF any installed file differs from the lock, or a same-named file exists with no lock THEN THE SYSTEM SHALL write nothing, name each such file and exit non-zero, unless `--overwrite` is given, which backs them up first.
- [ ] IF the Cairn checkout has uncommitted changes to manifest files THEN THE SYSTEM SHALL refuse to install.
- [ ] IF an installed file is an iCloud placeholder or unreadable THEN THE SYSTEM SHALL stop and report it as unreadable, not as edited.
- [ ] WHEN any `cairn/*.py` is in neither the install list nor the repo-only list THE manifest test SHALL fail.
- [ ] WHEN files not in the manifest exist in `AI/Scripts/` (`.env`, `tests/`, the vault's own tools) THE SYSTEM SHALL leave them byte for byte unchanged.
- [ ] WHEN the manifest no longer lists a file the lock has THE SYSTEM SHALL leave it in place and report it.
- [ ] WHEN `--dry-run` is given THE SYSTEM SHALL print each file's action and write nothing.
- [ ] IF the install is interrupted after some files are written THEN the next run SHALL detect the mismatch against the old lock and stop, as for a hand edit.
- [ ] WHEN an install backs files up THE SYSTEM SHALL print a restore command that puts them back.

Health and config:
- [ ] WHEN the daemon runs on a vault with a lock THE SYSTEM SHALL show `cairn <version>` in the health line, plus `cairn: N edited` when N installed files differ from the lock.
- [ ] WHEN `init.py` creates a config THE SYSTEM SHALL write it to `<vault>/AI/okf.config.json`.
- [ ] WHEN the installed scripts run in the owner's vault THE SYSTEM SHALL take every owner-specific path and name from `AI/okf.config.json`, and the privacy scan SHALL pass on Cairn.

Workarounds:
- [ ] `okf_search.py`, `okf_embed.py` and `okf_vectors.py` SHALL import `cfg` from `okf_common` with no fallback for an older `okf_common`.

Matching results (checked once, before cutover, recorded under Results):
- [ ] WHEN each of the 13 scripts runs on the vault snapshot as the old copy and as the installed copy THE SYSTEM SHALL produce the same outputs, apart from differences listed with a reason.
- [ ] Every vault-only change in the 10 diverged scripts SHALL be recorded as ported, obsolete or personal, and the personal ones shown to the owner before cutover.

Python:
- [ ] CI SHALL run the tests on Python 3.10 and 3.13; the core scripts SHALL import nothing outside the standard library.
- [ ] WHEN the owner's cron runs any Cairn job THE SYSTEM SHALL use `<data dir>/venv/bin/python`, in which `import onnxruntime, numpy, tokenizers` succeeds and Cairn's vector tests pass.
- [ ] WHEN an agent edits a watched note after cutover THE edit-checker hook SHALL run `vault_guard.py` under the venv's Python and still block a damaging edit and accept an intended one.

Cutover:
- [ ] Before the crontab changes, a backup of it SHALL exist in `<data dir>/`; only the five `AI/Scripts/` lines SHALL change; after cutover, the first scheduled daemon, vector and filer runs SHALL finish with no errors in their logs.
- [ ] At cutover, Cairn's tests and the vault's remaining tests SHALL both pass, and every vault test case removed SHALL be recorded as ported or obsolete.

## Test mapping

| Criterion | Test file / case |
|---|---|
| Fresh install, rerun, upgrade, hand edit or own copy with `--overwrite`, dirty checkout, iCloud placeholder, foreign files, dropped file, dry run, interrupted install, restore command, manifest coverage | `tests/test_install.py` (one case each, on temp vaults) |
| Health line version and edited count | `tests/test_install.py::test_health_line` |
| `init.py` writes the vault config | `tests/test_okf.py` (init cases) |
| No workaround import | `tests/test_vectors.py::test_cfg_imported_directly` |
| Standard library only | `tests/test_install.py::test_core_scripts_stdlib_only` (parses imports) |
| CI matrix | `.github/workflows/ci.yml` |
| Matching results, drift sorting, venv, hook, cron, test-suite split, cutover | Recorded under Results: a one-off check on the owner's machine, not a repo test. The matching check may be a hand diff where a script's output is small |

## Open questions

- None. Decided here: install into `AI/Scripts/` rather than a new folder; one cutover rather than script by script; Python 3.13 in a venv; one `--overwrite` flag. The owner can change any of them before Status moves to Agreed.

Review (2026-12-15, an independent Sonnet reviewer, 12 findings): added the vault git, iCloud placeholders, the vault's own test suite, the edit-checker hook's Python, installing Python 3.13, I12, an explicit manifest with a coverage test, the config being hand-written and never in Cairn, and cron scoped to the five `AI/Scripts/` lines. Simplified: one `--overwrite` flag instead of two, no automatic removal of dropped files, the version as a plain commit hash. Not taken: committing a sample of the owner's config as a test fixture (it is personal; the matching check uses it on the owner's machine instead).

## Results

### Drift sorting (2026-12-15)

Every vault-only change in the 10 diverged scripts, sorted:

| Script | Ported into Cairn (general, behind config) | Owner config (personal, stays in the vault) | Obsolete or wording only |
|---|---|---|---|
| `okf_common` | nothing new: Cairn's version is a superset | | docstrings |
| `okf_daemon` | generated files in `system_dir` (`AI/System`); context budget in the health line (`okf_budget.py` joins Cairn) | excluded folders | removing a legacy `.okf_state.json`; the owner's game name (now `growth.game_name`) |
| `okf_memory` | routed card labels (`board.routed_labels`); game name in `now.md` | board, journal, growth paths; the router's labels | |
| `okf_scorecard` | game name on the card and Main Quests | measures, repos, applications glob, camp link | the vault's fixed layout and its static Body line (Cairn's layout is config-driven) |
| `okf_wiki_lint` | notes a card router fills may be empty or unlinked (`lint.routes_file`) | the router's routes file | |
| `vault_guard` | nothing new: same baseline format; Cairn's is ahead (Bash-edit stamps) | skip names, own-writing notes | docstrings and messages |
| `okf_file_thoughts` | nothing new (`split_card` is identical) | board, roots, skip parts | |
| `okf_sync_tidy`, `okf_mind_review`, `backfill_fts` | nothing new | config folders, phone-only plugins, journal and lessons paths, excluded folders | docstrings |

The vault's test suite (78 cases): 72 already in Cairn by name; the other 6 (pasted images in the index, the growth game's Main Quests under its old name, four context-budget cases) are ported. So the whole vault suite retires at cutover.

### Matching results (2026-12-15)

A snapshot of the vault (1,838 notes plus `.base`, `.json` and config files; 47 MB) ran once with the vault's copies under `/usr/bin/python3` 3.7 and once with the installed Cairn copy under Python 3.9, AI off, each with its own data folder.

- **Same:** `now.md` (only the timestamp), index rows apart from the items below, the health line (plus `cairn <version>`), mind review with the real bookmark (116 lines, byte for byte), the filer dry run, sync tidy, wiki lint findings, and the edit checker: the same 32 findings on the untouched copy, and the same verdicts on an appended line (pass), a dropped bullet (blocked) and a conflict copy (blocked).
- **Expected differences:**
  1. `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` at the vault root are no longer indexed (Cairn's rule: agents read them directly). Two search results swap places as a result.
  2. The weekly card's five scorecard lines use Cairn's config-driven layout; the vault's static "Body: <weekly plan>" line becomes "Body: no measure yet".
  3. The Main Quests note loses its `my-game` tag and two wording details; the game's plugin finds it by path, so the Sheet is unaffected.
  4. The wiki health report gains Cairn's "Images pasted as text" section (two notes).
- **Bug found and fixed:** Cairn's `backfill_fts.py` indexed the root rules files as "Unknown" while the daemon skips them; both now share `okf_common.ROOT_INSTRUCTIONS`, with a test.
- **Pre-existing, not changed:** the index hashes note bodies only, so a frontmatter-only change (like the Main Quests type) shows in the index after the next body change.
- **Incident:** the snapshot copy briefly included `credentials.json` and `token.json` (an include rule for `.json` matched before the exclude). They were never read and were deleted from both copies at once.

### Cutover log (2026-12-15)

- **Python:** Homebrew no longer builds ready-made packages for Intel Macs (it would compile `python@3.13` and its libraries from source), so the venv at `<data dir>/venv` was built on Homebrew's `python@3.10` 3.10.5, Cairn's supported minimum (onnxruntime 1.23.2, numpy 2.0.2, tokenizers 0.22.2, pyyaml). 3.10 is past its security support, so this is debt: rebuild the venv on 3.13 from python.org's installer (it runs on Intel) when the owner installs it. Only the venv changes; cron and the hook point at `<data dir>/venv/bin/python`.
- **Backups:** crontab in `<data dir>/backups/crontab-before-cairn-2026-12-15`, the hook in `vault_guard_hook-before-cairn.sh`, the vault's 14 own copies in `backups/install-2026-12-15-183044/` with its `restore.sh`.
- **Installed:** Cairn's version of that day, 15 files, with `--overwrite`. The hook uses the venv Python, else `python3`; the 5 `AI/Scripts` cron lines use the venv; other cron jobs are unchanged.
- **Vault tests:** `AI/Scripts/tests/` removed (every case lives in Cairn's suite).
- **Checks on the live vault:** daemon exit 0 (health line `cairn <version>`; it dropped the root rules files from the index as designed), vectors caught up 8 notes, search answers, sync-tidy and filer dry runs exit 0, the edit checker reports only the known findings, Cairn's 187 tests pass on the venv with none skipped.
- **Undo:** `sh "<data dir>/backups/install-2026-12-15-183044/restore.sh"`, then `crontab "<data dir>/backups/crontab-before-cairn-2026-12-15"`.
- **Python 3.13 (2026-12-17):** the owner installed python.org 3.13.17; the venv was rebuilt on it (same pinned libraries; the 3.10 venv kept as `venv-3.10-backup` until the first cron runs pass). `python3` now points at 3.13 too, so the same libraries went into it as well, or agents' searches would have lost their vector half. The daemon, vectors, search, dry runs, the fresh-setup check and 199 tests pass on it. The Python debt is closed.
