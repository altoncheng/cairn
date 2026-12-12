#!/usr/bin/env python3
"""
okf_mind_review.py: what's new for the monthly Mind State review.

The journal and the "who I am" note (config growth.lessons, optional) change every
week, so the review reads only what's new since the last one instead of tens of
thousands of words:

  python3 okf_mind_review.py            print new journal entries and the Life Lessons diff
  python3 okf_mind_review.py --done     after the review is written: move the bookmark to
                                        today and snapshot Life Lessons for next time
  python3 okf_mind_review.py --status   show the bookmark only

Journal entries are the "## MM/DD/YYYY" (or "* ## MM/DD/YYYY") sections of
the journal (config journal.file) and its archives (journal.archives), so entries archived since the last
review are still found. An entry counts once its date is after the bookmark.

State lives outside the vault, beside the other derived data:
  <data dir>/mind-review/state.json         {"journal_through": "YYYY-MM-DD", "lessons_snapshot": ..., "last_review": ...}
  <data dir>/mind-review/life_lessons_<date>.md

The skill that uses this is mind_state_review. Standard library only.
"""
import datetime
import difflib
import glob
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from okf_common import VAULT_PATH, DATA_DIR, cfg  # noqa: E402

JOURNAL = cfg("journal", "file")
ARCHIVES = cfg("journal", "archives")
LESSONS = cfg("growth", "lessons")      # "" = no lessons note; the diff is skipped
STATE_DIR = "mind-review"
DATE = re.compile(r"^(?:\*\s*)?##\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*$")


def entries(text):
    """[(date, text)] for each dated section, in file order."""
    out, cur, buf = [], None, []
    for line in text.splitlines():
        m = DATE.match(line.strip())
        if m:
            if cur:
                out.append((cur, "\n".join(buf).strip()))
            month, day, year = (int(g) for g in m.groups())
            try:
                cur = datetime.date(year, month, day)
            except ValueError:
                cur = None
            buf = [line] if cur else []
        elif cur:
            buf.append(line)
    if cur:
        out.append((cur, "\n".join(buf).strip()))
    return out


def new_entries(vault, after):
    """Entries dated after `after`, from the journal and every archive, oldest first, deduplicated."""
    seen, out = set(), []
    paths = [os.path.join(vault, JOURNAL)] + sorted(glob.glob(os.path.join(vault, ARCHIVES, "*.md")))
    for path in paths:
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        for d, body in entries(text):
            key = (d, body)
            if d > after and key not in seen:
                seen.add(key)
                out.append((d, body))
    out.sort(key=lambda e: e[0])
    return out


def state_path(data_dir):
    return os.path.join(data_dir, STATE_DIR, "state.json")


def load_state(data_dir):
    try:
        with open(state_path(data_dir), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def lessons_diff(vault, data_dir, state):
    """Added and changed lines in Life Lessons since the last snapshot (unified diff, no removals noise)."""
    snap = state.get("lessons_snapshot")
    if not LESSONS:
        return None
    try:
        with open(os.path.join(vault, LESSONS), encoding="utf-8") as fh:
            now = fh.read().splitlines()
    except OSError:
        return None
    if not snap:
        return None
    try:
        with open(os.path.join(data_dir, STATE_DIR, snap), encoding="utf-8") as fh:
            old = fh.read().splitlines()
    except OSError:
        return None
    out = []
    for line in difflib.unified_diff(old, now, "last review", "now", n=1, lineterm=""):
        if line.startswith(("---", "+++")):
            continue
        out.append(line)
    return "\n".join(out)


def mark_done(vault, data_dir, today):
    os.makedirs(os.path.join(data_dir, STATE_DIR), exist_ok=True)
    snap = "life_lessons_%s.md" % today.isoformat()
    src = os.path.join(vault, LESSONS) if LESSONS else ""
    if src and os.path.isfile(src):
        shutil.copyfile(src, os.path.join(data_dir, STATE_DIR, snap))
    state = load_state(data_dir)
    old_snap = state.get("lessons_snapshot")
    state.update({"journal_through": today.isoformat(), "lessons_snapshot": snap,
                  "last_review": today.isoformat()})
    with open(state_path(data_dir), "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=1)
    if old_snap and old_snap != snap:                 # keep only the latest snapshot
        try:
            os.remove(os.path.join(data_dir, STATE_DIR, old_snap))
        except OSError:
            pass
    return state


def report(vault, data_dir):
    state = load_state(data_dir)
    through = datetime.date.fromisoformat(state.get("journal_through", "1900-01-01"))
    new = new_entries(vault, through)
    since = "the start" if through.year < 1950 else through.isoformat()
    lines = ["# New since %s (last review: %s)" % (since, state.get("last_review") or "never"), ""]
    words = sum(len(b.split()) for _, b in new)
    lines.append("## Journal: %d entries, %d words" % (len(new), words))
    lines.extend(b + "\n" for _, b in new)
    diff = lessons_diff(vault, data_dir, state)
    lines.append("## Life Lessons changes")
    if diff is None:
        lines.append("(no snapshot yet: the first --done sets the baseline)")
    elif not diff.strip():
        lines.append("(no changes)")
    else:
        lines.append(diff)
    return "\n".join(lines), state


def main():
    today = datetime.date.today()
    if "--done" in sys.argv:
        s = mark_done(VAULT_PATH, DATA_DIR, today)
        print("bookmark moved to %s; Life Lessons snapshot %s" % (s["journal_through"], s["lessons_snapshot"]))
        return
    text, state = report(VAULT_PATH, DATA_DIR)
    if "--status" in sys.argv:
        print(json.dumps(state or {"journal_through": "none yet: the first review reads every entry"}, indent=1))
        return
    print(text)


if __name__ == "__main__":
    main()
