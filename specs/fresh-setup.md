# Spec: Fresh-setup check (queue 2, CI part)

- **Status:** Implemented (2026-12-15); CI unverified until the owner pushes
- **Date:** 2026-12-15
- **Serves:** the brief's second assumption (someone new can set it up) and every journey, now that the owner's vault runs what Cairn installs
- **Door:** two-way (a test and a CI change; nothing a user relies on changes)

## Why

The unit tests run each script from the repo against a hand-made sandbox. Nothing runs the path a new user, or the owner's next install, takes: `init.py` on an empty folder, `install.py`, then every installed script from `<vault>/AI/Scripts/`. A break there (a manifest file missing, a script that only works from the checkout, a starter note a script chokes on) would reach the owner's live vault on the next install.

## What

`scripts/fresh_setup_check.py` builds a throwaway vault and data folder and follows `docs/setup.md` step by step, with AI off, running the installed copies the way cron does (no `OKF_VAULT_PATH`, no `OKF_CONFIG`: they must find the vault from where they sit):

1. `init.py <vault>`, then `install.py <vault>`, then `install.py` again (nothing to change).
2. `vault_guard.py --init`, then `okf_daemon.py` twice.
3. `okf_file_thoughts.py`, `okf_sync_tidy.py`, `okf_wiki_lint.py`, `okf_mind_review.py --status`, `okf_search.py "<word from a starter note>"`.
4. `git init` the vault, `secret_scan.py --install-hook`, commit everything (the hook must pass on a fresh vault), and `vault_guard.py` strict check.

Each step must exit 0 with no traceback. It prints one line per step and a summary, and exits 1 on the first failure with that step's output. A unit test runs it, so the CI matrix (Ubuntu and macOS, Python 3.10 and 3.13) runs it on every push.

`docs/setup.md` changes to describe the installed path only, matching what `init.py` prints (the cron lines, the `.env` location and the guard's first baseline still pointed at the checkout).

Also in this change (queue 3): pin CI actions to commit SHAs (the newest release of the majors in use: `actions/checkout` v4.4.0, `actions/setup-python` v5.6.0) and add Dependabot for GitHub Actions, weekly. Major upgrades (v7 of both exist) come as Dependabot pull requests the owner reviews.

## Contracts and invariants

Uses only documented commands and flags (design §4.6). I12: the check itself is standard library only; the daemon needs PyYAML, which CI already installs. Nothing is written outside the temp folder.

## Non-goals

- The timed run-through by someone new (queue 2's other half; Milestone 3).
- Obsidian, the Kanban plugin, cron itself, the vector libraries (optional), AI descriptions.
- Windows (queue 7).

## Acceptance criteria

- [ ] WHEN the check runs on a clean checkout THE SYSTEM SHALL complete every step above and exit 0.
- [ ] WHEN a script runs from `<vault>/AI/Scripts/` without `OKF_VAULT_PATH` THE SYSTEM SHALL find the vault and the data folder given by `OKF_DATA_DIR`.
- [ ] WHEN the daemon has run THE SYSTEM SHALL have written `AI/Memory/now.md`, `AI/System/index.md` and a `log.md` health line that includes `cairn <version>`, and the index database SHALL hold the starter notes.
- [ ] WHEN `install.py` runs a second time THE SYSTEM SHALL change no file.
- [ ] WHEN the fresh vault is committed THE SYSTEM SHALL pass its own secret-scan hook.
- [ ] IF any step fails THEN THE SYSTEM SHALL exit 1 and print that step's name and output.
- [ ] CI SHALL reference every action by a full commit SHA, and Dependabot SHALL watch them.

## Test mapping

| Criterion | Test |
|---|---|
| all steps pass; finds the vault; daemon outputs; second install; hook | `tests/test_fresh_setup.py::FreshSetup.test_fresh_vault_setup_runs_end_to_end` |
| a failing step is reported | `tests/test_fresh_setup.py::FreshSetup.test_a_failing_step_stops_the_check` |
| pinned actions | `tests/test_fresh_setup.py::PinnedActions` |

## Open questions

- None.

## Results

Built 2026-12-15. Locally (macOS, Python 3.10.5): all 13 steps pass in about 6 seconds; the full suite is 197 tests, OK.

- **Found on the first run:** with the Mac's `python3` at 3.9, the new pre-commit hook refused to run the scan, as designed (it fails closed below 3.10). The check now runs only on 3.10+ and puts its own Python first on the `PATH`, as `setup-python` does in CI. Lesson for users: the hook and cron need a `python3` of 3.10+ (or the venv in the data folder).
- **Docs fixed:** `docs/setup.md` still described running from the checkout (cron lines, the guard's commands, the Claude Code hook, `.env` in `cairn/`); it now describes the installed copy, matching what `init.py` prints.
- **Pinned:** `actions/checkout` v4.4.0 (`11d5960`), `actions/setup-python` v5.6.0 (`a26af69`); Dependabot weekly. Both have a v7; Dependabot will offer it.
- **Found 2026-12-17:** the check failed whenever scripts had uncommitted changes, because `install.py` rightly refuses an unclean checkout, and tests must pass before a commit. `install.py --dev` now installs uncommitted work and records it as `<commit>+dev`; the check uses it. A normal install still refuses.
- **Not verified:** the CI run itself (GitHub runs it on the owner's next push).
