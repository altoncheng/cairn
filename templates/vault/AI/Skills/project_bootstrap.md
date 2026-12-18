---
type: Skill
description: Start a project (software, or work like an animation or a business plan) from Cairn's project template, with one pointer note in the vault; or bring an existing repo under Cairn.
---
# Project bootstrap

**Use when:** the owner starts a new project of any kind (an app, a script, a game, an animation, a business plan), asks where its files should live, or wants an existing repo to follow Cairn's project rules.

## The system

- **Projects never live in the vault.** Software goes in config `projects_dir` (default `~/Code`); work projects in `work_dir` (default `~/Projects`). Neither may be a synced folder.
- **The vault gets one pointer note per project** at `Wiki/1-Projects/<Name>/<Name>.md`: the why, decisions and a status log, plus `kind`, `status` (active, paused, done) and `next` in its frontmatter. `now.md` lists active projects from these notes; the weekly review flags quiet ones.
- **Shared rules live in the project's `.cairn/` folder,** managed by Cairn. The project's own `AGENTS.md` holds what's particular to it.

## Steps

1. Pick the kind and, for software, the stack: `python3 <cairn>/cairn/new_project.py "Name" "one line" --stack python|web|swift|none` or `... --kind work`. It copies the template, makes the first commit (CI passes on it), installs the secret-scan hook and writes the pointer note. If the vault runs the edit checker, accept the new note as it says.
2. **First task: the strategy.** With the owner, fill in `docs/brief.md` (why) and `docs/strategy.md` (how it runs: the question this round answers, the fastest test, the loop, the promotion gate). Then follow skill `project_playbook`.
3. Fill in `AGENTS.md`: what it is, the stack or tools, conventions.
4. Build fast in the scratch zone (`experiments/` or `drafts/`); move things into the product (`src/` or `deliverables/`) only through a spec and checks, and name any shortcut you keep in `docs/strategy.md` § Debt.
5. Project-specific agents and skills live in the repo (`.claude/`), not in the vault. Make one only after doing the task by hand twice.

## Existing projects and template updates

- `new_project.py --adopt <repo> "Name" [--kind ...] [--stack ...]` adds `.cairn/` on a branch (`cairn-adopt-<date>`) and writes the pointer note. It changes no existing file and lists the template files the repo lacks.
- `new_project.py --update <repo>` brings Cairn-managed files up to date on a branch (`cairn-update-<date>`); it leaves alone any managed file edited in the project and says so. Both refuse a repo with uncommitted changes. Neither pushes; the owner reviews and merges.

## Rules

- Keep the pointer note's `status` and `next` current when either changes; add a dated status-log line for decisions.
- At each quarterly check-in, add **keep**, **change** or **kill** to the note's status log, judged against the brief's kill criteria.
- When a project ends, set `status: done`, move its note to `Wiki/4-Archives/` with the outcome, and leave the repo.
