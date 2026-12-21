# Brief: Cairn

The story behind Cairn, in the same one-page format every Cairn project starts with (`templates/project/docs/brief.md`); Cairn is built with its own playbook. The [design doc](design.md) says how it's built; this says who it's for and what using it should feel like. Every Cairn spec names one of the journeys below.

## Problem

People who keep a large personal knowledge base and work with AI agents get poor help from them: the agent spends thousands of tokens finding things, states last month's facts as current, and can quietly damage notes while editing. Meanwhile tasks, goals and check-ins live in one place and the notes that explain them in another, so neither stays current.

## Goal

One system where the notes, the agent's instructions and the owner's tasks and goals stay current together, with the agent doing the upkeep and the owner making the decisions.

What it optimizes for: first two floors, privacy and safety, then right answers, little of the owner's time, few tokens and speed, all of which count (the floors and targets T1 to T4 in the [design doc](design.md#1-purpose-and-scope)). Every feature is judged by its effect on those, measured on answers.

## Journeys

1. **Capture without deciding.** On the phone, a thought goes onto the board in seconds, labeled `Thought`. By that evening a proposed home in the wiki is on the card. One tap approves it, and the text lands there word for word.
2. **Ask and get today's answer.** "What's on my plate?" or "What did I decide about X?" The agent boots from `AGENTS.md` and `now.md`, answers from memory that holds the facts or finds the note with a quick, map-guided look, gives the current answer without asking anything it could have looked up, and says when a fact it used might be stale.
3. **Monday, the week in numbers.** The Review Growth card is already on the board with each goal's numbers filled in from what the owner did anyway (journal entries, habits, commits). They pick one focus for the week. Nobody opens a goals spreadsheet.
4. **From a goal to a project.** A goal needs something built. `new_project.py` makes a repo with a brief; the agent prototypes, writes a spec, then tests, then code. At the quarterly check-in the owner decides keep, change or kill.
5. **Edits that can't do quiet damage.** The agent reorganizes a note; if it drops a paragraph or flattens a table, the edit checker stops it before the owner ever sees the damage.
6. **Instructions that keep up.** When an agent makes a mistake worth preventing, a rule goes into `AGENTS.md`, and every agent tool follows it from then on. Memory sections flag themselves when their sources change.

## Riskiest assumption

That the system gives better answers than an agent with the same notes and its own built-in memory, by enough to be worth the setup (a plugin, scheduled jobs, a hook). Kind: value.

How it's tested: the evaluation runs the same questions with the full system, with built-in memory only, and with notes only, scored against an answer key. First pass: 9 of 13 correct with the system, 7 with built-in memory, 5 with notes only (one run per task). Repeated run (2026-12-14, 3 runs per task, 18 tasks): 13.0 with the system, 8.7 with built-in memory, 11.8 with notes only. Those first two runs leaked the real vault into every setup and don't count. Run 3 (2026-12-20, isolated, 26 tasks): notes only 13.2, the upkeep half alone 19.0, the full system 19.8; the upkeep half is a clear gain and the read side isn't, so the read side was cut from `AGENTS.md`. See [`evaluation.md`](evaluation.md).

Second assumption, for other users: that a new user can get from clone to a working daily loop without help. Kind: feasibility.

## Kill criteria

- If repeated evaluation runs show no clear gain over built-in memory, stop adding features and cut Cairn down to the parts that did help (likely the edit checker and the index).
- If a new user can't reach a working board, index and `now.md` in about 30 minutes, fix setup before adding anything else.
- If the owner stops using the board or the weekly card for a month, find out why before building more on top of them.

## Out of scope

- Teams and shared vaults; a hosted service; a mobile app of its own.
- Paid API calls.
- Rewriting the owner's own writing.
- A growth game, which stays optional and outside Cairn.
