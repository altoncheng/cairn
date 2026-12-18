# Cairn rules for this project

Managed by Cairn: `new_project.py --update` replaces this file, so don't edit it here. Project-specific rules go in `AGENTS.md`, which wins on project matters. Change a shared rule in Cairn (`templates/project/rules/`) so every project gets it.

## First task: decide how this project runs

Before building anything, fill in `docs/strategy.md` with the owner: the question this round must answer, the fastest way to test it, how each round runs, and when something may move into the product. Most projects are iterative: a fast demo, then pivots. That's expected. Speed is fine; what must hold is that whatever reaches the product is safe and carries no hidden debt.

**Predictive or adaptive, chosen per part.** Plan and spec up front (predictive) where risk is high, other work depends on it, the scope is settled, or testing and changing it later is expensive: data formats, money, anything published or handed to someone else. Work in short rounds (adaptive: build, try, learn, pivot) where the scope is still moving and change is cheap: gameplay, a story's shape, a layout. Most projects mix both. Write the choice and why in `docs/strategy.md` § Approach, and revisit it at each pivot.

**Choose the tools per project.** Cairn doesn't prescribe a stack or a toolset; pick them in the strategy step, for this project's needs. What's fixed are the principles below.

## Size the work, lightest first

- **Ask or small change:** no spec. For code, a failing test, then the fix.
- **Feature:** anything that crosses a one-way door or spans more than one session needs a spec in `specs/` (copy `specs/_TEMPLATE.md`) before it's built. If you think a request needs a spec and none was asked for, say so in one line and wait.
- **Doors:** two-way doors (layout, wording, internal choices) iterate freely. One-way doors (data formats, deleting or rewriting the owner's work, security, anything others depend on) get a spec first and checks as the gate.
- **Check intent on big or fuzzy asks:** say what you think the goal is, what done looks like and what you'd leave out, and let the owner correct it.

## Fast in the scratch zone, safe in the product

- The scratch zone (see the kind section below) is for speed: no spec, no review, ugly is fine.
- **Promotion gate:** nothing moves from the scratch zone into the product without a spec and passing checks. Rewrite it; don't copy it.
- **Would it hold up as the pattern?** For anything that stays, ask whether this kind of fix, spread through the project, would bury it in debt or make it untrustworthy. Usual suspects: copied code instead of shared, a special case over the root cause, hardcoded paths, silent fallbacks, a check weakened to pass.
- **Name the debt:** a shortcut that stays goes in `docs/strategy.md` § Debt, with when it gets paid. The list should be empty when the project is called final.
- Log each pivot in `docs/strategy.md` § Pivots: what was learned, what changed.

## Checks and review

- The maker doesn't grade its own work: review in a fresh context, and for one-way doors with a second model if one is available.
- Gates are mechanical where they can be (tests, lint, CI, the secret scan). An AI saying "looks good" is not a gate.
- **Spec sync:** a change that alters a format, a decision or an invariant updates its spec in the same commit.

## Hard rules

- Never commit secrets. The pre-commit hook (`.cairn/secret_scan.py`) blocks keys, tokens and never-commit files; don't bypass it.
- Never weaken or delete a failing check to make it pass: fix the work, or flag the conflict to the owner.
- Never push to a remote; the owner pushes.
- Status and the why live in the project's vault note (`Wiki/1-Projects/<Name>/`); keep its frontmatter `status` and `next` current when either changes.
