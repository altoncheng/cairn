"""Ranked full-text search over the vault index, for agents and people.

    python3 okf_search.py "vendor risk" [--limit 10] [--all] [--json]

Best matches first: a word in a note's title counts ten times a word in its body
(FTS5 bm25). Each hit shows the note's date (frontmatter `last_updated`, else the
file's modified time), so when two notes disagree the newer one is easy to spot.
Archives are left out unless --all. A plain query is cut to its distinctive words
(no filler words, at most 12); they're ANDed, and if that finds nothing, ORed, and the
output says so. A query with FTS5 syntax (OR, NOT, "exact phrase", prefix*) runs as given.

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
    # Rank first without snippets: snippet() is costly, and with a broad OR query it would
    # otherwise be computed for every match before the list is cut to `limit`.
    ranked = conn.execute("SELECT rowid, filepath FROM files_fts WHERE files_fts MATCH ? "
                          "ORDER BY bm25(files_fts, 0.0, ?, ?)", (match, TITLE_WEIGHT, BODY_WEIGHT))
    keep = []
    for rowid, path in ranked:
        if not include_archives and is_archived(path, parts):
            continue
        keep.append((rowid, path))
        if len(keep) >= limit:
            break
    has_files = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='files'").fetchone()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(files)")} if has_files else set()
    meta_sql = "SELECT %s FROM files WHERE filepath = ?" % ", ".join(
        c if c in cols else "NULL" for c in ("description", "type", "last_updated", "mtime"))
    hits = []
    for rowid, path in keep:
        row = conn.execute("SELECT snippet(files_fts, 2, '[', ']', '…', 12) FROM files_fts "
                           "WHERE files_fts MATCH ? AND rowid = ?", (match, rowid)).fetchone()
        desc = typ = lu_v = mt_v = None
        if has_files:
            m = conn.execute(meta_sql, (path,)).fetchone()
            if m:
                desc, typ, lu_v, mt_v = m
        hits.append({"path": path, "date": _note_date(lu_v, mt_v), "type": typ or "",
                     "description": desc or "", "snippet": (row[0] if row else "") or ""})
    return hits


STOPWORDS = set("""a about above after again all also am an and any are as at be because been before
being but by can could did do does doing don down during each even every few for from further get got had
has have having he her here hers him his how i if in into is it its just like make many maybe me might more
most much must my no nor not now of off on once one only or other our out over own really same she should
so some still such than that the their them then there these they this those through to too under until up
us very was we were what when where which while who whom why will with would you your""".split())
MAX_WORDS = 12
_SYNTAX = re.compile(r'["()*]|\b(?:AND|OR|NOT|NEAR)\b')


def _plain_words(query):
    """Distinctive words of a plain-language query: no filler words, no repeats, at most
    MAX_WORDS (the longest, kept in their original order)."""
    seen, words = set(), []
    for w in _WORD.findall(query):
        lw = w.lower()
        if lw in STOPWORDS or len(lw) < 2 or lw in seen:
            continue
        seen.add(lw)
        words.append(w)
    if len(words) > MAX_WORDS:
        keep = set(sorted(words, key=lambda w: -len(w))[:MAX_WORDS])
        words = [w for w in words if w in keep][:MAX_WORDS]
    return words


def search(conn, query, limit=10, include_archives=False, parts=None):
    """Returns (hits, how): how is "as given", "all words" or "any word".

    A query with search syntax (quotes, brackets, *, AND/OR/NOT) runs as given. A plain
    one runs as its distinctive words (see _plain_words), all of them, then any of them."""
    if _SYNTAX.search(query):
        try:
            return _run(conn, query, limit, include_archives, parts), "as given"
        except sqlite3.OperationalError:  # bad syntax: fall back to the plain words
            pass
    words = _plain_words(query)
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
