# Spec: Project factory

- **Status:** Implemented (2026-12-18), revised the same day: stack-agnostic, approach chosen per part; Cairn's CI file unverified on GitHub until the owner pushes a scaffolded project
- **Date:** 2026-12-18
- **Serves:** Journey 4, "From a goal to a project" (`docs/brief.md`)
- **Door:** one-way, for three reasons: it writes files into the owner's existing repos; it adds a lock-file format (`.cairn/lock.json`) that projects then depend on; and it adds a `## Projects` section to `now.md`, whose format agents read (design §4.4).

## Why

Today `new_project.py` makes one kind of project. That project's CI fails on purpose until someone picks a stack, and nothing connects it to Cairn after the first commit. When the template improves, existing projects never get the improvement. And once a project is scaffolded, it vanishes from the daily view: `now.md` and the weekly review don't mention projects at all.

The owner wants Cairn to be a strong software factory. It should also run projects that aren't code, such as an animation or a business plan, with the same discipline.

## What

### 0. Strategy first, then iterate safely

The owner's rule (2026-12-18): the first task in any project is to decide how it will be run. That usually means finding the fastest way to test the question or goal behind it, then iterating. A game, for example, starts with a spec and a fast demo, then goes through many pivots. Fast is fine; what matters is that whatever gets made is safe, and doesn't leave a pile of tech debt when it becomes the final product.

Every project is scaffolded with `docs/strategy.md`, and `.cairn/rules.md` makes filling it in, with the owner, the first task. It holds:
- **The question:** what this round must answer (from the brief's riskiest assumption), and what counts as answered.
- **Approach:** which parts are predictive and which adaptive, and why.
- **The fastest test:** a demo, mock-up, draft or script, its time box, and what it may fake.
- **The loop:** how each round runs (build in the scratch zone, try it, decide), and who judges.
- **Pivots:** a dated log of each pivot: what was learned, and what changed.
- **Promotion gate:** nothing moves from the scratch zone into the product without a spec and checks; it is rewritten, not copied.
- **Debt:** every shortcut kept in the product, named, with when it gets paid. An empty list is the goal at "final product".

**Predictive or adaptive, per part** (the owner's rule, 2026-12-18, for Cairn's own build and every project, software or not). The usual project-management test applies: plan and spec up front where risk is high, other work depends on it, the scope is settled, or testing and change are expensive; build in short rounds where the scope is still moving and change is cheap. Most projects mix both, so `docs/strategy.md` has an **Approach** section that names the choice for each part and why.

The playbook skill and `.cairn/rules.md` both say this. The scratch zone stays fast and loose; the line into the product is where safety is enforced.

### 1. One playbook, two kinds of project

`new_project.py "<Name>" "<one line>" [--kind software|work]`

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

### 2. Principles, not stacks (revised 2026-12-18)

The owner's call: Cairn shouldn't be in the weeds about which stack to use; that's decided per project, in the strategy step. What Cairn fixes are core software principles, in `.cairn/rules.md`: tests before the code they check, run automatically by the project's own CI once there's code; pinned dependencies with a committed lock file; small diffs tied to a spec or a failing test; errors surfaced, never swallowed; config and secrets out of the code; shared code, not copies.

Every project, either kind, gets Cairn's own workflow, `.github/workflows/cairn.yml`: the secret scan over all history and the link check, actions pinned to SHAs, Dependabot watching them. The project's build and tests go in its own `.github/workflows/ci.yml`, which Cairn never manages, so a project adding steps never cuts itself off from Cairn's updates.

The first build had stack starters (python, web, swift) with their own CI; they were removed the same day for this.

### 3. Shared rules stay in step: `.cairn/`

A project's `AGENTS.md` is its own. The rules every project shares move into files that Cairn manages:
- `.cairn/rules.md`: the workflow, doors, prototype boundary, parallel work, definition of done, and "Would it hold up as the pattern?";
- Cairn's CI checks (`cairn.yml`);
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
- **CI from day one.** Every project runs Cairn's checks (secret scan, links); a software project adds its own tests and lint in `ci.yml` once there's code.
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

- [x] WHEN a project of either kind is created THE SYSTEM SHALL include `.github/workflows/cairn.yml` (secret scan over history, link check), every `uses:` pinned to a 40-character SHA, Dependabot for github-actions, and no project `ci.yml`; Cairn's checks SHALL pass on the first commit.
- [x] WHEN `--kind work` runs THE SYSTEM SHALL create `docs/brief.md`, `docs/rubric.md`, `specs/_TEMPLATE.md`, `drafts/`, `deliverables/` and `reviews/`, plus a `.gitignore` that excludes large media.
- [x] WHEN a project of either kind is created THE SYSTEM SHALL write `docs/strategy.md` with the sections The question, Approach, The fastest test, The loop, Pivots, Promotion gate and Debt, and `.cairn/rules.md` SHALL name filling it in as the first task and state the predictive-or-adaptive rule.
- [x] WHEN a project is created THE SYSTEM SHALL write `.cairn/rules.md` and `.cairn/lock.json`, and the project's `AGENTS.md` SHALL point to `.cairn/rules.md`.
- [x] WHEN a project is created THE SYSTEM SHALL install the secret-scan pre-commit hook, and a commit that holds a fake key SHALL be blocked.
- [x] WHEN `--update` runs on a clean repo with outdated managed files THE SYSTEM SHALL commit the new versions on a `cairn-update-<date>` branch and leave `main` unchanged.
- [x] IF a managed file was edited locally THEN `--update` SHALL leave that file alone and report it.
- [x] IF the repo has uncommitted changes THEN `--update` and `--adopt` SHALL refuse and change nothing.
- [x] WHEN `--adopt` runs THE SYSTEM SHALL add only `.cairn/` and the pointer note, and every file that existed before SHALL be byte-identical afterwards.
- [x] WHEN the daemon runs THE SYSTEM SHALL list each `status: active` project in the `## Projects` section of `now.md`, with its kind, the date of its last commit and its `next` line. Paused and done projects are left out.
- [x] IF a project's repo path is missing THEN its line in `now.md` SHALL say so instead of failing the run.
- [x] WHEN a project has had no commit and no status-log entry for 14 days THE SYSTEM SHALL flag it in the weekly review's scorecard.
- [x] WHEN the fresh-setup check runs THE SYSTEM SHALL also scaffold one project of each kind and pass.

## Test mapping

| Criterion | Test file / case |
|---|---|
| Cairn's CI, pins, Dependabot, first commit passes | `tests/test_new_project.py::CairnChecks` |
| work kind layout | `tests/test_new_project.py::WorkKind` |
| strategy, `.cairn/` and lock | `tests/test_new_project.py::Managed`, `::Scaffold` |
| hook blocks a key | `tests/test_new_project.py::Hook` |
| update, local edits, refuse when dirty, adopt | `tests/test_new_project.py::Update`, `::Adopt` |
| now.md projects, missing repo | `tests/test_okf.py::NowProjects` |
| weekly stale flag | `tests/test_okf.py::ProjectStale` |
| fresh setup | `scripts/fresh_setup_check.py` steps `project_software`, `project_work` |

## Results (2026-12-18)

- Built: `new_project.py` (kinds, `.cairn/`, `--update`, `--adopt`), `secret_scan.py --repo`, `check_links.py`, projects in `now.md` (`okf_memory.pointer_projects`, `stale_projects`) and the scorecard's **Projects** block; the starter `project_bootstrap`, `project_playbook` and `weekly_review` skills; three fresh-setup steps (16 of 16 pass).
- Order slip: the code was written before its tests, not after. The tests were then written from this spec's criteria and pass; noted so the next feature keeps the order.
- Revised the same day (owner): stack starters removed in favor of principles plus Cairn's own `cairn.yml`; strategy gained an Approach section (predictive or adaptive, per part). Before removal the python and web starters passed their own tests here; swift couldn't run (Command Line Tools have no XCTest).
- Found by the fresh-setup check: a pointer note written from outside the vault trips the edit checker. `new_project.py` now prints the `vault_guard.py --accept` line, and the check accepts the notes as the owner would.
- The earlier known limit (a project editing CI stops getting Cairn's CI updates) is gone: Cairn's checks and the project's CI are separate files.
- Decision: a scaffold records `<commit>+dev` in the lock when Cairn's template has uncommitted changes, rather than refusing as `install.py` does; the lock's hashes, not the version, are what `--update` relies on.

## Decisions (were open questions, settled 2026-12-18)

1. Work projects live in `~/Projects/<slug>` (config key `work_dir`); software stays in `~/Code`.
2. Stacks, including an iOS app setup or a game engine, are chosen per project, not templated in Cairn.

## Open questions

- None.
