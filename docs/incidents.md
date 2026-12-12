# Incidents

What went wrong while building and running this system, and the rule or code each failure left behind. Most of the odd-looking choices in Cairn trace back to one of these.

### The sync service copied the index to every device
The first version kept its SQLite index and caches inside the vault. The sync client dutifully copied 100 MB+ of regenerable data to every phone and laptop, and the vault's full text sat in a path a git repo could pick up.
**Left behind:** all derived data lives in a per-user data folder outside the vault. Same for the guard's baseline copies.

### The indexer ran for weeks without AI, and nobody knew
Under cron, the environment loader looked for `.env` in the current directory, which cron sets to `$HOME`. Every run quietly fell back to "no key" mode.
**Left behind:** the `.env` path is absolute (beside the scripts), and every run writes a health line at the top of `log.md` that says whether descriptions are on. Agents read it at boot.

### A frontmatter parser missed real frontmatter
A regex required a newline after the closing `---`, so notes whose frontmatter ended the file were treated as having none.
**Left behind:** one shared parser (`okf_common.extract_frontmatter`) used by every script, with tests for the edge cases.

### The edit checker blamed the owner for their own writing
The guard first checked the whole vault strictly after every agent edit. But people edit their notes all day from other devices, so every agent edit reported damage it didn't cause, and the same alert fired again and again until it meant nothing.
**Left behind:** target mode. Only files the agent just wrote are checked strictly; drift anywhere else is the owner's, absorbed into the baseline with the old copy kept and the change logged. Pure additions inside a note never count as damage.

### Edits made with shell commands slipped past the checker
The hook only fired for the agent's file-editing tools. An edit made with `sed` or a script went unchecked, and the next ordinary edit absorbed it as if the owner had made it.
**Left behind:** the hook also runs before and after every shell command, and checks every watched note changed in between. All files one command touched are checked in one run, so none of them is absorbed while another is checked.

### The baseline vanished
The first baseline lived in `/tmp` and was cleared. Git couldn't stand in, because the vault's repo deliberately tracked only a few folders.
**Left behind:** the baseline lives in the data folder, and the docs say plainly that it protects from the moment it's taken; it can't audit earlier edits.

### Moving a folder silently turned off an exclusion
A board's note was excluded from checks by its full path. The owner moved it into a subfolder, and the exclusion stopped matching without any error.
**Left behind:** exclusions match by file name, and card folders are recognized by their layout (`<Board>/` beside `<Board>.base`), so new and moved boards are covered automatically.

### "Halo 3" is not a conflict copy
Sync clients name conflict copies `Note 2.md`. But real titles end in numbers too ("Halo 3", "Rush Hour 3").
**Left behind:** numbered files are only moved inside the Obsidian config folders, where they are always debris. Elsewhere a numbered twin with identical bytes is reported, never moved.

### Two devices fought over one config folder
When one device's "override config folder" setting reset, two devices wrote the same settings files, and over a hundred conflict copies piled up in a day, with boards broken on one of them. A desktop-only plugin then landed in the shared plugin list and hung the phone on startup.
**Left behind:** `okf_sync_tidy.py` moves settings conflict copies out (never deletes them), warns when they pile up, and warns when a device-only plugin shows up in the shared list. The warnings reach the agent through `now.md`.

### Long card titles stalled sync on Windows
A card's text is its file name. Dozens of long thoughts became file names past the Windows path limit, and the sync client stalled on them.
**Left behind:** a warning for any vault path over 175 characters, and the habit of putting long text in the card's note, not its title.

### "What's on my plate" missed two appointments
An evaluation asked the agent about the week ahead. It answered from the board and missed two appointments that only working memory mentioned.
**Left behind:** a "Coming up" section in working memory (`- YYYY-MM-DD: what`) that `now.md` lists for the next 14 days, flagging past items for removal.

### Git commits recorded only a few files
A repo inside a synced folder had its index file truncated by the sync client, so several commits recorded only one to three files.
**Left behind:** code repos live outside synced folders (the project template and `new_project.py` enforce it), and the public repo was started fresh rather than cleaned up from the private one.

### Accepting a deleted note crashed the checker
Accepting a note that had been deliberately moved or deleted tried to copy a file that no longer existed.
**Left behind:** accepting a missing note drops its baseline copy, with a test.

### Memory written in one tool stayed in that tool
Agent tools each keep their own private memory. Facts learned in one were unknown to the others and to other devices.
**Left behind:** the write-through rule. Durable facts go into `working_memory.md` in the vault, with sources and a review period, and the indexer flags sections that go stale.
