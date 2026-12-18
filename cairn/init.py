#!/usr/bin/env python3
"""Set up a vault for Cairn: copy the starter notes in, write the config, print next steps.

  python3 cairn/init.py ~/Documents/MyVault            new or existing vault
  python3 cairn/init.py ~/Documents/MyVault --dry-run  show what would be written

Safe on a vault you already use: it only creates files that don't exist and never
overwrites or deletes anything. Run it again any time to add starter files you removed.

What it writes:
  - the starter notes from templates/vault/ (AGENTS.md, AI/ memory and skills, the
    task board, the journal, Goals, Traits, Where Things Go), each only if missing
  - <vault>/AI/okf.config.json, from okf.config.example.json, if missing
  - <vault>/.claude/settings.json with the vault guard hooks, if that file is missing

Then it prints the commands to take the guard's first baseline, run the indexer
once, and schedule it. It schedules nothing itself.
"""
import datetime
import json
import os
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


def stamps(today, config=None):
    """Values for the {{...}} placeholders in the starter notes."""
    nxt = lambda wd: today + datetime.timedelta(days=(wd - today.weekday()) % 7 or 7)
    month = datetime.date(today.year + today.month // 12, today.month % 12 + 1, 1)
    q = (today.month - 1) // 3 * 3 + 4
    quarter = datetime.date(today.year + (q > 12), (q - 1) % 12 + 1, 1)
    return {"{{TODAY}}": today.isoformat(), "{{TODAY_US}}": today.strftime("%m/%d/%Y"),
            "{{NEXT_MONDAY}}": nxt(0).isoformat(), "{{NEXT_SUNDAY}}": nxt(6).isoformat(),
            "{{NEXT_MONTH}}": month.isoformat(), "{{NEXT_QUARTER}}": quarter.isoformat(),
            "{{FILING_MAP}}": (config or vault_config(""))["filing_map"]}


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
    values = stamps(today or datetime.date.today(), vault_config(vault))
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
    values = stamps(today or datetime.date.today(), config)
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
""".format(py=py, h=os.path.join(vault, "AI", "Scripts"), i=os.path.join(HERE, "install.py"), v=vault))
    return 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__)
        sys.exit(2)
    sys.exit(init(args[0], dry_run="--dry-run" in sys.argv))
