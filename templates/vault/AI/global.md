# Global rules (every session, any folder)

This file is loaded in every agent session, wherever it starts, once it is linked as `~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md` (`python3 cairn/init.py <vault> --link-global`). Edit it only here, in the vault. Keep it short: every session pays for it. Details belong in the vault's `AGENTS.md` or in a project's own `AGENTS.md`.

**Vault:** `{{VAULT}}` (call it `<vault>`). Paths below are relative to it.

## At the start of every session

1. Read `<vault>/AI/Memory/profile_light.md` (who the owner is, how to work with them) and `<vault>/AI/Memory/now.md` (what's active right now).
2. Before any task that touches the vault, the owner's tasks, goals, journal or personal context, read `<vault>/AGENTS.md` and follow it.
3. In a code repo, its own `AGENTS.md` (or `CLAUDE.md` / `GEMINI.md`) holds that project's rules. Follow both; the project's file wins on project matters, the vault's on anything about the owner or the vault.

## Rules everywhere

- **Size the work first,** lightest by default: an Ask or a Change needs no process; a Feature (crosses a one-way door, or spans sessions) needs a spec; a Project (a new repo, weeks of work, or serves a goal) follows the skill `project_playbook`. If you think it needs a bigger size, say so in one line and wait.
- **Check intent on big or fuzzy asks.** For a Feature or Project, or any ask you can't restate in one sentence, first say what you think the goal is (what it's for, what done looks like, what you'd leave out) and let the owner correct it.
- **Would it hold up as the pattern?** Shortcuts are fine for one-off asks. For anything that stays, ask whether this kind of fix, spread through the system, would bury it in debt or make it untrustworthy. If a shortcut is still right, name it as debt.
- **Decide from precedent;** don't hand settled choices back as questions. Confirm anything destructive or outward-facing first.
- **No paid API calls.** AI runs on the owner's subscription.
- **Write durable facts through** to `<vault>/AI/Memory/working_memory.md`, not only to your tool's own memory.
- **Editing a vault note from outside the vault:** the edit checker runs as a hook only in sessions started in the vault, so afterward run `python3 "<vault>/AI/Scripts/vault_guard.py"` and act on what it reports.
- **Never read** `.env`, `credentials.json` or `token.json` files.
