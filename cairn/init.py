#!/usr/bin/env python3
"""Set up a vault for Cairn: copy the starter notes in, write the config, print next steps.

  python3 cairn/init.py ~/Documents/MyVault            new or existing vault
  python3 cairn/init.py ~/Documents/MyVault --dry-run  show what would be written
  python3 cairn/init.py ~/Documents/MyVault --link-global [--dry-run]
      link AI/global.md as ~/.claude/CLAUDE.md and ~/.gemini/GEMINI.md, so every agent
      session, in any folder, loads the global rules (specs/global-rules.md)

Safe on a vault you already use: it only creates files that don't exist and never
overwrites or deletes anything. Run it again any time to add starter files you removed.

What it writes:
  - the starter notes from templates/vault/ (AGENTS.md, AI/ memory and skills, the
    task board, the journal, Goals, Traits, Where Things Go), each only if missing
  - <vault>/AI/okf.config.json, from okf.config.example.json, if missing
  - <vault>/.claude/settings.json with the vault guard hooks, if that file is missing

Then it prints the commands to take the guard's first baseline, run the indexer
once, and schedule it. It schedules nothing itself, and a normal run never touches the
home folder: only --link-global does, and it never overwrites a real file there.
"""
import datetime
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TEMPLATE = os.path.join(REPO, "templates", "vault")
EXAMPLE = os.path.join(REPO, "okf.config.example.json")


def config_path(vault):
    """The vault's own config (specs/vault-install.md): it travels with the vault."""
    return os.path.join(vault, "AI", "okf.config.json")
SKIP = {".gitkeep", ".DS_Store"}
MAP_TEMPLATE = "Wiki/Where Things Go.md"   # the filing map; it lands at config "filing_map"


def vault_config(vault):
    """The config this vault will run with: its own file if it has one, else the example."""
    from okf_common import load_config
    own = config_path(vault)
    return load_config(vault, path=own if os.path.isfile(own) else EXAMPLE)


def placed(rel, config):
    """Where a starter file lands in the vault (vault-relative, "/" separators)."""
    return config["filing_map"] if rel == MAP_TEMPLATE else rel


def plan(vault, config=None):
    """[(source or None, destination)] for every template file and folder missing from the vault."""
    config = config or vault_config(vault)
    out = []
    for dp, dn, fn in os.walk(TEMPLATE):
        rel = os.path.relpath(dp, TEMPLATE)
        dst_dir = os.path.normpath(os.path.join(vault, rel))
        if not os.path.isdir(dst_dir):
            out.append((None, dst_dir))
        for f in sorted(fn):
            if f in SKIP:
                continue
            src_rel = os.path.relpath(os.path.join(dp, f), TEMPLATE).replace(os.sep, "/")
            dst = os.path.join(vault, *placed(src_rel, config).split("/"))
            if not os.path.exists(dst):
                out.append((os.path.join(dp, f), dst))
    return out


def stamps(today, config=None, vault=""):
    """Values for the {{...}} placeholders in the starter notes."""
    nxt = lambda wd: today + datetime.timedelta(days=(wd - today.weekday()) % 7 or 7)
    month = datetime.date(today.year + today.month // 12, today.month % 12 + 1, 1)
    q = (today.month - 1) // 3 * 3 + 4
    quarter = datetime.date(today.year + (q > 12), (q - 1) % 12 + 1, 1)
    return {"{{TODAY}}": today.isoformat(), "{{TODAY_US}}": today.strftime("%m/%d/%Y"),
            "{{NEXT_MONDAY}}": nxt(0).isoformat(), "{{NEXT_SUNDAY}}": nxt(6).isoformat(),
            "{{NEXT_MONTH}}": month.isoformat(), "{{NEXT_QUARTER}}": quarter.isoformat(),
            "{{FILING_MAP}}": (config or vault_config(""))["filing_map"],
            "{{VAULT}}": os.path.abspath(vault) if vault else ""}


def copy_note(src, dst, values):
    """Copy a starter file, filling in dates in text files (so nothing starts stale)."""
    if not src.endswith((".md", ".base", ".json")):
        shutil.copy2(src, dst)
        return
    with open(src, encoding="utf-8") as fh:
        text = fh.read()
    for k, v in values.items():
        text = text.replace(k, v)
    with open(dst, "w", encoding="utf-8") as fh:
        fh.write(text)


# Instruction and memory files every vault needs. The indexer restores any that are
# missing on each run (never overwriting); user data (boards, journal) is never
# created there: a feature whose data is missing is skipped instead.
SYSTEM_FILES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "AI/Memory/working_memory.md",
                "AI/Memory/profile_light.md", "AI/Skills/skill_registry.md")


def restore_system_files(vault, today=None):
    """Copy any missing system file from the templates. Returns the paths created."""
    values = stamps(today or datetime.date.today(), vault_config(vault), vault)
    made = []
    for rel in SYSTEM_FILES:
        dst = os.path.join(vault, *rel.split("/"))
        if not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            copy_note(os.path.join(TEMPLATE, *rel.split("/")), dst, values)
            made.append(rel)
    return made


def hook_settings():
    cmd = 'python3 "$CLAUDE_PROJECT_DIR/AI/Scripts/vault_guard.py" --hook'  # the installed copy
    hook = [{"type": "command", "command": cmd, "timeout": 60}]
    return {"hooks": {
        "PreToolUse": [{"matcher": "Bash", "hooks": hook}],
        "PostToolUse": [{"matcher": "Write|Edit|MultiEdit|NotebookEdit|Bash", "hooks": hook}],
    }}


def init(vault, dry_run=False, out=print, today=None):
    vault = os.path.abspath(os.path.expanduser(vault))
    config = vault_config(vault)
    values = stamps(today or datetime.date.today(), config, vault)
    if os.path.exists(vault) and not os.path.isdir(vault):
        out("Not a folder: %s" % vault)
        return 1
    todo = plan(vault, config)
    settings = os.path.join(vault, ".claude", "settings.json")
    write_settings = not os.path.exists(settings)
    config_file = config_path(vault)
    write_config = not os.path.exists(config_file)
    verb = "would create" if dry_run else "created"
    for src, dst in todo:
        if not dry_run:
            if src is None:
                os.makedirs(dst, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                copy_note(src, dst, values)
        if src is not None:
            out("  %s %s" % (verb, os.path.relpath(dst, vault)))
    if write_settings:
        if not dry_run:
            os.makedirs(os.path.dirname(settings), exist_ok=True)
            with open(settings, "w", encoding="utf-8") as fh:
                json.dump(hook_settings(), fh, indent=2)
        out("  %s .claude/settings.json (vault guard hooks)" % verb)
    else:
        out("  kept .claude/settings.json: add the vault guard hooks yourself (see docs/setup.md)")
    if write_config:
        with open(EXAMPLE, encoding="utf-8") as fh:
            config = json.load(fh)
        config = dict((k, v) for k, v in config.items() if k != "_readme")
        if not dry_run:
            os.makedirs(os.path.dirname(config_file), exist_ok=True)
            with open(config_file, "w", encoding="utf-8") as fh:
                json.dump(config, fh, indent=2)
        out("  %s AI/okf.config.json" % verb)
    else:
        out("  kept AI/okf.config.json")
    if dry_run:
        out("\nDry run: nothing was written.")
        return 0
    py = "python3"
    out("""
Done. Next:

1. Install the scripts into the vault (run it again after updating Cairn):
     {py} "{i}" "{v}"
2. Open the vault in Obsidian, turn on the Bases core plugin, and install
   Kanban Card Actions (search GitHub for kanban-card-actions) for the board.
3. Take the vault guard's first baseline:
     {py} "{h}/vault_guard.py" --init
4. Build the index once (optional: `claude setup-token`, then put
   CLAUDE_CODE_OAUTH_TOKEN=... in "{h}/.env" for AI descriptions):
     {py} "{h}/okf_daemon.py"
5. Schedule it (crontab -e), for example:
     0 */6 * * *  {py} "{h}/okf_daemon.py"
     */30 * * * * {py} "{h}/okf_file_thoughts.py"
     0 * * * *    {py} "{h}/okf_sync_tidy.py"
     0 3 1 * *    {py} "{h}/okf_wiki_lint.py"
6. Edit AI/okf.config.json and the starter notes to fit you: AI/Memory/profile_light.md
   first, then Goals and Traits.
7. Optional: load the global rules (AI/global.md) in every Claude Code and Gemini CLI
   session, in any folder, not only in the vault:
     {py} "{me}" "{v}" --link-global
""".format(me=os.path.abspath(__file__), py=py, h=os.path.join(vault, "AI", "Scripts"), i=os.path.join(HERE, "install.py"), v=vault))
    return 0


# Where each agent tool looks for its user-wide rules. Another tool is one line here.
GLOBAL_TARGETS = (os.path.join(".claude", "CLAUDE.md"), os.path.join(".gemini", "GEMINI.md"))
VAULT_LINE = re.compile(r"^\*\*Vault:\*\* `([^`]+)`", re.M)


def add_lines(rel, source):
    """What to add to a rules file of the user's own so it loads the global rules.

    A plain sentence works in every tool. Claude Code also inlines an @ import, but its
    parser ends a path at a space or backslash unless the space is escaped with a backslash, and
    stops at "#", so the import is offered only where it parses. Gemini CLI's imports
    resolve only inside its project root, so it gets the sentence alone.
    """
    shown = source.replace("\\", "/")
    lines = []
    if rel.startswith(".claude") and "#" not in shown:
        lines.append("@" + shown.replace(" ", "\\ "))
    lines.append("At the start of every session, read `%s` and follow it." % shown)
    return lines


def _state(target, source):
    """missing | broken | linked | folder | yours (a real file or a link elsewhere)."""
    if not os.path.lexists(target):
        return "missing"
    if os.path.isdir(target):
        return "folder"
    try:
        os.stat(target)
    except FileNotFoundError:
        return "broken" if os.path.islink(target) else "yours"
    except OSError:
        return "yours"          # can't tell (a locked folder, a drive not mounted): keep it
    try:
        if os.path.samefile(target, source):
            return "linked"
    except OSError:
        pass
    return "yours"


def link_global(vault, home=None, dry_run=False, out=None, windows=None):
    """Link <vault>/AI/global.md into each tool's home rules file (specs/global-rules.md).

    Writes only a missing target or replaces a link whose target is gone (printing where
    it pointed); a real file, a folder, or a link to some other file is left as it is,
    with the lines to add. Never writes tool settings. Returns 1 if any target failed.
    """
    vault = os.path.abspath(os.path.expanduser(vault))
    out = out or print
    home = home or os.path.expanduser("~")
    windows = (os.name == "nt") if windows is None else windows
    source = os.path.join(vault, "AI", "global.md")
    if not os.path.isfile(source):
        out("No %s: nothing linked. Run `python3 \"%s\" \"%s\"` to put the starter back."
            % (source, os.path.abspath(__file__), vault))
        return 1
    with open(source, encoding="utf-8") as fh:
        named = VAULT_LINE.search(fh.read())
    if named and os.path.abspath(os.path.expanduser(named.group(1))) != vault:
        out("Note: %s still names the vault as %s; edit its **Vault:** line to %s."
            % (source, named.group(1), vault))
    code = 0
    would = "would link" if dry_run else "linked"
    if windows:
        out("Windows: symlinks need Developer Mode or admin rights, so nothing was linked.\n"
            "Add these lines to each file (create it if missing):")
        for rel in GLOBAL_TARGETS:
            out("  %s\n%s" % (os.path.join(home, rel),
                              "\n".join("    " + l for l in add_lines(rel, source))))
    for rel in () if windows else GLOBAL_TARGETS:
        target = os.path.join(home, rel)
        state = _state(target, source)
        try:
            if state == "linked":
                out("  %s: already linked" % target)
            elif state == "folder":
                out("  kept %s: it is a folder, so nothing was linked there" % target)
            elif state == "yours":
                out("  kept %s (yours): to load the global rules there too, add:\n%s"
                    % (target, "\n".join("    " + l for l in add_lines(rel, source))))
            elif state == "broken":
                old = os.readlink(target)
                if not dry_run:
                    os.remove(target)
                    os.symlink(source, target)
                out("  %s %s (replaced a broken link to %s)" % (would, target, old))
            else:
                if not dry_run:
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    os.symlink(source, target)
                out("  %s %s -> %s" % (would, target, source))
        except OSError as e:
            out("  could not link %s: %s" % (target, e))
            code = 1
    snippet = json.dumps({"permissions": {"additionalDirectories": [vault]}}, indent=2)
    out("\nClaude Code asks before reading files outside the folder a session started in.\n"
        "To let sessions in any folder read the vault without asking, merge this into\n"
        "%s yourself (Cairn never edits your settings):\n%s"
        % (os.path.join(home, ".claude", "settings.json"), snippet))
    if dry_run:
        out("\nDry run: nothing was written.")
    return code


FLAGS = {"--dry-run", "--link-global"}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    unknown = [a for a in sys.argv[1:] if a.startswith("--") and a not in FLAGS]
    if len(args) != 1 or unknown:
        if unknown:
            print("Unknown option: %s" % " ".join(unknown))
        print(__doc__)
        return 2
    if "--link-global" in sys.argv:
        return link_global(args[0], dry_run="--dry-run" in sys.argv)
    return init(args[0], dry_run="--dry-run" in sys.argv)


if __name__ == "__main__":
    sys.exit(main())
