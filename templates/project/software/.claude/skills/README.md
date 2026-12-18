# Skills

Claude Code format: `.claude/skills/<name>/SKILL.md` with frontmatter:

```markdown
---
name: spec-feature
description: Draft a feature spec from a conversation. Use when starting any new feature.
---

1. Copy specs/_TEMPLATE.md to specs/<feature-name>.md
2. Fill Why/What/Non-goals from the discussion; keep it to one page.
3. Write acceptance criteria as Given/When/Then checkboxes — every criterion must be mechanically checkable.
4. Stop and show the human. Do not write tests or code until Status: Agreed.
```

Keep skills to one screen. If a skill needs deep reference material, put that in `docs/` and have the skill point to it (progressive disclosure — the agent only pays for what it loads).

See `.claude/agents/README.md` for when something should be an agent instead. Minting rule applies to both: twice manually first.
