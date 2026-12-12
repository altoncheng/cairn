---
type: Skill
description: Start a new coding project from Cairn's project template, with one pointer note in the vault.
---
# Project bootstrap

**Use when:** the owner starts a new coding project, app or script, or asks where code, specs or tests should live.

## The system

- **Code never lives in the vault.** Each project is its own repo in the projects folder (config `projects_dir`, default `~/Code`).
- **The vault gets one pointer note per project** at `Wiki/1-Projects/<Name>/<Name>.md`: the why, decisions and a status log. Research and plan notes go in the same folder. Specs, code and tests stay in the repo.

## Steps

1. Run `python3 <cairn>/cairn/new_project.py "Project Name" "one-line description"`. It copies the template, runs `git init`, and writes the pointer note.
2. Fill in `docs/brief.md` with the owner before any code: problem, goal, journeys, riskiest assumption, kill criteria. Then follow skill `project_playbook`.
3. Fill in `AGENTS.md` (stack, conventions) and pick a CI block in `.github/workflows/ci.yml`.
4. Inside the repo: prototype in `experiments/`, then spec (`specs/`) → failing tests (`tests/`) → code (`src/`). `experiments/` is the untested scratch zone; `src/` never imports from it.
5. Project-specific agents and skills live in the repo (`.claude/`), not in the vault. Make one only after doing the task by hand twice.

## Rules

- Never scaffold a project inside the vault or a synced folder.
- At each quarterly check-in, add **keep**, **change** or **kill** to the note's status log, judged against the brief's kill criteria.
- When a project ends, move its note to `Wiki/4-Archives/` with the outcome; leave the repo.
