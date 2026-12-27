"""Keep iCloud sync debris out of the vault, and say when a device is on the wrong config folder.

Run by cron every hour; `--dry-run` reports and moves nothing.

1. Settings conflict copies. When two devices write the same Obsidian settings file,
   iCloud keeps both as `<name> N.json` beside `<name>.json` (e.g. `workspace 12.json`).
   In each config folder (config sync.config_dirs; top level and each `plugins/<id>/`)
   these are always sync debris, so they are moved, never deleted, to
   `<data dir>/obsidian-conflicts/<date>/<config folder>/`.

2. Wrong config folder. If one device uses its own config folder (e.g. Windows on
   `.obsidian-windows/`: Settings → Files and links → Override config folder), that
   setting lives on the device and can reset; then two devices fight over `.obsidian/`
   and conflict copies pile up (over 100 in a day, with boards broken). WARN_PER_DAY or
   more in 24 hours raises a warning that names the files the copies came from.

   Routine copies don't count toward it: the window layout (LAYOUT_FILES) in a
   one-device folder, i.e. any config folder but the shared `.obsidian/`. Only that
   device writes there, so the copies are iCloud tripping over Obsidian's quick layout
   saves, not two devices fighting. They are still moved aside, and counted apart.

   A second sign: a plugin only one device should run (e.g. obsidian-git, which can hang
   iOS on load) shows up in the shared plugin list. Any NOT_ON_PHONE plugin in `.obsidian/community-plugins.json`
   raises a warning; the fix is to take it out of that list.

3. Duplicate notes. Outside the config folders a numbered name is usually a real title
   ("Halo 2", "Rush Hour 3"), so notes are never moved. A numbered file whose
   un-numbered twin exists with the very same bytes is only *reported*.

4. Names too long for Windows. Windows paths stop at 260 characters, and the vault sits
   about 65 characters deep there (the user folder, then iCloudDrive, then the vault).
   iCloud for Windows can't save a longer path and stalls on it ("downloading 3 of 3";
   it happened with dozens of cards whose whole text was the file name). Any path inside
   the vault longer than MAX_REL_PATH characters raises a warning; the fix is a shorter
   name, with the full text moved into the note.

The result goes to `<data dir>/sync_status.json`; okf_memory puts warnings in now.md and
the log.md health line, so the next agent session sees them.

Standard library only, Python 3.10+.
"""
import datetime
import filecmp
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from okf_common import VAULT_PATH, DATA_DIR, cfg, run_job  # noqa: E402

CONFIG_DIRS = tuple(cfg("sync", "config_dirs"))
NUMBERED = re.compile(r"^(.+) (\d+)(\.[A-Za-z0-9]+)$")
WARN_PER_DAY = 30
SHARED_DIR = ".obsidian"                              # the folder every device uses by default
LAYOUT_FILES = {"workspace.json", "workspace-mobile.json"}   # window layout, saved on every pane change
STATUS_FILE = "sync_status.json"
NOT_ON_PHONE = tuple(cfg("sync", "not_on_phone"))   # e.g. obsidian-git: hangs iOS, which shares .obsidian/
SKIP_DIRS = {".git", ".trash", ".Trash", "node_modules", "__pycache__", "venv"} | set(CONFIG_DIRS)
MAX_REL_PATH = 175   # vault-relative; leaves room for a ~20-character Windows user name
PACE = 0.06          # seconds between moves, so iCloud isn't flooded


def twin_of(path):
    """The un-numbered file beside `path` (`x 3.json` -> `x.json`), or None."""
    m = NUMBERED.match(os.path.basename(path))
    if not m:
        return None
    twin = os.path.join(os.path.dirname(path), m.group(1) + m.group(3))
    return twin if os.path.isfile(twin) else None


def config_conflicts(vault):
    """Settings conflict copies: `<name> N.json` with `<name>.json` beside it."""
    found = []
    for cfg in CONFIG_DIRS:
        root = os.path.join(vault, cfg)
        dirs = [root]
        plugins = os.path.join(root, "plugins")
        if os.path.isdir(plugins):
            dirs += [os.path.join(plugins, d) for d in sorted(os.listdir(plugins))]
        for d in dirs:
            if not os.path.isdir(d):
                continue
            for name in sorted(os.listdir(d)):
                p = os.path.join(d, name)
                if name.endswith(".json") and os.path.isfile(p) and twin_of(p):
                    found.append(p)
    return found


def move_aside(path, vault, dest_root):
    """Move `path` under dest_root, keeping its path inside the vault; never overwrite.
    Returns None if the file is gone: iCloud may remove a conflict copy at any moment."""
    rel = os.path.relpath(path, vault)
    dest = os.path.join(dest_root, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    base, ext = os.path.splitext(dest)
    n = 1
    while os.path.exists(dest):
        dest = "%s.%d%s" % (base, n, ext)
        n += 1
    try:
        shutil.move(path, dest)
    except FileNotFoundError:
        if os.path.lexists(path):
            raise
        return None
    return dest


def identical_twins(vault):
    """Numbered files outside the config folders whose twin has the same bytes."""
    out = []
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if not NUMBERED.match(name):
                continue
            p = os.path.join(root, name)
            twin = twin_of(p)
            try:
                same = twin and filecmp.cmp(twin, p, shallow=False)
            except FileNotFoundError:       # removed by a sync meanwhile
                same = False
            if same:
                out.append(os.path.relpath(p, vault))
    return sorted(out)


def long_paths(vault, limit=MAX_REL_PATH):
    """Vault-relative paths longer than limit, counted the way Windows counts (UTF-16)."""
    out = []
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__", "venv")]
        for name in files + dirs:
            rel = os.path.relpath(os.path.join(root, name), vault)
            if len(rel.encode("utf-16-le")) // 2 > limit:
                out.append(rel)
    return sorted(out)


def load_status(data_dir):
    try:
        with open(os.path.join(data_dir, STATUS_FILE), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def source_of(path, vault):
    """The file a conflict copy came from, vault-relative: `.obsidian/workspace 7.json`
    -> `.obsidian/workspace.json`."""
    return os.path.relpath(twin_of(path) or path, vault).replace(os.sep, "/")


def is_routine(source):
    folder, name = source.split("/")[0], source.rsplit("/", 1)[-1]
    return folder != SHARED_DIR and name in LAYOUT_FILES


def conflict_warning(by_source):
    """One warning naming where the copies came from, with advice that fits the folder."""
    total = sum(by_source.values())
    top = sorted(by_source.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
    named = ", ".join(("`%s` (%d)" % (s, n)) if s else "earlier copies (%d)" % n for s, n in top)
    folder = top[0][0].split("/")[0]                  # advice fits where most copies came from
    if folder == SHARED_DIR:
        advice = ("a device may be writing to %s/ instead of its own folder: on Windows check "
                  "Settings > Files and links > Override config folder (.obsidian-windows) and restart"
                  % SHARED_DIR)
    elif folder:
        advice = ("only one device should write %s/: check whether more than one device uses it"
                  % folder)
    else:
        advice = "see the moved copies in the data folder's obsidian-conflicts/"
    return "%d Obsidian settings conflicts in 24h, from %s: %s" % (total, named, advice)


def run(vault=VAULT_PATH, data_dir=DATA_DIR, now=None, dry_run=False):
    now = now or datetime.datetime.now()
    status = load_status(data_dir)
    conflicts = config_conflicts(vault)
    dest_root = os.path.join(data_dir, "obsidian-conflicts", now.strftime("%Y-%m-%d"))
    if not dry_run:
        moved = []
        for p in conflicts:
            if move_aside(p, vault, dest_root):
                moved.append(p)
            time.sleep(PACE)
        conflicts = moved
    sources = {}
    for p in conflicts:
        s = source_of(p, vault)
        sources[s] = sources.get(s, 0) + 1

    # Keep a week of [time, count, {source file: count}] so the warning can look at the
    # last 24 hours. Entries from before 2026-12-19 have no breakdown ("earlier copies").
    week_ago = (now - datetime.timedelta(days=7)).isoformat(timespec="minutes")
    log = [e for e in status.get("moves", []) if e[0] >= week_ago]
    entry = [now.isoformat(timespec="minutes"), len(conflicts), sources]
    if conflicts and not dry_run:
        log.append(entry)
    day_ago = (now - datetime.timedelta(days=1)).isoformat(timespec="minutes")
    recent = [e for e in log if e[0] >= day_ago] + ([entry] if dry_run and conflicts else [])
    by_source, routine = {}, 0
    for e in recent:
        breakdown = e[2] if len(e) > 2 else {"": e[1]}
        for s, n in breakdown.items():
            if is_routine(s):
                routine += n
            else:
                by_source[s] = by_source.get(s, 0) + n
    last_day = routine + sum(by_source.values())

    warnings = []
    if sum(by_source.values()) >= WARN_PER_DAY:
        warnings.append(conflict_warning(by_source))
    try:
        with open(os.path.join(vault, ".obsidian", "community-plugins.json"), encoding="utf-8") as fh:
            enabled = json.load(fh)
    except (OSError, ValueError):
        enabled = []
    for pid in NOT_ON_PHONE:
        if pid in enabled:
            warnings.append("%s is enabled in .obsidian/community-plugins.json (Mac and iPhone); "
                            "it is Windows-only and can hang the iPhone: remove it from that list"
                            % pid)
    too_long = long_paths(vault)
    if too_long:
        warnings.append("%d file names too long for iCloud on Windows (over %d characters "
                        "inside the vault), e.g. %s: shorten the name and keep the full text "
                        "in the note" % (len(too_long), MAX_REL_PATH, too_long[0][:80]))
    twins = identical_twins(vault)
    new = {"checked": now.isoformat(timespec="minutes"), "moves": log,
           "conflicts_24h": last_day, "routine_24h": routine, "warnings": warnings, "identical_twins": twins,
           "long_paths": too_long}
    if not dry_run:
        os.makedirs(data_dir, exist_ok=True)
        tmp = os.path.join(data_dir, STATUS_FILE + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(new, fh, indent=1)
        os.replace(tmp, os.path.join(data_dir, STATUS_FILE))
    return new, conflicts


def main():
    dry = "--dry-run" in sys.argv
    status, conflicts = run(dry_run=dry)
    stamp = status["checked"].replace("T", " ")
    verb = "would move" if dry else "moved"
    print("%s %s %d settings conflict copies; %d in 24h (%d routine layout copies); %d identical note twins%s"
          % (stamp, verb, len(conflicts), status["conflicts_24h"], status["routine_24h"],
             len(status["identical_twins"]),
             "".join("\n  WARNING: " + w for w in status["warnings"])))
    for t in status["identical_twins"]:
        print("  identical twin (not moved): " + t)


if __name__ == "__main__":
    sys.exit(run_job("okf_sync_tidy", main))
