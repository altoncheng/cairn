#!/usr/bin/env python3
"""Route tagged cards out of the task board's inbox column.

Run by cron (every 2 hours works well).  `--dry-run` shows what would move, writes nothing.

Tags are defined in the routes file (config "routes", default AI/routes.json;
copy templates/routes.example.json): add a route there, no code change needed.
A tag can sit in the card's title or anywhere in its note:

    [Journal] felt off about work today        -> the journal
    [Growth] finally ran 5k without stopping   -> Growth Log
    [Growth: win] said no to the extra meeting -> Growth Log, logged as "(win) ..."
    [Growth - fail] skipped stretching all week-> Growth Log, logged as "(fail) ..."
    [Dream] the house with too many doors      -> Dreams board, Dream column

A card label does the same job as a bracket tag, so nothing has to go in the
card text: label a card `Journal` (or `Growth`, `Growth: win`, `Dream`) with the
kanban-card-actions plugin. The bracket form still works.
The optional qualifier after ':' or '-' is preserved as a leading (marker) so
wins and failures stay greppable and countable later.

Logged cards go to the vault's .trash after their text is appended; card routes
move the note (not a copy) into the target board's folder and re-stamp it. A
moved card loses the routing label.
"""
import datetime
import json
import os
import re
import sys

sys.dont_write_bytecode = True     # no __pycache__ in a synced vault
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bases_cards as bc  # noqa: E402
from okf_common import cfg, rel  # noqa: E402

BASE_DIR = bc.VAULT
GOALS_DIR = os.path.join(BASE_DIR, rel(cfg("board", "dir")))
GOALS_BOARD = cfg("board", "name")
SOURCE_COLUMN = cfg("board", "inbox_column")
ROUTES_FILE = os.path.join(BASE_DIR, rel(cfg("routes")))

DRY_RUN = "--dry-run" in sys.argv


def load_routes():
    cfg = json.load(open(ROUTES_FILE, encoding="utf-8"))["routes"]
    alias = {}
    for key, spec in cfg.items():
        alias[key.lower()] = key
        for a in spec.get("aliases", []):
            alias[a.lower()] = key
    # longest first so [dreams] wins over [dream]
    names = "|".join(re.escape(a) for a in sorted(alias, key=len, reverse=True))
    pattern = re.compile(r"\[\s*(" + names + r")\s*(?:[:\-]\s*([^\]]*?))?\s*\]", re.IGNORECASE)
    return cfg, pattern, alias


def clean(text, tag):
    return re.sub(r"[ \t]{2,}", " ", tag.sub("", text)).strip()


def split_card(card, tag):
    """(head, rest): the card's one-line text and its remaining note lines, with
    the routing tag removed from both. An unrenamed "Untitled" card takes its
    head from the first line of its note."""
    title = "" if bc.UNTITLED.match(card.title) else clean(card.title, tag)
    lines = [l.rstrip() for l in card.body.split("\n")]
    lines = [clean(l, tag) if tag.search(l) else l for l in lines]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not title and lines:
        title = lines.pop(0).strip()
    # cards converted from the old board keep a truncated title's full first line
    # as the first body line — don't log it twice
    stem = re.sub(r" \(\d+\)$", "", title).rstrip(".…")  # "Name (2)" from a name clash
    if lines and stem and lines[0].strip().startswith(stem):
        title = lines.pop(0).strip()
    elif lines and title.endswith("…"):
        # Goals titles hold the whole card joined with " · " and, when too long for
        # a file name, end in "…" with the full text kept in the note: log the note
        squash = lambda s: re.sub(r"[\W_]+", "", s.lower())
        if squash(" ".join(lines)).startswith(squash(stem)):
            title = lines.pop(0).strip()
    while lines and not lines[0].strip():
        lines.pop(0)
    return title, lines


def log_entry(head, rest, qualifier):
    """Same shape the old board produced: '- text' plus indented continuation."""
    out = [("- (%s) %s" % (qualifier, head)) if qualifier else ("- " + head)]
    out += ["\t" + l.strip() for l in rest if l.strip()]
    return out


def seed(spec):
    fm = spec.get("frontmatter")
    title = "# " + os.path.splitext(os.path.basename(spec["file"]))[0]
    if not fm:
        return title + "\n"
    out = ["---"]
    for k, v in fm.items():
        if isinstance(v, list):
            out.append("%s:" % k)
            out += ["  - %s" % x for x in v]
        else:
            out.append("%s: %s" % (k, v))
    out += ["---", "", title, ""]
    return "\n".join(out) + "\n"


def append_entries(path, spec, entries, today):
    """Append under today's date heading, creating the heading only if absent."""
    if not os.path.exists(path):
        if not spec.get("create_if_missing"):
            print("  destination missing, skipping: %s" % spec["file"], file=sys.stderr)
            return None
        text = seed(spec)
    else:
        text = open(path, encoding="utf-8").read()

    # match the correct form and both legacy bulleted forms, anywhere in the file
    heading_re = re.compile(r"^[ \t]*(?:[-*+][ \t]+)?#{1,6}[ \t]+"
                            + re.escape(today) + r"[ \t]*$", re.M)
    parts = [text.rstrip("\n")]
    if not heading_re.search(text):
        parts += ["", "## %s" % today]
    parts.append("")
    parts += entries
    return "\n".join(parts) + "\n"


def main():
    if not os.path.isdir(GOALS_DIR):
        print("Task board folder missing: %s" % GOALS_DIR, file=sys.stderr)
        return 1
    cfg, TAG, ALIAS = load_routes()

    routed = {}                       # route name -> [(card, head, rest, qualifier)]
    for card in bc.cards(GOALS_DIR, GOALS_BOARD):
        if card.get("status") != SOURCE_COLUMN:
            continue
        m = TAG.search(card.title) or TAG.search(card.body)
        label = None
        if not m:
            label = next((l for l in card.labels() if TAG.fullmatch("[%s]" % l)), None)
            if not label:
                continue
            m = TAG.fullmatch("[%s]" % label)
        head, rest = split_card(card, TAG)
        if not head and not rest:
            continue                  # a bare "[Journal]" card with nothing in it yet
        routed.setdefault(ALIAS[m.group(1).lower()], []).append(
            (card, head, rest, (m.group(2) or "").strip()))
        if label:
            card.set_labels([l for l in card.labels() if l != label])

    if not routed:
        print("Nothing tagged for routing.")
        return 0

    today = datetime.datetime.now().strftime("%m/%d/%Y")

    # build every destination first; only write once all of them succeed
    log_writes, card_moves = [], []
    for name, items in routed.items():
        spec = cfg[name]
        fmt = spec.get("format")
        if fmt == "log":
            path = os.path.join(BASE_DIR, spec["file"])
            entries = [l for c, h, r, q in items for l in log_entry(h, r, q)]
            text = append_entries(path, spec, entries, today)
            if text is None:
                print("REFUSING TO WRITE: route '%s' has no destination." % name, file=sys.stderr)
                return 1
            log_writes.append((path, text, name, items))
        elif fmt == "card":
            folder = os.path.join(BASE_DIR, spec["folder"])
            if not os.path.isdir(folder):
                print("REFUSING TO WRITE: route '%s' folder missing: %s" % (name, spec["folder"]),
                      file=sys.stderr)
                return 1
            column = [c for c in bc.cards(folder, spec["board"]) if c.get("status") == spec["column"]]
            for (card, head, rest, q), pos in zip(items, bc.top_position(column, len(items))):
                card_moves.append((card, head, rest, q, folder, spec, pos, name))
        else:
            print("REFUSING TO WRITE: route '%s' has unknown format %r." % (name, fmt), file=sys.stderr)
            return 1

    if DRY_RUN:
        for path, _, name, items in log_writes:
            print("[dry run] %d card(s) -> %s: %s" % (len(items), name, os.path.relpath(path, BASE_DIR)))
            for c, h, r, q in items[:4]:
                print("      " + log_entry(h, r, q)[0][:100])
        for card, head, rest, q, folder, spec, pos, name in card_moves:
            print("[dry run] card -> %s / %s (position %s): %s" % (spec["board"], spec["column"], pos, head[:80]))
        return 0

    # destinations first, then remove the sources: a crash in between duplicates
    # (recoverable) rather than loses
    for path, text, _, _ in log_writes:
        bc.atomic_write(path, text)
    for _, _, _, items in log_writes:
        for card, _, _, _ in items:
            bc.trash(card.path)
    for card, head, rest, q, folder, spec, pos, name in card_moves:
        title = ("(%s) %s" % (q, head)) if q else head
        card.set("status", spec["column"])
        card.set("position", pos)
        card.set("board", spec["board"])
        card.body = ("\n".join(rest) + "\n") if rest else ""
        dest = bc.free_path(folder, title[:100])
        card.save(dest)
        if os.path.abspath(dest) != os.path.abspath(card.path):
            os.unlink(card.path)      # the note now lives at dest

    moved = ["%d to %s" % (len(i), n) for _, _, n, i in log_writes]
    moved += ["1 to %s" % m[7] for m in card_moves]
    print("Moved " + ", ".join(moved) + " on %s." % today)
    return 0


if __name__ == "__main__":
    sys.exit(main())
