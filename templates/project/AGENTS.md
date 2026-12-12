# AGENTS.md — <PROJECT NAME>

Canonical rules for every AI agent working in this repo. `CLAUDE.md` and `GEMINI.md` are import stubs pointing here. Add a rule every time an agent does something it should not do again.

## Project

- **What this is:** <one sentence>
- **Stack:** <language, framework, key deps>
- **Vault note:** `Wiki/1-Projects/<PROJECT NAME>/` in the Obsidian Second Brain holds the why/status. This repo holds the what/how. Keep status updates in the vault note, keep specs and code here.

## Workflow: size the work, then spec → tests → implement

- **The story:** `docs/brief.md` holds the problem, the goal, the user journeys, the riskiest assumption and the kill criteria. Read it before writing a spec.
- **Size each request, lightest first.** A question or small change (a fix, a tweak) needs no spec: write a failing test, then fix it. A **feature** needs a spec. A feature is anything that crosses a one-way door (data formats, deleting or rewriting user data, security, anything others depend on) or that spans more than one session. If you think a request needs a spec and none was asked for, say so in one line and wait.
- **Doors:** two-way doors (layout, wording, internal heuristics) iterate in code; one-way doors get a spec first and tests as the gate.

1. A feature starts as a spec in `specs/` (copy `specs/_TEMPLATE.md`): the journey it serves, its door, and acceptance criteria as `WHEN … THE SYSTEM SHALL …`.
2. Acceptance criteria in the spec become failing tests in `tests/` BEFORE implementation. Tests are the contract — when writing them, do not peek at any existing implementation to derive expectations.
3. Implement until tests pass. Definition of done: tests + lint + typecheck green in CI, spec checklist ticked, human has read the diff.
4. **Spec sync:** a change that alters a format, a decision or an invariant updates its spec (and `docs/design.md` if there is one) in the same commit.
5. The builder doesn't grade its own work: review in a fresh context, and for one-way doors with a second model if one is available.

## Prototype vs production boundary (hard rule)

- `experiments/` is the vibe-coding zone: no specs or tests required. `src/` may NEVER import from it.
- Promoting an experiment to `src/` means writing its spec and tests first — expect a rewrite, not a copy-paste.
- Everything in `src/` is production-grade: spec'd, tested, reviewed.

## Parallel work (orchestrator mode)

- One spec = one worker = one branch. Parallel agents each own a single spec and work in their own git worktree; they never share files in flight.
- Fan out only after the seams are stable: specs define the interfaces between parallel slices. If two workers would touch the same module, the split is wrong — re-slice or serialize.
- Work merges via PR only when its spec's tests pass. The human reviews outcomes against specs, not agent transcripts.
- Content workers (assets, marketing) feed on `docs/` artifacts, not `src/` — they need the style guide / positioning doc to exist, nothing more.

## Conventions

- <naming, formatting, error-handling conventions — fill in per project>
- Match the style of surrounding code; when in doubt, read a neighboring file first.

## Hard rules

- Never commit secrets; `.env` is gitignored and stays that way.
- Never weaken or delete a failing test to make it pass — fix the code or flag the spec conflict to the human.
- Domain artifacts (design pillars, style guides, rubrics) live in `docs/` as plain markdown — vendor-neutral, usable by any agent.
- New agents/skills are minted only after the same task has been done manually twice (see `.claude/agents/README.md`).
