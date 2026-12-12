# docs/ — domain artifacts

Vendor-neutral markdown that agents and humans both load: design pillars, art style guides, tone guides, playtest rubrics, architecture decisions.

This folder is the 95%: agents and skills are thin wrappers that point here. Write the artifact when the domain becomes real (picked an art direction → art-style-guide.md), not before.

Always present:
- `brief.md`: the problem, goal, journeys, riskiest assumption and kill criteria. Written before any code; every spec names one of its journeys
- `open-questions.md`: the prototype queue

Suggested artifacts as a project matures:
- `design-pillars.md` — 3-5 pillars; every spec gets judged against them
- `design.md` — the shape of the system, shared formats, numbered invariants and decisions; write it once there are several parts sharing formats
- `<domain>-style-guide.md` — art / tone / UI, with concrete examples
- `rubrics/` — scoring rubrics for anything non-deterministic (only if the project has LLM/agent features)
