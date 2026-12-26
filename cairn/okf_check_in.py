#!/usr/bin/env python3
"""The weekly check-in: what the agent runs when it offers one, and when the owner answers.

  python3 okf_check_in.py --offered
      note that it was offered today, so no other session offers it again today
  python3 okf_check_in.py --goal Career --answer act|retarget|letgo --note "the owner's words"
      record the answer in AI/Memory/check_ins.md and archive the open Review Growth cards

A check-in is due while a copy of the weekly card (config scorecard.template) sits in the
board's inbox column and no quarterly card (scorecard.quarterly) does; okf_memory shows that
as one line in now.md. Card text is never changed. Spec: specs/weekly-check-in.md.
Python 3.10+, standard library only.
"""
import argparse
import datetime
import os
import re
import sys

import bases_cards
from okf_common import VAULT_PATH, atomic_write, cfg, rel, write_if_unchanged

BOARD_DIR = rel(cfg("board", "dir"))
INBOX = cfg("board", "inbox_column")
WEEKLY = cfg("scorecard", "template") or cfg("board", "dir") + "/Repeats/Review Growth.md"
QUARTERLY = cfg("scorecard", "quarterly") or cfg("board", "dir") + "/Repeats/Quarterly check-in.md"
RECORD = os.path.join(rel(cfg("memory_dir")), "check_ins.md")
NOW_FILE = os.path.join(rel(cfg("memory_dir")), "now.md")
NOW_HEADING = "## Check-in"              # okf_memory writes the due line under it
ANSWERS = {"act": "act", "retarget": "retarget", "letgo": "let go"}
HEAD = """---
type: Memory
description: "Weekly check-ins: when one was offered and what the owner answered. Written by okf_check_in.py."
tags:
- AI
- memory
---
# Check-ins

"""


def open_copies(vault, template):
    """Cards made from a repeat template that are still in the inbox column, oldest first."""
    name = os.path.splitext(os.path.basename(template))[0]
    link = re.compile(r"(?:^|[/\[])%s(?:\.md)?(?:\||\]|$)" % re.escape(name))
    found = [c for c in bases_cards.cards(os.path.join(vault, BOARD_DIR), cfg("board", "name"))
             if c.get("status") == INBOX and link.search(str(c.get("repeat_of") or ""))]
    return sorted(found, key=lambda c: str(c.get("repeat_date") or ""))


def _read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except FileNotFoundError:
        return None


def _record_text(vault):
    """The record note for reading, or "" when it's missing or can't be read."""
    try:
        return _read(os.path.join(vault, RECORD)) or ""
    except (OSError, UnicodeDecodeError):
        return ""


def recorded_today(vault, today):
    return "\n- %s: " % today.isoformat() in _record_text(vault)


def due_line(vault, today):
    """The now.md line while a check-in is due, or ""."""
    cards = open_copies(vault, WEEKLY)
    if not cards or open_copies(vault, QUARTERLY):
        return ""
    if recorded_today(vault, today):
        return ""
    return ("- Weekly check-in due (card %s): offer it once with skill weekly_review, after the owner's "
            "request is done; never during project work" % (cards[-1].get("repeat_date") or "undated"))


def record(vault, today, text):
    """Add one dated line to the record, creating the note the first time."""
    path = os.path.join(vault, RECORD)
    line = "- %s: %s\n" % (today.isoformat(), " ".join(text.split()))
    old = _read(path)
    if old is None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        atomic_write(path, HEAD + line)
    elif not write_if_unchanged(path, old, old.rstrip("\n") + "\n" + line):
        raise RuntimeError("%s changed while writing; run it again" % RECORD)
    _clear_now(vault)


def _clear_now(vault):
    """Take the due line out of now.md at once: the next rebuild can be hours away, and
    another session would offer the check-in again. If now.md is being rebuilt, leave it."""
    path = os.path.join(vault, NOW_FILE)
    old = _read(path)
    if old and "\n" + NOW_HEADING + "\n" in old:
        new = re.sub(r"(?ms)^%s\n.*?(?=^## |\Z)" % re.escape(NOW_HEADING), "", old)
        write_if_unchanged(path, old, new)


def answer(vault, today, goal, kind, note=""):
    """Record the owner's answer, then archive every open weekly card. Returns their titles.
    Safe to run again after a failure: the same answer isn't recorded twice in a day."""
    cards, done = open_copies(vault, WEEKLY), []
    text = " ".join(("%s: %s%s" % (goal, ANSWERS[kind], ": " + note if note.strip() else "")).split())
    if "\n- %s: %s\n" % (today.isoformat(), text) not in _record_text(vault):
        record(vault, today, text)
    for card in cards:
        card.set("status", "Archive")
        card.set("archived_from", INBOX)
        card.set("archived_on", today.isoformat())
        if card.save():
            done.append(card.title)
        else:
            print("  %s changed meanwhile; not archived" % card.title)
    return done


def main():
    ap = argparse.ArgumentParser(description="Record the weekly check-in.")
    ap.add_argument("--offered", action="store_true", help="it was offered today")
    ap.add_argument("--goal", help="the goal the answer is about")
    ap.add_argument("--answer", choices=sorted(ANSWERS))
    ap.add_argument("--note", default="", help="the owner's words, short")
    a = ap.parse_args()
    today = datetime.date.today()
    if a.offered and not (a.goal or a.answer):
        if recorded_today(VAULT_PATH, today):
            print("already offered or answered today: don't offer it again")
            return 1
        record(VAULT_PATH, today, "offered")
        print("offered: noted for today")
        return 0
    if not ((a.goal or "").strip() and a.answer) or a.offered:
        ap.error("give --offered, or both --goal and --answer")
    done = answer(VAULT_PATH, today, a.goal, a.answer, a.note)
    print("recorded; archived %d card(s)%s" % (len(done), ": " + ", ".join(done) if done else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
