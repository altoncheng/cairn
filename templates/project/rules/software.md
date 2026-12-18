
## Software: spec → tests → code

1. A feature starts as a spec in `specs/`: the journey it serves, its door, and acceptance criteria as `WHEN … THE SYSTEM SHALL …`.
2. Each criterion becomes a failing test in `tests/` before implementation. Tests are the contract: don't derive them from an existing implementation.
3. Implement until they pass. **Done** means tests, lint and CI green, the spec ticked, and the owner has read the diff.
4. **Scratch zone:** `experiments/` (see `.claude/skills/prototype/SKILL.md`). `src/` (or `Sources/`) never imports from it, and CI doesn't run against it. Stale experiments get deleted.
5. **Parallel work:** one spec, one worker, one branch in its own worktree. Fan out only when specs fix the seams; if two workers would touch the same module, re-slice. Review outcomes against specs, not transcripts.
6. Before merge, run the `code-reviewer` agent (`.claude/agents/code-reviewer.md`) in a fresh context.
7. New agents or skills are made only after the same task has been done by hand twice.
