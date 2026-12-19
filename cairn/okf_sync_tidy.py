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
   more in 24 hours raises a warning.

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
from okf_common import VAULT_PATH, DATA_DIR, cfg, job_start  # noqa: E402

CONFIG_DIRS = tuple(cfg("sync", "config_dirs"))
NUMBERED = re.compile(r"^(.+) (\d+)(\.[A-Za-z0-9]+)$")
WARN_PER_DAY = 30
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
    """Move `path` under dest_root, keeping its path inside the vault; never overwrite."""
    rel = os.path.relpath(path, vault)
    dest = os.path.join(dest_root, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    base, ext = os.path.splitext(dest)
    n = 1
    while os.path.exists(dest):
        dest = "%s.%d%s" % (base, n, ext)
        n += 1
    shutil.move(path, dest)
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
            if twin and filecmp.cmp(twin, p, shallow=False):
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


def run(vault=VAULT_PATH, data_dir=DATA_DIR, now=None, dry_run=False):
    now = now or datetime.datetime.now()
    status = load_status(data_dir)
    conflicts = config_conflicts(vault)
    dest_root = os.path.join(data_dir, "obsidian-conflicts", now.strftime("%Y-%m-%d"))
    moved = 0
    if not dry_run:
        for p in conflicts:
            move_aside(p, vault, dest_root)
            moved += 1
            time.sleep(PACE)

    # Keep a week of (time, count) so the warning can look at the last 24 hours.
    week_ago = (now - datetime.timedelta(days=7)).isoformat(timespec="minutes")
    log = [e for e in status.get("moves", []) if e[0] >= week_ago]
    if moved:
        log.append([now.isoformat(timespec="minutes"), moved])
    day_ago = (now - datetime.timedelta(days=1)).isoformat(timespec="minutes")
    last_day = sum(n for t, n in log if t >= day_ago) + (len(conflicts) if dry_run else 0)

    warnings = []
    if last_day >= WARN_PER_DAY:
        warnings.append("%d Obsidian settings conflicts in 24h: a device (likely Windows) may be "
                        "writing to .obsidian/; on Windows set Settings > Files and links > "
                        "Override config folder to .obsidian-windows and restart" % last_day)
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
           "conflicts_24h": last_day, "warnings": warnings, "identical_twins": twins,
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
    print("%s %s %d settings conflict copies; %d in 24h; %d identical note twins%s"
          % (stamp, verb, len(conflicts), status["conflicts_24h"], len(status["identical_twins"]),
             "".join("\n  WARNING: " + w for w in status["warnings"])))
    for t in status["identical_twins"]:
        print("  identical twin (not moved): " + t)


if __name__ == "__main__":
    if not job_start("okf_sync_tidy"):
        sys.exit(0)
    main()
