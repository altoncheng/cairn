"""Ranked full-text search over the vault index, for agents and people.

    python3 okf_search.py "vendor risk" [--limit 10] [--all] [--json]

Best matches first: a word in a note's title counts ten times a word in its body
(FTS5 bm25). Each hit shows the note's date (frontmatter `last_updated`, else the
file's modified time), so when two notes disagree the newer one is easy to spot.
Archives are left out unless --all. Words are ANDed; if that finds nothing, the
words are ORed and the output says so. FTS5 syntax works too: OR, NOT,
"exact phrase", prefix*.

Reads <data dir>/okf_brain.db, built by okf_daemon.py. Never writes.
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import sqlite3
import sys

from okf_common import DATA_DIR, cfg

DB_FILE = os.path.join(DATA_DIR, "okf_brain.db")
TITLE_WEIGHT = 10.0
BODY_WEIGHT = 1.0
_WORD = re.compile(r"\w+", re.UNICODE)


def is_archived(path, parts=None):
    parts = parts if parts is not None else (cfg("search", "archive_parts") or [])
    return any(p in path or path.startswith(p) for p in parts)


def _note_date(last_updated, mtime):
    if last_updated:
        m = re.search(r"\d{4}-\d{2}-\d{2}", str(last_updated))
        if m:
            return m.group(0)
    if mtime:
        return datetime.date.fromtimestamp(float(mtime)).isoformat()
    return ""


def _run(conn, match, limit, include_archives, parts):
    has_files = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='files'").fetchone()
    if has_files:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(files)")}
        lu = "m.last_updated" if "last_updated" in cols else "NULL"
        mt = "m.mtime" if "mtime" in cols else "NULL"
        ty = "m.type" if "type" in cols else "NULL"
        sql = ("SELECT f.filepath, snippet(files_fts, 2, '[', ']', '…', 12), "
               "COALESCE(m.description, ''), %s, %s, %s FROM files_fts f "
               "LEFT JOIN files m ON m.filepath = f.filepath "
               "WHERE files_fts MATCH ? ORDER BY bm25(files_fts, 0.0, ?, ?)" % (ty, lu, mt))
    else:
        sql = ("SELECT filepath, snippet(files_fts, 2, '[', ']', '…', 12), '', NULL, NULL, NULL "
               "FROM files_fts WHERE files_fts MATCH ? ORDER BY bm25(files_fts, 0.0, ?, ?)")
    hits = []
    for path, snip, desc, typ, lu_v, mt_v in conn.execute(sql, (match, TITLE_WEIGHT, BODY_WEIGHT)):
        if not include_archives and is_archived(path, parts):
            continue
        hits.append({"path": path, "date": _note_date(lu_v, mt_v), "type": typ or "",
                     "description": desc or "", "snippet": snip or ""})
        if len(hits) >= limit:
            break
    return hits


def search(conn, query, limit=10, include_archives=False, parts=None):
    """Returns (hits, how): how is "as given", "all words" or "any word"."""
    words = _WORD.findall(query)
    try:
        hits = _run(conn, query, limit, include_archives, parts)
        how = "as given"
    except sqlite3.OperationalError:  # FTS5 syntax error: treat the query as plain words
        if not words:
            return [], "as given"
        hits = _run(conn, " ".join('"%s"' % w for w in words), limit, include_archives, parts)
        how = "all words"
    if not hits and len(words) > 1:
        hits = _run(conn, " OR ".join('"%s"' % w for w in words), limit, include_archives, parts)
        how = "any word"
    return hits, how


def format_hits(hits, how):
    lines = []
    if how == "any word":
        lines.append("(no note has every word; showing notes with any of them)")
    for i, h in enumerate(hits, 1):
        meta = ", ".join(x for x in (h["date"], h["type"]) if x)
        head = "%d. %s" % (i, h["path"]) + (" (%s)" % meta if meta else "")
        if h["description"]:
            head += " - " + h["description"]
        lines.append(head)
        if h["snippet"]:
            lines.append("   " + " ".join(h["snippet"].split()))
    if not hits:
        lines.append("no matches")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ranked full-text search over the vault index.")
    ap.add_argument("query")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--all", action="store_true", help="include archives")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--db", default=DB_FILE)
    a = ap.parse_args(argv)
    if not os.path.exists(a.db):
        sys.exit("no index at %s: run okf_daemon.py first" % a.db)
    conn = sqlite3.connect(pathlib.Path(os.path.abspath(a.db)).as_uri() + "?mode=ro", uri=True)
    try:
        hits, how = search(conn, a.query, a.limit, a.all)
    finally:
        conn.close()
    print(json.dumps({"how": how, "hits": hits}, ensure_ascii=False, indent=1) if a.json
          else format_hits(hits, how))


if __name__ == "__main__":
    main()
