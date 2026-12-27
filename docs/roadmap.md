# Roadmap

Where Cairn is headed, in milestones. Each milestone has a test for when it's done; the work items are rows in [`specs/README.md`](../specs/README.md), sized with the playbook. The [brief](brief.md) says who it's for and what would prove it wrong; the [design](design.md) says how it's built.

**Direction:** first prove Cairn helps, then make it what the owner actually runs every day, then let other people set it up, then improve the daily loop. Each milestone can change the next: if the evaluation says a part doesn't help, it gets cut before anything is built on it.

## Milestone 1: Proven

Show that the system beats an agent with the same notes and its own built-in memory, by enough to be worth the setup. This tests the brief's riskiest assumption, so it comes before any new feature.

- Repeat the evaluation (three runs per task in each condition) and publish `docs/evaluation.md`, saying plainly where the system didn't help. Judge value per token, not tokens alone: cost per correct answer, accuracy against tokens, and reruns with one piece removed at a time, so the context budget knows which instructions earn their tokens. (queue 1)
- ~~A CI job that sets up a fresh vault and runs every script on it. (queue 2)~~ Built 2026-12-15 ([spec](../specs/fresh-setup.md)).
- ~~Pin CI actions to exact versions. (queue 3)~~ Done 2026-12-15, with Dependabot.

**Done when:** the repeated evaluation shows a clear gain over built-in memory, or Cairn is cut down to the parts that did help, as the brief's kill criteria say.

**Evaluation result (2026-12-14):** a clear gain over built-in memory, so Cairn isn't cut; no gain on the held-out tasks, so the next run needs fresh ones. Its lessons became queue 13, 14, 17, 18 and 19, which finish this milestone. See [`evaluation.md`](evaluation.md).

**Run 3 (2026-12-20), the first isolated run:** runs 1 and 2 turned out to have leaked the real vault into every setup, so their comparisons are void. Run 3 found the upkeep half (memory that holds the facts, a small map) clearly beats plain notes (18.0 vs 12.8 of 26), and the read side (routing table, search protocol, index for agents) adds nothing clear, so it was cut. That meets "cut down to the parts that did help". The owner checked the answer keys the same day (2 corrected, verdict unchanged): **Milestone 1 is done.** See [`evaluation.md`](evaluation.md) and design §10.

## Milestone 2: Used every day

Cairn is what the owner's own vault actually runs, so every daily use tests it.

- ~~The owner's vault runs Cairn's scripts instead of its own copies. (queue 4)~~ Cut over 2026-12-15 ([spec](../specs/vault-install.md)); the two-week watch ends 2026-12-29.
- ~~A global instruction layer: one rules file every agent session loads, wherever it starts. (queue 9)~~ Built 2026-12-21 ([spec](../specs/global-rules.md)).
- ~~A tidy vault root: generated files and the filing map placed by config. (queue 10)~~ Done 2026-12-18 (`system_dir`, `filing_map`).
- ~~A context budget: instruction files measured on every run, overruns flagged in the health line. (queue 12)~~ Done 2026-12-15 (`okf_budget.py`).

**Done when:** the owner's vault has run only Cairn code for two weeks, with no lost notes and no fixes made outside the repo.

## Milestone 3: Public 0.1

Other people can set it up without help.

- ~~Publish to GitHub, with the privacy scan's terms set as a secret. (queue 11)~~ Done 2026-12-26.
- ~~Settle the license.~~ Apache 2.0, chosen by the owner 2026-12-26 so that credit travels with copies. Past commits get the same license as the current files.
- ~~Publish from a cleaned history, as a new GitHub repo.~~ Done 2026-12-26. The full-history privacy review (2026-12-26) found no secrets, private addresses or note text, and a few private names and one personal detail; the current files are reworded, and the old wording is removed from past commits at release. A new repo, because the private one's pull requests keep pointing at old commits. Commit ids change, so ids quoted in the docs are updated or dropped then.
- ~~The evaluation summary in the README.~~ Done 2026-12-25, with the README rewritten for the lean setup (agents browse from the map, `now.md` and working memory; the index is for people and scripts).
- ~~A timed run-through of `docs/setup.md` by someone new. (queue 2)~~ Waived by the owner 2026-12-26: people who try it can report problems or send fixes ([CONTRIBUTING.md](../CONTRIBUTING.md)). The automated fresh-setup check still runs on every push.

**Done when:** the public repo is up with its checks passing. **Milestone 3 is done (2026-12-26).** The aim stays that someone new reaches a working board, index and `now.md` in about 30 minutes; setup problems people report come before new features.

## Milestone 4: A better daily loop

Improvements to the journeys people use most, each specced before it's built.

- Inbox sections and a duplicate check for filing thoughts. (queue 5, journey 1)
- A calendar as a scorecard source. (queue 6, journey 3)
- Windows support, run and documented. (queue 7)
- A weekly check-in the agent brings to the owner, and fewer repeating cards. (queue 24, journey 3)
- ~~Safe writes with many writers on a synced vault. (queue 8, journey 5)~~ Done 2026-12-18.

**Done when:** each item's spec is verified.

## Later or maybe

- Make the always-on hub optional: when an agent session starts and `now.md` is stale, refresh it then. The schedule would only be needed for work between sessions, such as filing thoughts sent from the phone. Test how much it slows a session's start first.
- Rename the `okf_*` scripts (everyone's scheduled jobs would change).
- Optional tools for bulk wiki moves and cleaning up imported notes.
- A growth game stays outside Cairn unless the brief changes.

## Open questions that set direction

- **AI descriptions in the public version:** ship them (they need a Claude subscription and `claude setup-token`), or keep the public version mechanical and make AI optional? Decide after Milestone 1 shows how much they matter.
- **Which parts survive the evaluation:** run 3 answered part of this: the memory tiers earn their place and the index, for agents, doesn't. The edit checker and the scorecard haven't been tested on their own.
- **How much setup is too much:** the Obsidian plugin, scheduled jobs and the Claude Code hook are three separate steps. The setup problems people report decide whether any of them should go.
