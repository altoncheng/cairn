---
type: Skill
description: Start a new coding project from Cairn's project template, with one pointer note in the vault.
---
# Project bootstrap

**Use when:** the owner starts a new coding project, app or script, or asks where code, specs or tests should live.

## The system

- **Code never lives in the vault.** Each project is its own repo in the projects folder (config `projects_dir`, default `~/Code`).
- **The vault gets one pointer note per project** at `Wiki/1-Projects/<Name>/<Name>.md`: the why, decisions and a status log. Specs, code and tests stay in the repo.

## Steps

1. Run `python3 <cairn>/cairn/new_project.py "Project Name" "one-line description"`. It copies the template, runs `git init`, and writes the pointer note.
2. In the new repo, fill in `AGENTS.md` (stack, conventions) and pick a CI block in `.github/workflows/ci.yml`.
3. Inside the repo: spec (`specs/`) → failing tests (`tests/`) → code (`src/`). `experiments/` is the untested scratch zone; `src/` never imports from it.
4. Project-specific agents and skills live in the repo (`.claude/`), not in the vault. Make one only after doing the task by hand twice.

## Rules

- Never scaffold a project inside the vault or a synced folder.
- When a project ends, move its note to `Wiki/4-Archives/` with the outcome; leave the repo.
