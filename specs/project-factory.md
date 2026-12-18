# Spec: Project factory

- **Status:** Draft
- **Date:** 2026-12-18
- **Serves:** Journey 4, "From a goal to a project" (`docs/brief.md`)
- **Door:** one-way, for three reasons: it writes files into the owner's existing repos; it adds a lock-file format (`.cairn/lock.json`) that projects then depend on; and it adds a `## Projects` section to `now.md`, whose format agents read (design §4.4).

## Why

Today `new_project.py` makes one kind of project. That project's CI fails on purpose until someone picks a stack, and nothing connects it to Cairn after the first commit. When the template improves, existing projects never get the improvement. And once a project is scaffolded, it vanishes from the daily view: `now.md` and the weekly review don't mention projects at all.

The owner wants Cairn to be a strong software factory. It should also run projects that aren't code, such as an animation or a business plan, with the same discipline.

## What

### 1. One playbook, two kinds of project

`new_project.py "<Name>" "<one line>" --kind software|work [--stack <stack>]`

Both kinds share the same core:
- the brief (`docs/brief.md`) comes first;
- the work is sized with the playbook;
- one-way doors get a spec;
- results are checked in a fresh context;
- the outcome is keep, change or kill.

Each kind maps "spec" and "tests" onto its own work:

| | **software** | **work** (animation, business plan, writing, research) |
|---|---|---|
| Spec | `specs/<feature>.md`, with criteria written as `WHEN … SHALL …` | `specs/<deliverable>.md`: who it's for, what "good" looks like, and acceptance criteria for the deliverable |
| Check | Failing tests in `tests/`, then code in `src/`, green in CI | A review rubric in `docs/rubric.md`. Each deliverable is checked against it in a fresh context (skill `spec_and_verify`), and the result is saved in `reviews/` |
| Scratch zone | `experiments/`, which `src/` never imports | `drafts/`; nothing counts as a deliverable until it passes review |
| Output | `src/` | `deliverables/`. Large binaries (renders, video, `.psd`) are gitignored by default; only their sources and exports are listed |

### 2. Software stacks that work from the first commit

`--stack python | web | swift | none` adds an overlay from `templates/stacks/<stack>/` on top of `templates/project/`. Each overlay holds:
- a minimal starter in `src/`;
- one passing test;
- the lint config;
- a CI workflow with actions pinned to commit SHAs, plus Dependabot for those actions.

So the first commit is green. With `none`, CI does only the base checks (the secret scan and Markdown links) and still passes.

The stacks:
- **python:** pyproject, ruff and pytest.
- **web:** TypeScript with Vite and Vitest.
- **swift:** a SwiftPM package with a test target, built on a macOS runner.

An iOS app target and a game engine come later (see Open questions).

### 3. Shared rules stay in step: `.cairn/`

A project's `AGENTS.md` is its own. The rules every project shares move into files that Cairn manages:
- `.cairn/rules.md`: the workflow, doors, prototype boundary, parallel work, definition of done, and "Would it hold up as the pattern?";
- the CI base;
- the spec and rubric templates;
- the code-reviewer agent.

The project's `AGENTS.md` starts with "Read `.cairn/rules.md` first". `.cairn/lock.json` records the Cairn commit and a hash of each managed file, the same way `cairn.lock.json` works in the vault.

Commands:
- `new_project.py --update <repo>` brings managed files up to date:
  - It works only on a clean working tree.
  - It makes one commit on a branch named `cairn-update-<date>`, never on `main`, and never pushes.
  - It skips any managed file that was changed locally, and reports it instead of overwriting it.
- `new_project.py --adopt <repo>` brings an existing repo under Cairn:
  - It adds only `.cairn/` and the pointer note.
  - It never touches existing files.
  - It prints which of the template's files the repo lacks.

### 4. Software-factory rules, built in

Every project gets these from the first commit:
- **CI from day one.** Software projects get their stack's CI; work projects get link and spell checks.
- **A secret-scan pre-commit hook.** `secret_scan.py` gets a `--repo <path>` option. Today it only scans the vault.
- **The code-reviewer agent** for a fresh-context review.
- **One spec, one worker, one worktree** for parallel work.
- **A stated definition of done:** tests, lint and CI green, the spec ticked, and the diff read by a human.

### 5. Projects in the daily view

The pointer note in `Wiki/1-Projects/<Name>/` gains these frontmatter fields: `kind`, `status` (`active`, `paused` or `done`) and `next` (one line).

The daemon adds a `## Projects` section to `now.md`, with one line per active project:
- its name and kind;
- the date of the last commit in the repo, read with git;
- the `next` line.

The weekly review skill gains a step for projects. Any project with no commit and no status-log entry for 14 days gets a keep, change or kill prompt.

## Contracts and invariants

New formats, documented in `docs/design.md` in the same commit:
- `.cairn/lock.json`;
- the pointer note's `kind`, `status` and `next` fields;
- the `## Projects` section of `now.md` (design §4.4).

Invariants:
- I1 holds: nothing is written to a repo with uncommitted changes.
- Nothing is ever pushed.
- The owner's growth game stays out.

## Non-goals

- Publishing, deploying or App Store submission.
- Hosted project management, and team features.
- AI-generated assets or content.
- Rewriting existing projects to match the template: `--adopt` is opt-in and additive.
- Item 9 (the global rules file in Cairn) is related but has its own spec, built right after this one.

## Acceptance criteria

- [ ] WHEN `new_project.py` runs with `--kind software --stack python` (or `web`) THE SYSTEM SHALL produce a repo whose own test command and lint pass on the first commit.
- [ ] WHEN it runs with `--stack swift` on a Mac that has `swift` THE SYSTEM SHALL produce a package whose `swift test` passes. Without `swift`, the test is skipped.
- [ ] WHEN any stack is scaffolded THE SYSTEM SHALL pin every `uses:` to a 40-character SHA and include Dependabot for github-actions.
- [ ] WHEN `--kind work` runs THE SYSTEM SHALL create `docs/brief.md`, `docs/rubric.md`, `specs/_TEMPLATE.md`, `drafts/`, `deliverables/` and `reviews/`, plus a `.gitignore` that excludes large media.
- [ ] WHEN a project is created THE SYSTEM SHALL write `.cairn/rules.md` and `.cairn/lock.json`, and the project's `AGENTS.md` SHALL point to `.cairn/rules.md`.
- [ ] WHEN a project is created THE SYSTEM SHALL install the secret-scan pre-commit hook, and a commit that holds a fake key SHALL be blocked.
- [ ] WHEN `--update` runs on a clean repo with outdated managed files THE SYSTEM SHALL commit the new versions on a `cairn-update-<date>` branch and leave `main` unchanged.
- [ ] IF a managed file was edited locally THEN `--update` SHALL leave that file alone and report it.
- [ ] IF the repo has uncommitted changes THEN `--update` and `--adopt` SHALL refuse and change nothing.
- [ ] WHEN `--adopt` runs THE SYSTEM SHALL add only `.cairn/` and the pointer note, and every file that existed before SHALL be byte-identical afterwards.
- [ ] WHEN the daemon runs THE SYSTEM SHALL list each `status: active` project in the `## Projects` section of `now.md`, with its kind, the date of its last commit and its `next` line. Paused and done projects are left out.
- [ ] IF a project's repo path is missing THEN its line in `now.md` SHALL say so instead of failing the run.
- [ ] WHEN a project has had no commit and no status-log entry for 14 days THE SYSTEM SHALL flag it in the weekly review's scorecard.
- [ ] WHEN the fresh-setup check runs THE SYSTEM SHALL also scaffold one project of each kind and pass.

## Test mapping

| Criterion | Test file / case |
|---|---|
| stacks pass first commit, pins, Dependabot | `tests/test_new_project.py::Stacks` |
| work kind layout | `tests/test_new_project.py::WorkKind` |
| `.cairn/` and lock | `tests/test_new_project.py::Managed` |
| hook blocks a key | `tests/test_new_project.py::Hook` |
| update, local edits, refuse when dirty, adopt | `tests/test_project_update.py` |
| now.md projects, missing repo | `tests/test_okf.py::NowProjects` |
| weekly stale flag | `tests/test_okf.py::ProjectStale` |
| fresh setup | `scripts/fresh_setup_check.py` steps `project_software`, `project_work` |

## Open questions

1. **Where do work projects live?** The proposal is `~/Projects/<slug>` (new config key `work_dir`), keeping `~/Code` for software. An animation's sources may belong in iCloud instead.
2. **iOS apps.** A SwiftPM package tests cleanly in CI, but an iOS app target needs an Xcode project, generated by XcodeGen or Tuist. Should that come in this spec, or in a follow-up once a real iOS project needs it?
3. **Game engine.** Godot, or none until a project picks one?
