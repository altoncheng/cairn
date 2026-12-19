# Spec: Safe writes with many writers (queue 8)

- **Status:** Implemented (2026-12-18)
- **Date:** 2026-12-18
- **Serves:** Journey 5 (the system never damages a note) and invariant I1; also the owner's wish to run several agents at once on purpose
- **Door:** one-way (a new config key and new script behavior on the owner's live vault); every piece can be switched back by a revert

## Why

The first version of this item was one lock for the whole vault. The owner pointed out that several agents working at once is something he does on purpose, so a vault-wide lock is the wrong tool: work should go on side by side the way it does in git, with a write refused only when it would overwrite someone else's change. A lock still fits one narrow case, two copies of the *same* scheduled job (on 2026-12-17 a held-up permission prompt released several stacked `okf_sync_tidy.py` runs at once, and one failed with `FileNotFoundError` on a file the other had already moved). And because the vault syncs through iCloud, not git, a second machine sees edits only once iCloud delivers them, so neither a lock file in the vault nor a merge between machines can work; the reliable rule there is that one machine runs the scheduled jobs.

## What

Three pieces. No script ever waits on or blocks an agent.

**1. A job never runs twice at once on one machine.** Each scheduled job (`okf_daemon.py`, `okf_file_thoughts.py`, `okf_sync_tidy.py`, `okf_wiki_lint.py`, `okf_vectors.py`) takes an exclusive, non-blocking OS lock on `<data dir>/locks/<job>.lock` before doing anything. If another copy holds it, the new copy prints one line (`<job>: already running, exiting`) and exits 0. The OS releases the lock when the process ends, even on a crash, so there is no stale lock to clean up. The lock lives in the data folder, which is per machine and never synced; different jobs don't block each other, and agents never touch it.

**2. Scheduled jobs run on one named machine.** New config key `jobs_machine` (default `""`: any machine, so a one-machine setup sees no change). When it is set and doesn't match this machine's name, each job prints one line naming both machines and exits 0 before touching the vault. This machine's name is `OKF_MACHINE` if set, otherwise the host name without `.local`; the match ignores case. Hand edits and agents work on every machine as before.

**3. Every script write to a note someone may edit checks first.** Like a git push that is refused when the remote moved, a script writes a note only if it still holds exactly the text the script read; otherwise it writes nothing, says so, and the next run tries again from fresh text.

- `okf_common.write_if_unchanged` becomes atomic as well (temporary file, then rename), so a crash mid-write can't leave half a note.
- `bases_cards.Card` remembers the text it was read from; `Card.save()` writes only if the file still holds it and returns `False` otherwise. This closes the real gap: `okf_file_thoughts.py` reads cards, waits up to 90 seconds for the AI, then saves, which could overwrite a card the owner edited meanwhile.
- `okf_file_thoughts.py` filing: appends to the wiki page with `write_if_unchanged`; if the entry's lines are already under the target heading (an earlier run filed it and then lost the race to save the card), it doesn't add them again and only archives the card.
- `okf_budget.py` (the budget note's measured section) and `okf_scorecard.py` (the weekly card template) write with `write_if_unchanged`.
- Files only scripts write (`now.md`, `index.md`, `log.md`, `wiki_health.md`, state files in the data folder) keep plain writes: nobody edits them by hand (design §3.3).

## Contracts and invariants

- New config key `jobs_machine` (design §4.1) and environment variable `OKF_MACHINE`.
- New messages on standard output: `<job>: already running, exiting` and `<job>: scheduled jobs run on <name>; this is <name>, exiting`. Both exit 0, so cron sends no failure mail.
- I1 (no silent damage) gets stronger: scripts never overwrite a concurrent edit. I10 (visible health): a machine that skips its jobs writes nothing, so the health line's time stamp in `log.md` shows how long since the named machine last ran.
- I12: `fcntl` on macOS and Linux, `msvcrt` on Windows; standard library only.

## Non-goals

- Locking out agents or hand edits. Two agents editing the same note at the same moment is caught afterwards by the edit checker, as today.
- Merging concurrent edits. A refused write is retried next run from fresh text, not merged.
- Coordinating machines through iCloud (no lock or heartbeat files in the vault).
- The owner's own non-Cairn cron tools (`kanban_to_journal.py`, `archive_journal.py`).

## Acceptance criteria

- [x] WHEN a job starts while another copy of the same job holds its lock THE SYSTEM SHALL print `already running`, exit 0 and write nothing.
- [x] WHEN two different jobs run at once THE SYSTEM SHALL let both run.
- [x] WHEN the job that held the lock has ended (even killed) THE SYSTEM SHALL let the next run take it.
- [x] WHEN `jobs_machine` is empty THE SYSTEM SHALL run on any machine.
- [x] WHEN `jobs_machine` names another machine THE SYSTEM SHALL print both names, exit 0 and write nothing.
- [x] WHEN `jobs_machine` matches this machine (ignoring case and `.local`, or via `OKF_MACHINE`) THE SYSTEM SHALL run.
- [x] WHEN a card changes on disk after the filing script read it THE SYSTEM SHALL NOT overwrite it, and SHALL report it for the next run.
- [x] WHEN a wiki page changes between the filing script's read and write THE SYSTEM SHALL NOT write it and SHALL leave the card on Approve.
- [x] WHEN the entry is already under the target heading THE SYSTEM SHALL NOT add it twice and SHALL archive the card.
- [x] WHEN the budget note or the weekly card template is edited between read and write THE SYSTEM SHALL leave the edit in place.
- [x] `write_if_unchanged` SHALL replace the file atomically (no partial file if the write fails).

## Test mapping

| Criterion | Test |
|---|---|
| already running; different jobs; released after exit | `tests/test_one_writer.py::JobLock` |
| `jobs_machine` empty, other, matching | `tests/test_one_writer.py::JobsMachine` |
| card changed; page changed; already filed | `tests/test_one_writer.py::FilingRaces` |
| budget note and card template | `tests/test_one_writer.py::CheckedWrites` |
| atomic write | `tests/test_one_writer.py::AtomicWrite` |

## Open questions

- None. Leave `jobs_machine` empty in the owner's vault for now: only this Mac runs the jobs, and naming it would silently stop the jobs if the host name ever changes. Set it the day a second machine schedules them.

## Results

- Built test-first: `tests/test_one_writer.py` (15 tests) failed before the code, then passed; the full suite (252 tests) passes.
- `okf_common`: `job_start`, `machine_name`, `machine_matches`, `atomic_write`; `write_if_unchanged` now atomic. `bases_cards.atomic_write` calls the shared one instead of keeping a copy.
- `Card.save()` returns `False` instead of overwriting; the filing flow reports `skip (… changed while …, will retry)` and, for an entry already on the page, `already filed`.
- Not verified: Windows (`msvcrt` path, queue 7); two machines (only this Mac schedules jobs).
- Found while testing: `okf_wiki_lint.py` crashed when its report's folder was missing (against I5); it now creates the folder.

