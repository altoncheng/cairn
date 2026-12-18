# Agents vs skills — which one to mint

**Skill** (`.claude/skills/<name>/SKILL.md`): procedural knowledge loaded into the CURRENT agent's context on demand. "How to do X here." Use for: workflows, checklists, house style. This is the default choice.

**Agent** (this folder, `<name>.md`): a SEPARATE worker with its own context window, own tool permissions, invoked as a subagent. Use only when you need:
- isolation (a reviewer that judges without seeing your reasoning),
- parallelism (three workers exploring at once),
- restricted tools (a reviewer that can read but not edit).

If the job is "know how we do X," it's a skill. If the job is "be a second pair of eyes / hands," it's an agent.

**The minting rule:** create either only after doing the task manually twice and catching yourself repeating instructions. A persona is 5% of the value; the domain artifact it loads (`docs/design-pillars.md`, `docs/art-style-guide.md`, a rubric) is 95%. Write the artifact first; wrap it in an agent/skill second.

Agent file format (Claude Code):

```markdown
---
name: design-reviewer
description: Reviews specs and features against docs/design-pillars.md. Use after drafting any spec.
tools: Read, Grep, Glob   # read-only on purpose
---

You are this project's design reviewer. Read docs/design-pillars.md first.
Judge the given spec/feature against each pillar. Steelman it, then list the
top 3 frictions. Verdict: aligned / needs-work / conflicts-with-pillar-N.
```

Gemini CLI has no direct subagent equivalent — keep the judgment content in `docs/` (vendor-neutral) so Gemini can load the same material via GEMINI.md or an explicit read.
