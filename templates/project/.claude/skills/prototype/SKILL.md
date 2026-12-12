---
name: prototype
description: Run unsupervised low-cost prototypes in experiments/ — use when asked to explore, prototype, or try variants of an idea, especially async while the human is away.
---

# Async prototyping protocol

Prototypes live in `experiments/<slug>/` and answer QUESTIONS, not specs. No tests required, no review gate — the human curates results afterward. Production rules do not apply here; the promotion boundary in AGENTS.md protects `src/`.

## Per prototype

1. **Start from a brief** (write it first if the human didn't):
   - Question: one falsifiable thing this prototype exists to answer.
   - Done when: the demo state that answers it (e.g., "playable loop of 3 rounds").
   - Scope cap: what to fake/stub rather than build (art, persistence, edge cases).
2. **Build the cheapest thing that answers the question.** Hardcode, stub, use placeholder assets. Ugly is correct here.
3. **Prefer variants:** if the question has multiple plausible answers, build 2-3 small takes (`experiments/<slug>-a/`, `-b/`) rather than one big one. The human's judgment enters at selection time.
4. **End with `REPORT.md`** in the prototype folder:
   - The question, and the answer the prototype suggests
   - How to run it (exact commands)
   - What worked / what felt wrong
   - Dead ends hit (so nobody re-explores them)
   - Recommendation: promote (write spec), iterate, or delete

## Hard boundaries (non-negotiable when unsupervised)

- Everything stays inside `experiments/`. Never touch `src/`, `specs/`, or CI config.
- Work in a hidden worktree INSIDE the repo: `git worktree add .worktrees/<slug> -b proto/<slug>` (the `.worktrees/` folder is gitignored). Commit to that branch, never to main. Never push to remotes. After the human curates, merge the branch and `git worktree remove .worktrees/<slug>`.
- No new external services, accounts, or paid APIs. Local only.
- If the question turns out to require production changes to answer, stop and write that in the report instead of making them.
