---
type: Skill
description: "How to build anything bigger than a quick change: size the work, then brief, prototype, spec, verify, and keep, change or kill."
---
# Project playbook

**Use when:** work is sized **Feature** or **Project** (see "Sizing the work" in `AGENTS.md`): a new project or repo, something that serves a goal, anything that spans sessions or crosses a one-way door. Not for questions, lookups or small changes.

AI makes code cheap; it doesn't make knowing what to build any cheaper. Building the wrong thing ten times faster is still waste. So spend effort where a mistake is expensive to undo, and move fast everywhere else.

## Sizes

| Size | What it is | Process |
|---|---|---|
| Ask | A question, a lookup, filing a note, a draft | None beyond `AGENTS.md` |
| Change | A fix, a tweak, a small addition | A failing test, then the fix |
| Feature | Crosses a one-way door, or more than one session | A thin spec, then `spec_and_verify` |
| Project | A new repo, weeks of work, or serves a goal | Every phase below |

Step up one size if **any** of these hold: it crosses a one-way door; it takes more than one session or a few hours; it needs a new repo; the owner would be upset if it came out wrong. Otherwise stay small. When you think a step up is needed, say so in one line and let the owner decide. "Just do it" keeps it small; "do this properly" makes it a project.

## Doors

- **Two-way doors** are cheap to undo: layout, wording, internal heuristics, anything in `experiments/`. Iterate in code.
- **One-way doors** are expensive to undo: data formats and schemas, anything that edits or deletes the owner's notes or files, privacy and security boundaries, anything other people will depend on (a published format, an API). Spec first, and verify with tests, not opinions.

## Phase 0: brief (Project only, before any code)

Start with the intent read-back (`AGENTS.md`, "Sizing the work"): say what you think the goal is, what done looks like and what you'd leave out, and let the owner correct it. The answer seeds the Problem and Goal below.

Fill in `docs/brief.md` in the repo; keep it to one page. Research behind it (comparisons, reading, interviews) goes in the project's vault folder, `Wiki/1-Projects/<Name>/`, not the repo; the brief and specs cite the conclusions.

1. **Problem:** what problem, for whom, in three sentences or fewer.
2. **Goal:** which goal in `Wiki/2-Areas/Growth/Goals.md` this serves, or "none" (fine for fun projects, but say so).
3. **Journeys:** two or three short stories of using it ("On Monday I open the board and…"). Every spec will name one.
4. **Riskiest assumption:** the one belief that, if false, makes the project pointless. Mark it *value* (will I use it?) or *feasibility* (can it be built?).
5. **Kill criteria:** what you'll see that means stop or change course, written now so a sunk cost can't argue later.

## Phase 0.5: strategy (every project, before building)

The first task in any project is deciding how it runs; fill in `docs/strategy.md` with the owner. Most projects are iterative (a game starts with a spec and a fast demo, then pivots many times), so plan for rounds, not one pass:

1. **The question:** what this round must answer, from the riskiest assumption, and what counts as answered.
2. **Approach, per part:** predictive (plan and spec up front) where risk is high, other work depends on it, the scope is settled, or testing and change are expensive; adaptive (short rounds: build, try, learn, pivot) where scope is still moving and change is cheap. Most projects mix both: a game's save format is predictive, its feel is adaptive; a business plan's numbers are predictive, its pitch adaptive. This is the same call as one-way and two-way doors, made for the whole plan.
3. **The fastest test:** the cheapest demo, mock-up, draft or script that answers it, with a time box and what it may fake.
4. **The loop:** build in the scratch zone, try it, decide (keep, pivot or drop), and who judges.
5. **Pivots:** a dated line each time the plan changes, with what was learned.
6. **Promotion gate and debt:** nothing reaches the product without a spec and checks; any shortcut that stays is named with when it gets paid. Fast is fine; what reaches the product must be safe and carry no hidden debt.

This applies to work projects too (an animation, a business plan): there the scratch zone is `drafts/`, the checks are the spec plus `docs/rubric.md`, reviewed in a fresh context.

## Phase 1: prototype (two-way doors)

- Build only what tests the riskiest assumption, in `experiments/` (the repo's `prototype` skill). A throwaway screen for a workflow risk; a raw script on real data for a feasibility risk.
- Measure behavior, not impressions: did the owner actually use it, did it handle the real data.
- Prototype code is never promoted by copying. Moving it into `src/` goes through phase 2.

## Phase 2: thin spec (one-way doors)

- One spec per feature in `specs/` from `specs/_TEMPLATE.md`, one or two pages. It may be drafted from the winning prototype, but its acceptance criteria are agreed **before** the production code is written.
- Lock only what is expensive to change: data formats, state changes, what it may touch, what's out of scope, and acceptance criteria written as `WHEN <condition> THE SYSTEM SHALL <behavior>`, one test each.
- If the repo has a design doc (`docs/design.md`), the spec names the contracts it touches and the invariants it keeps.
- Put repo-wide conventions and forbidden patterns in the repo's `AGENTS.md`.

## Phase 3: build and verify

- Small tasks, one spec each, so every diff can be read in one sitting.
- Tests first, from the spec, without looking at an implementation.
- The builder doesn't grade its own work: `spec_and_verify` with a fresh context, and for one-way doors a second model if one is available (for example Gemini CLI reviewing Claude's work).
- Gates are mechanical: tests, lint and type checks, and secret scans pass in CI. An AI saying "looks good" is not a gate.
- **Spec sync:** a change that alters a format, a decision or an invariant updates the spec, the design doc or `AGENTS.md` in the same commit.

## Phase 4: keep, change or kill

- After shipping, and at each quarterly check-in, read the brief's kill criteria against what actually happened. Write one line in the project's vault note: **keep**, **change** (what), or **kill**.
- Killing is a good outcome: move the note to `Wiki/4-Archives/` with what was learned, and leave the repo.

## Rules

- Never apply this to Ask or Change work. Process is a cost; spend it where mistakes are expensive.
- Never skip phase 2 for a one-way door because the prototype "already works".
- Review this playbook once a year: if migrations, verification or agent memory get much better, loosen the rules that guard against them.
