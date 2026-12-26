"""Read and write Obsidian Bases kanban cards (one Markdown note per card).

Used by okf_file_thoughts.py. Standard library only,
Python 3.10+, standard library only (no PyYAML needed).

Card layout, as written by the Kanban to Bases plugin and by the Bases "+ New"
button:

    ---
    status: Next actions      <- column (the base groups by this)
    position: 3               <- order within the column (the base sorts by this)
    done: false               <- the old checkbox
    board: Tasks              <- which base shows the card (the base filters on this)
    ---
    optional body text

The card's title is the file name. Frontmatter edits are line-level and only touch
the keys asked for, so anything else (tags lists, extra properties) survives.
"""
import os
import re
import shutil
import time

import okf_common  # noqa: E402
from okf_common import VAULT_PATH as VAULT
TRASH = os.path.join(VAULT, ".trash")       # Obsidian's own trash folder

_KEY = re.compile(r"^([A-Za-z_][\w -]*?)[ \t]*:(?:[ \t]+(.*?))?[ \t]*$")
# Bases names untouched new cards "Untitled", "Untitled 1", ...
UNTITLED = re.compile(r"^Untitled(?: \d+)?$")


def atomic_write(path, text):
    """Temp file in the same directory, then rename. A crash leaves the original
    intact rather than a half-written file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    okf_common.atomic_write(path, text)


def _scalar(raw):
    if raw is None or raw == "" or raw == "~" or raw == "null":
        return None
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return raw[1:-1].replace("''", "'")
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        return raw[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    low = raw.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if re.match(r"^-?\d+(?:\.\d+)?$", raw):
        return float(raw) if "." in raw else int(raw)
    return raw


def quote(value):
    """YAML scalar for the handful of values these scripts write."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    s = str(value)
    if re.match(r"^[A-Za-z][\w ()/&.,+!?'-]*$", s) and s.lower() not in (
            "true", "false", "yes", "no", "on", "off", "null", "y", "n") and s == s.strip():
        return s
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


class Card(object):
    def __init__(self, path):
        self.path = path
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.read_text = text           # what save() expects still to be on disk
        self.fm_lines, self.body = [], text
        if text.startswith("---\n"):
            end = text.find("\n---", 3)
            if end != -1:
                self.fm_lines = text[4:end].split("\n") if end > 3 else []
                rest = text[end + 4:]
                self.body = rest[1:] if rest.startswith("\n") else rest
        self.props = {}
        for line in self.fm_lines:
            m = _KEY.match(line)
            if m and not line[:1].isspace():
                self.props[m.group(1)] = _scalar(m.group(2))

    @property
    def title(self):
        return os.path.splitext(os.path.basename(self.path))[0]

    def get(self, key, default=None):
        return self.props.get(key, default)

    def set(self, key, value):
        """Replace a top-level key in place (dropping any indented block under
        it), or append it."""
        out, i, done = [], 0, False
        while i < len(self.fm_lines):
            line = self.fm_lines[i]
            m = _KEY.match(line)
            if m and not line[:1].isspace() and m.group(1) == key:
                out.append("%s: %s" % (key, quote(value)))
                done = True
                i += 1
                while i < len(self.fm_lines) and self.fm_lines[i][:1] in (" ", "\t", "-"):
                    i += 1
                continue
            out.append(line)
            i += 1
        if not done:
            out.append("%s: %s" % (key, quote(value)))
        self.fm_lines = out
        self.props[key] = value

    def labels(self):
        """The card's labels as a list, from either YAML form the plugin and
        Obsidian write: a block list (`labels:` then `  - A` lines) or an inline
        list (`labels: [A, B]`). A bare scalar counts as one label."""
        out, inside = [], False
        for line in self.fm_lines:
            m = _KEY.match(line)
            if m and not line[:1].isspace():
                if inside:
                    break
                if m.group(1) != "labels":
                    continue
                raw = (m.group(2) or "").strip()
                if raw.startswith("[") and raw.endswith("]"):
                    return [_scalar(x.strip()) for x in raw[1:-1].split(",") if x.strip()]
                if raw:
                    return [_scalar(raw)]
                inside = True
            elif inside:
                item = re.match(r"^\s*-\s+(.*?)\s*$", line)
                if item:
                    out.append(_scalar(item.group(1)))
                elif line.strip():
                    break
        return [str(x) for x in out if x is not None]

    def set_labels(self, labels):
        """Write labels as a block list, or remove the key when empty."""
        self.set("labels", "")
        i = next(n for n, l in enumerate(self.fm_lines) if l.startswith("labels:"))
        if labels:
            self.fm_lines[i:i + 1] = ["labels:"] + ["  - %s" % quote(l) for l in labels]
        else:
            del self.fm_lines[i]
        self.props["labels"] = None

    def render(self):
        return "---\n" + "\n".join(self.fm_lines) + "\n---\n" + self.body

    def save(self, path=None):
        """Write the card. Saving in place writes only if the file still holds what was
        read (specs/one-writer.md): returns False, writing nothing, if someone edited
        it meanwhile. Saving to another path writes unconditionally."""
        if path and path != self.path:
            atomic_write(path, self.render())
            return True
        if not okf_common.write_if_unchanged(self.path, self.read_text, self.render()):
            return False
        self.read_text = self.render()
        return True


def new_card(folder, title, props, body=""):
    """Create a card note; refuses to overwrite. Returns its path."""
    path = os.path.join(folder, safe_name(title) + ".md")
    if os.path.exists(path):
        raise FileExistsError(path)
    lines = ["%s: %s" % (k, quote(v)) for k, v in props.items()]
    atomic_write(path, "---\n" + "\n".join(lines) + "\n---\n" + body)
    return path


def safe_name(title):
    """File-name-safe card title: Obsidian forbids \\ / : on macOS and
    * ? < > \" also on iOS/Windows."""
    name = re.sub(r'[\\/]', "-", title)
    name = re.sub(r'[:*?<>"|]', " ", name)
    return re.sub(r"\s+", " ", name).strip().strip(".") or "Untitled"


def free_path(folder, title):
    """First unused '<title>.md', '<title> (2).md', ... in folder."""
    base = safe_name(title)
    path, n = os.path.join(folder, base + ".md"), 2
    while os.path.exists(path):
        path = os.path.join(folder, "%s (%d).md" % (base, n))
        n += 1
    return path


def cards(folder, board):
    """Every card note in folder that belongs to board. A file that can't be read is skipped."""
    if not os.path.isdir(folder):
        return []
    out = []
    for name in sorted(os.listdir(folder)):
        if name.endswith(".md") and not name.startswith("."):
            try:
                c = Card(os.path.join(folder, name))
            except (OSError, UnicodeDecodeError):
                continue
            if c.get("board") == board:
                out.append(c)
    return out


def top_position(cards_in_column, n=1):
    """Positions for n cards placed above everything already in the column."""
    nums = [c.get("position") for c in cards_in_column
            if isinstance(c.get("position"), (int, float)) and not isinstance(c.get("position"), bool)]
    first = int(min(nums)) - n if nums else 1
    return list(range(first, first + n))


def trash(path):
    """Move a note into the vault's .trash folder (Obsidian's "Move to Obsidian
    trash"), never a hard delete. Recoverable from Obsidian or Finder."""
    os.makedirs(TRASH, exist_ok=True)
    dest = os.path.join(TRASH, os.path.basename(path))
    if os.path.exists(dest):
        stem, ext = os.path.splitext(os.path.basename(path))
        dest = os.path.join(TRASH, "%s %s%s" % (stem, time.strftime("%Y%m%d-%H%M%S"), ext))
    shutil.move(path, dest)
    return dest


def clean(text, tag):
    return re.sub(r"[ \t]{2,}", " ", tag.sub("", text)).strip()


def split_card(card, tag):
    """(head, rest): the card's one-line text and its remaining note lines, with
    the given tag removed from both. An unrenamed "Untitled" card takes its
    head from the first line of its note."""
    title = "" if UNTITLED.match(card.title) else clean(card.title, tag)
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
