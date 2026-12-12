# docs/ — domain artifacts

Vendor-neutral markdown that agents and humans both load: design pillars, art style guides, tone guides, playtest rubrics, architecture decisions.

This folder is the 95%: agents and skills are thin wrappers that point here. Write the artifact when the domain becomes real (picked an art direction → art-style-guide.md), not before.

Suggested artifacts as a project matures:
- `design-pillars.md` — 3-5 pillars; every spec gets judged against them
- `architecture.md` — the shape of the system and why
- `<domain>-style-guide.md` — art / tone / UI, with concrete examples
- `rubrics/` — scoring rubrics for anything non-deterministic (only if the project has LLM/agent features)
