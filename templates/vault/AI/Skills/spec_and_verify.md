---
type: Skill
description: "Rigor for any deliverable (decisions, documents, plans, code): agree acceptance criteria first, then verify in a fresh context afterward."
---
# Spec and verify

**Use when:** the stakes are real, or the owner says "check your work", "make sure this is right", "double-check".

## Steps

1. **Before starting,** write three to seven acceptance criteria: observable statements that will be true when the work is done. Share them if the task is ambiguous.
2. Do the work.
3. **When the deliverable is a spec,** check it before building: every acceptance criterion is testable (`WHEN … THE SYSTEM SHALL …`); it names the journey it serves from `docs/brief.md`; it keeps the invariants and contracts in `docs/design.md` if there is one. List any conflict instead of building around it.
4. **Verify against each criterion** with evidence (a test run, a quoted line, a count), not a feeling. Prefer a fresh context (a subagent, or rereading from scratch) so you don't grade your own reasoning. For a one-way door, use a second model if one is available (for example Gemini CLI reviewing Claude's work).
5. **For code that stays,** also look over the diff for shortcuts that would bury the system in debt or make it untrustworthy if they became the pattern ("Would it hold up as the pattern?" in `AGENTS.md`), and name any you keep.
6. Report each criterion as met, not met, or not checked, and why.

## Rules

- Never say "done" for something you didn't check. Say what wasn't verified.
- A failing check is a result, not something to hide. Report it with its output.
