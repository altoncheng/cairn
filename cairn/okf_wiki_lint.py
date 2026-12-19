"""Monthly wiki health check: a tick-list of things to fix, never an automatic edit.

Run by cron on the 1st of each month (`--dry-run` prints and writes nothing). It writes
`AI/Memory/wiki_health.md` (generated, don't edit) and `<data dir>/wiki_health.json`,
whose counts okf_memory puts in now.md. The monthly "Wiki health check" repeat card on
the task board points you at the report.

Checks, over the notes in Wiki/ (Kanban card folders excluded):
  Broken links   [[Folder/Target]] with a path that matches no file: usually a note
                 that was moved or renamed. Listed one by one.
  Unwritten      [[Target]] by bare name that matches no file. Mostly concept links
                 left by imports ([[Communication]], [[Google]]: well over a thousand
                 in a real vault, hundreds in one note), so only counted per note.
  Empty notes    a body with nothing but headings, links and whitespace.
  Orphans        notes in 1-Projects or 2-Areas that no note links to (3-Resources is
                 reference material and left out, 2026-12-09).
                 Only counted and sampled: hundreds came from the Google Drive import,
                 and many are fine as stand-alone reference. Links from generated files
                 (index.md, log.md, AI/Memory/now.md, this report) don't count.
  Stale memory   working_memory.md sections past their review date (okf_memory).

Design: docs/design.md (wiki health).
Standard library only (Python 3.10+).
"""
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from okf_common import VAULT_PATH, DATA_DIR, extract_frontmatter, is_card_dir, cfg, rel, has_data_uris, job_start  # noqa: E402
import okf_memory  # noqa: E402

REPORT = os.path.join(rel(cfg("memory_dir")), "wiki_health.md")
STATUS_FILE = "wiki_health.json"
# Resources are reference notes that usually stand alone, and the AI finds notes through the
# DB and their descriptions, not links; an unlinked project or area note is the one that gets lost.
ORPHAN_ROOTS = tuple(cfg("lint", "orphan_roots"))
SKIP_DIRS = {".git", ".trash", ".Trash", ".obsidian", ".obsidian-windows", "node_modules",
             "__pycache__", "venv"}
LINK = re.compile(r"!?\[\[([^\]|#^]*)(?:[#^][^\]|]*)?(?:\|[^\]]*)?\]\]")
FENCE = re.compile(r"```.*?```", re.S)
INLINE_CODE = re.compile(r"`[^`\n]*`")
LIST_CAP = 40        # items per section in the report
GENERATED = {cfg("system_dir") + "/" + n for n in ("index.md", "log.md", "log_archive.md")} | {
    cfg("memory_dir") + "/now.md", REPORT.replace(os.sep, "/")}
ROUTES = cfg("lint", "routes_file")


def vault_files(vault):
    """Every file's vault-relative path, plus the Markdown notes outside card folders."""
    files, notes, card_roots = [], [], []
    for root, dirs, names in os.walk(vault):           # top-down, so parents come first
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        if root != vault and is_card_dir(root):
            card_roots.append(root + os.sep)
        in_cards = any((root + os.sep).startswith(c) for c in card_roots)
        for n in sorted(names):
            rel = os.path.relpath(os.path.join(root, n), vault).replace(os.sep, "/")
            files.append(rel)
            if n.endswith(".md") and not in_cards:
                notes.append(rel)
    return files, notes


def resolver(files):
    """target -> True if Obsidian would find it: a vault path (with or without .md)
    or a bare file name anywhere, case-insensitively."""
    paths = {f.lower() for f in files}
    names = set()
    for f in files:
        base = f.rsplit("/", 1)[-1].lower()
        names.add(base)
        if base.endswith(".md"):
            names.add(base[:-3])
    def exists(target):
        t = target.strip().replace("\\", "/").lstrip("/").lower()
        if not t:
            return True               # [[#heading]]: a link inside the same note
        if t in paths or t + ".md" in paths:
            return True
        return t.rsplit("/", 1)[-1] in names
    return exists


def links_in(text):
    text = INLINE_CODE.sub("", FENCE.sub("", text))
    return [m.group(1) for m in LINK.finditer(text)]


def is_empty(body):
    rest = LINK.sub("", body)
    rest = "\n".join(l for l in rest.splitlines() if not l.lstrip().startswith("#"))
    return not re.sub(r"[\s\-*>|_`]+", "", rest)


def route_targets(vault):
    """Notes a card router fills (config lint.routes_file). They may be empty while they
    wait for entries, and nothing needs to link to them: the router feeds them."""
    if not ROUTES:
        return set()
    try:
        with open(os.path.join(vault, *ROUTES.split("/")), encoding="utf-8") as fh:
            routes = json.load(fh).get("routes", {})
    except (OSError, ValueError):
        return set()
    return {r["file"] for r in routes.values() if isinstance(r, dict) and r.get("file")}


def lint(vault=VAULT_PATH, today=None):
    today = today or datetime.date.today()
    files, notes = vault_files(vault)
    exists = resolver(files)
    linked = set()                              # lowercase names and paths that something links to
    broken, unwritten, empty, embedded = [], {}, [], []
    fed = route_targets(vault)
    for rel in notes:
        if rel in GENERATED or rel.endswith("/index.md"):
            continue
        try:
            with open(os.path.join(vault, rel), encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError):
            continue
        _, body = extract_frontmatter(text)
        for target in links_in(text):
            t = target.strip().replace("\\", "/").lstrip("/").lower()
            linked.add(t)
            linked.add(t.rsplit("/", 1)[-1])
            if rel.startswith("Wiki/") and not exists(target):
                if "/" in target:
                    if (rel, target.strip()) not in broken:
                        broken.append((rel, target.strip()))
                else:
                    unwritten[rel] = unwritten.get(rel, 0) + 1
        if rel.startswith("Wiki/") and is_empty(body) and rel not in fed:
            empty.append(rel)
        if has_data_uris(text):
            embedded.append(rel)

    def is_linked(rel):
        low = rel.lower()
        name = low.rsplit("/", 1)[-1]
        return bool({low, low[:-3], name, name[:-3]} & linked)
    orphans = [n for n in notes if n.startswith(ORPHAN_ROOTS) and not is_linked(n)
               and not n.endswith("/index.md") and n not in fed]
    stale = okf_memory.check_working_memory(vault, today)
    return {"date": today.isoformat(), "notes": len([n for n in notes if n.startswith("Wiki/")]),
            "broken": broken, "empty": empty,
            "unwritten": sorted(unwritten.items(), key=lambda kv: -kv[1]), "orphans": orphans, "stale": stale, "embedded": embedded}


def note_link(rel):
    return "[[%s|%s]]" % (rel[:-3], rel.rsplit("/", 1)[-1][:-3])


def render(r):
    out = ["---", "type: Memory",
           "description: Generated monthly wiki health check (broken links, empty notes, orphans, stale memory). Rebuilt by okf_wiki_lint.py; don't edit.",
           "tags:", "- AI", "- memory", "---", "# Wiki health",
           "", "*Generated %s by okf_wiki_lint.py from %d wiki notes. Tick what you fix; "
           "next month's run starts a fresh list. Nothing here was changed automatically.*"
           % (r["date"], r["notes"]), ""]

    def section(title, items, fmt, note=""):
        out.append("## %s (%d)" % (title, len(items)))
        if note:
            out.append(note)
        out.extend("- [ ] " + fmt(i) for i in items[:LIST_CAP])
        if len(items) > LIST_CAP:
            out.append("- …and %d more" % (len(items) - LIST_CAP))
        out.append("")
    section("Broken links", r["broken"], lambda b: "%s links to `%s`, which doesn't exist"
            % (note_link(b[0]), b[1]),
            "Fix the link, create the note, or remove the link.")
    total = sum(n for _, n in r["unwritten"])
    out.append("## Links to notes that were never written (%d in %d notes)" % (total, len(r["unwritten"])))
    out.append("Bare-name links like `[[Communication]]`, mostly concept tags from the Google Drive "
               "import. Obsidian shows them as faint links. Not a fault; clean up only if they're noise.")
    out.extend("- %s: %d" % (note_link(rel), n) for rel, n in r["unwritten"][:10])
    out.append("")
    section("Empty notes", r["empty"], note_link,
            "Only headings or links. Fill in, merge into a parent, or delete.")
    section("Images pasted as text", r.get("embedded", []), note_link,
            "Images stored inside the note as base64 text: large to sync and slow to open. "
            "Search skips them. To fix, save each as a file in the attachments folder and link it.")
    section("Stale memory sections", r["stale"], lambda s: "%s: %s" % (s[0], "; ".join(s[1][:2])),
            "In AI/Memory/working_memory.md. An agent refreshes these when its task touches them.")
    # Count only: the vault is organized by folders, so a note nothing
    # links to is still easy to find. A sudden jump in the count is the only signal worth seeing.
    out.append("## Unlinked notes: %d" % len(r["orphans"]))
    out.append("Notes in Projects and Areas that no other note links to. Fine as they are; "
               "the folder is how they're found. Only a sudden jump is worth a look.")
    out.append("")
    return "\n".join(out).rstrip() + "\n"


def main():
    dry = "--dry-run" in sys.argv
    r = lint()
    summary = {"date": r["date"], "broken": len(r["broken"]), "empty": len(r["empty"]),
               "orphans": len(r["orphans"]), "stale": len(r["stale"]), "report": REPORT,
               "unwritten": sum(n for _, n in r["unwritten"])}
    print("%s wiki health: %d broken links, %d empty notes, %d orphans, %d stale memory sections"
          % (r["date"], summary["broken"], summary["empty"], summary["orphans"], summary["stale"]))
    if dry:
        return
    path = os.path.join(VAULT_PATH, REPORT)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(render(r))
    os.replace(path + ".tmp", path)
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, STATUS_FILE), "w", encoding="utf-8") as fh:
        json.dump(summary, fh)


if __name__ == "__main__":
    if not job_start("okf_wiki_lint"):
        sys.exit(0)
    main()
