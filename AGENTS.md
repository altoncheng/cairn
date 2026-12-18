# AGENTS.md: Cairn

Rules for every AI agent working on this repo. `CLAUDE.md` and `GEMINI.md` import this file. Add a rule every time an agent does something it shouldn't do again.

Cairn is built with its own playbook (`templates/vault/AI/Skills/project_playbook.md`). This file is that playbook applied to Cairn.

## Read first

| What | Where |
|---|---|
| Who it's for, the user journeys, riskiest assumption, kill criteria | `docs/brief.md` |
| How it's built: components, shared formats (§4), invariants I1–I14 (§5), decisions (§6) | `docs/design.md` |
| Where it's headed: milestones and their done-tests | `docs/roadmap.md` |
| What's being built next, sized, grouped by milestone | `specs/README.md` |
| Why the rules exist | `docs/incidents.md` |

## Size the work first

Default to the lightest size, and say so in one line if you think a request needs a bigger one.

- **Ask** (a question about the code or docs): just answer.
- **Change** (a bug fix, a wording fix, a small addition that crosses no one-way door): write a failing test, then fix it. No spec.
- **Feature** (crosses a one-way door below, or spans sessions): a spec in `specs/` first, agreed before code.
- **Project-sized** work (a new script or a new capability): add it to the brief's journeys first, then spec it.

**Cairn's one-way doors.** Users' vaults and configs depend on these, so a mistake is expensive to undo:
- The shared formats in `docs/design.md` §4: config keys, note frontmatter, card fields, the text formats inside notes, the database schema, script flags.
- Anything that writes, moves or deletes a user's notes or files.
- The starter vault (`templates/vault`) and the project template, once people have copied them.
- Privacy: anything that could put personal data in the repo.

Two-way doors (iterate freely): docs wording, report and `now.md` layout, internal helpers, tests.

**Predictive or adaptive** (the owner's rule, 2026-12-18, for Cairn and every project it runs, software or not): plan and spec up front where risk is high, other things depend on it, the scope is settled, or testing and change are expensive; build in short rounds where the scope is still moving and change is cheap. Decide per part, not per project, and say which you chose when you plan.

## Workflow

1. A spec in `specs/` from `specs/_TEMPLATE.md`. It names the journey it serves (from `docs/brief.md`), its door, the contracts and invariants it touches, and acceptance criteria as `WHEN … THE SYSTEM SHALL …`.
2. Each criterion becomes a failing test in `tests/test_okf.py` before code.
3. Code until the tests pass on Python 3.7 and current Python: `python3 -m unittest discover -s tests`.
4. **Spec sync:** a change to a format, a decision or an invariant updates `docs/design.md` in the same commit; a new user-facing behavior updates `README.md` or `docs/setup.md`.
5. Review in a fresh context against the spec (a second model for one-way doors), then mark the spec Verified and move it to Done in `specs/README.md`.

## Hard rules

- **Nothing personal, ever.** No names, home paths, emails, employers or vault content in code, tests, templates or docs. The pre-commit hook and CI run `scripts/privacy_scan.py`; never skip or weaken it, and never edit `.privacy-terms`.
- **Default-deny `.gitignore`.** A new kind of file is published only when it's added to the allow list on purpose.
- **Standard library only, Python 3.7+** (PyYAML only in the indexer). Cron runs a bare system Python.
- **Keep the invariants** in `docs/design.md` §5. Breaking one needs a design change first, agreed with the owner.
- **Missing means skipped:** every new config key gets a default in `DEFAULTS` (`cairn/okf_common.py`) and turns its feature off when absent.
- **No paid API calls.** AI goes through `okf_common.ask_claude` on the user's subscription.
- **Tests use throwaway vaults** with generic names (see `TEST_CONFIG` in the tests), never a real vault.
- Commit messages say what changed and why; don't push (the owner pushes).
