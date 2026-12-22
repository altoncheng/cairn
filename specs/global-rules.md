# Spec: A global instruction layer (queue 9)

- **Status:** Verified 2026-12-21 (open questions settled by the owner the same day; a fresh review by a second model found the import line didn't parse for paths with spaces or in Gemini, a link it couldn't read was treated as broken, and a moved vault went unflagged: all fixed with tests)
- **Date:** 2026-12-18
- **Serves:** Journey 2 (the agent finds what you know) and Journey 6 (instructions that keep up without bloating): the agent knows the owner and the vault from any folder, not only from inside the vault
- **Door:** one-way (it writes into the user's own tool settings, `~/.claude/` and `~/.gemini/`, outside the vault and outside Cairn)

## Why

An agent started in a code repo or the home folder never sees the vault's `AGENTS.md`, so it doesn't know who the owner is, what's active, or the rules every session should keep (size the work, check intent, never push). The owner fixed this by hand on 2026-12-12: one short file, `AI/global.md`, linked as `~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md`, which both tools load in every session. Since then every session, in any folder, starts by reading the profile and `now.md`. Nobody installing Cairn gets this today.

## What

**Three layers, one direction.** `docs/design.md` §3.3 describes them:

| Layer | File | Loaded | Holds |
|---|---|---|---|
| Global | `<vault>/AI/global.md`, linked as `~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md` | every session, any folder | where the vault is, what to read at the start, the few rules that hold everywhere |
| Vault | `<vault>/AGENTS.md` | sessions in the vault, and any task that touches the vault | the boot sequence, where knowledge lives, the vault's hard rules |
| Repo | a repo's `AGENTS.md` (plus `.cairn/rules.md` in Cairn projects) | sessions in that repo | that project's rules |

Each layer points down to the next and doesn't repeat it. Where they conflict on a project matter, the repo wins; on anything about the owner or the vault, the vault wins. The global file stays short (it is paid for in every session, so it gets a row in the context budget note when the user keeps one).

**A starter `AI/global.md`** in `templates/vault/`, written like the owner's but with nothing personal in it:

- what the file is and that it's edited only in the vault;
- the vault's path, filled in by `init.py` (`{{VAULT}}`);
- at the start of every session: read `AI/Memory/profile_light.md` and `AI/Memory/now.md`; before any task that touches the vault, read its `AGENTS.md`; in a code repo, follow that repo's `AGENTS.md` too, which wins on project matters;
- rules everywhere: size the work (Ask, Change, Feature, Project); check intent on big or fuzzy asks; "would it hold up as the pattern?"; decide from precedent and confirm destructive or outward-facing actions; no paid API calls; write durable facts to working memory; after editing a vault note from outside the vault, run `vault_guard.py`; never read `.env`, `credentials.json` or `token.json`.

`init.py` copies it like any other starter file: only if missing (I11).

**Linking is offered, never forced.** `init.py` never touches the home folder on a normal run; it prints one extra next step:

```
python3 cairn/init.py <vault> --link-global
```

`--link-global` (also with `--dry-run`) does, for each of `~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md`:

| What's there | What it does |
|---|---|
| nothing | creates the folder if needed and a symlink to `<vault>/AI/global.md` |
| already a link to this vault's `global.md` | nothing ("already linked") |
| a broken link (the target is gone, e.g. the vault moved) | replaces it with a link to this vault's file; nothing is lost |
| a real file, a folder, or a link to some other file (including one it can't read) | leaves it alone and prints what to add: for Claude Code an `@` import with spaces escaped as `\ ` (its parser ends a path at a space or backslash, and at `#`, where the import is left out), and for both tools a sentence telling the agent to read the file (Gemini CLI resolves imports only inside its project root, so an import there can't reach the vault) |

It never deletes or overwrites a real file. A broken link is one whose target is gone (`FileNotFoundError`), not one it can't read; the message names where the old link pointed. It prints one line per target saying what it did; a target that fails (say, a file where `~/.gemini` should be a folder) is reported and the other still linked, with exit 1. If `global.md`'s **Vault:** line names another place (the vault moved), it says so. Unknown flags are refused, so a typo can't turn a dry run into a real one. The two targets are one constant, so another tool (for example Codex's `~/.codex/AGENTS.md`) is a one-line change later.

**The vault's rules name all three layers.** The starter `AGENTS.md`'s instruction-source rule currently says instructions come only from the vault's `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and `AI/`. It changes to include the global file and the `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` of the code repo the session is working in (the owner's own vault already says this). Everything in `Wiki/` and `Active/` stays data.

## Contracts and invariants

- New command-line flag, design §4.6: `init.py <vault> --link-global [--dry-run]`.
- New starter file `AI/global.md`, with placeholder `{{VAULT}}` (filled with the vault's absolute path).
- I11 (never overwrite on init) extends to the home folder: only missing or broken links are written.
- I14 already lists `AI/global.md` as an instruction file no script edits; unchanged.
- I13: the starter `global.md` passes the privacy scan like everything else.
- I12: standard library only; paths joined per OS.

## Non-goals

- Changing the owner's own `AI/global.md` or links: they exist and work.
- Windows. Symlinks there need Developer Mode or admin rights; `--link-global` on Windows prints the manual steps instead of linking. The real run-through is queue 7.
- Writing to either tool's settings files (`~/.claude/settings.json` and the like). See the open question on read access.
- Project rules: they stay in each repo's `.cairn/rules.md`, not in the global file.
- Tools other than Claude Code and Gemini CLI.

## Acceptance criteria

- [x] WHEN `init.py` runs on a new vault THE SYSTEM SHALL create `AI/global.md` with the vault's absolute path filled in and no `{{` left, and SHALL NOT touch the home folder.
- [x] WHEN `init.py` runs without `--link-global` THE SYSTEM SHALL print the `--link-global` command as a next step.
- [x] WHEN `--link-global` runs and a target is missing THE SYSTEM SHALL create its folder and a symlink to `<vault>/AI/global.md`.
- [x] WHEN `--link-global` runs and a target already links to this vault's `global.md` THE SYSTEM SHALL leave it and report "already linked".
- [x] WHEN a target is a broken symlink THE SYSTEM SHALL replace it with a link to this vault's file.
- [x] IF a target is a real file or a link to another existing file THEN THE SYSTEM SHALL leave it byte-for-byte unchanged and print what to add (an escaped `@` import for Claude Code, a read-this sentence for both).
- [x] IF a link's target can't be read (as opposed to gone) THEN THE SYSTEM SHALL keep it.
- [x] IF one target fails THEN THE SYSTEM SHALL still link the other and exit 1.
- [x] WHEN `global.md` names a different vault path THE SYSTEM SHALL say so.
- [x] IF an unknown flag is given THEN `init.py` SHALL refuse it and write nothing.
- [x] WHEN `--link-global --dry-run` runs THE SYSTEM SHALL report what it would do and write nothing.
- [x] IF the vault has no `AI/global.md` THEN `--link-global` SHALL stop with a message and link nothing (no link to a missing file).
- [x] WHEN `--link-global` runs on Windows THE SYSTEM SHALL print manual steps and link nothing.
- [x] THE starter `global.md` SHALL point at `profile_light.md`, `now.md` and the vault's `AGENTS.md`, and stay under 800 tokens.
- [x] THE starter `AGENTS.md` instruction-source rule SHALL name the global file and the working repo's `AGENTS.md` / `CLAUDE.md` / `GEMINI.md`.
- [x] WHEN the fresh-setup check runs THE SYSTEM SHALL run `--link-global` against a temporary home folder and find both links.

## Test mapping

| Criterion | Test |
|---|---|
| new vault gets `global.md`, home untouched; next step printed | `tests/test_global_rules.py::Starter` |
| missing, already linked, broken link, real file, other link, dry run, no `global.md`, Windows | `tests/test_global_rules.py::LinkGlobal` (a temporary home folder passed in, never the real one) |
| starter content and size; `AGENTS.md` rule | `tests/test_global_rules.py::Content` |
| fresh setup | `scripts/fresh_setup_check.py` step `link_global`, run by `tests/test_fresh_setup.py` |

## Decisions (the former open questions, settled 2026-12-21)

- **Read access from any folder.** Claude Code asks before reading files outside the folder a session started in. `--link-global` prints the `additionalDirectories` snippet for `~/.claude/settings.json` (with the vault path) and never writes it: that file holds the user's own permissions, and a bad merge there is worse than one prompt.
- **A deleted `global.md` stays deleted.** It is not in the indexer's restore list: someone who deleted it may not want a global layer. `--link-global`'s stop message says how to get the starter back (`init.py <vault>`).
