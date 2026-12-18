
## Software: spec → tests → code

**Core principles, whatever the stack** (the stack itself is chosen per project, in the strategy step):
- Tests come before the code they check, and run automatically: once there's code, the project's own CI (`.github/workflows/ci.yml`, beside Cairn's `cairn.yml`) runs its tests, lint and type checks on every push. Pin third-party CI actions to commit SHAs; Dependabot already watches them.
- Dependencies are pinned (a lock file is committed) and added on purpose, not by habit.
- Small diffs, each readable in one sitting, each tied to a spec or a failing test.
- Errors are handled where they happen or surfaced, never swallowed; no silent fallbacks.
- Configuration and secrets stay out of the code: config in files or the environment, secrets in an ignored `.env`.
- Code is shared, not copied; fix the root cause rather than adding a special case.

1. A feature starts as a spec in `specs/`: the journey it serves, its door, and acceptance criteria as `WHEN … THE SYSTEM SHALL …`.
2. Each criterion becomes a failing test in `tests/` before implementation. Tests are the contract: don't derive them from an existing implementation.
3. Implement until they pass. **Done** means tests, lint and CI green, the spec ticked, and the owner has read the diff.
4. **Scratch zone:** `experiments/` (see `.claude/skills/prototype/SKILL.md`). `src/` (or `Sources/`) never imports from it, and CI doesn't run against it. Stale experiments get deleted.
5. **Parallel work:** one spec, one worker, one branch in its own worktree. Fan out only when specs fix the seams; if two workers would touch the same module, re-slice. Review outcomes against specs, not transcripts.
6. Before merge, run the `code-reviewer` agent (`.claude/agents/code-reviewer.md`) in a fresh context.
7. New agents or skills are made only after the same task has been done by hand twice.
