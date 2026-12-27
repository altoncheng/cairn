# Contributing to Cairn

Bug reports and small fixes are welcome. Cairn is kept up by one person in spare time, so replies may take a while.

## Report a problem

Open an issue with what you ran, what happened and what you expected, plus your operating system and Python version. Setup problems are the most useful reports right now: say which step of [docs/setup.md](docs/setup.md) you were on.

**Don't paste anything private.** Script output can include note titles and file paths from your vault, so replace them first. If you found a security problem, use "Report a vulnerability" in the repo's Security tab instead of an issue.

## Send a fix

1. Fork and clone the repo, then turn on the pre-commit check: `git config core.hooksPath .githooks`. It stops commits that contain home folder paths, email addresses or keys. To catch your own names and note titles too, list them one per line in a `.privacy-terms` file, which git ignores. The scan can't read images, so it blocks any that aren't listed in `.privacy-reviewed`: say in the pull request what a new image shows, and the maintainer checks it and adds it.
2. Write a failing test, then the fix. Tests build throwaway vaults with made-up names; never use a real vault.
3. Run `python3 -m unittest discover -s tests` and `python3 cairn/check_links.py .`
4. Open a pull request that says what was wrong and how you checked the fix. If an AI agent wrote it, say so, and read the change yourself first.

By sending a fix you agree it's shared under Cairn's license, [Apache 2.0](LICENSE).

A new file is ignored by git until it's added to the allow list in `.gitignore`. That's on purpose.

## Ask first

Open an issue before working on anything that changes:

- shared formats: config keys, note frontmatter, card fields, script flags
- what a script writes, moves or deletes in someone's vault
- the starter vault or project template
- dependencies: scripts use only the standard library, apart from the few exceptions in [docs/design.md](docs/design.md)

People's notes depend on these, so they get a short spec before any code. [AGENTS.md](AGENTS.md) has the full rules, for people and AI agents alike.
