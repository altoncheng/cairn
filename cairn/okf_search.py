"""Ranked full-text search over the vault index, for agents and people.

    python3 okf_search.py "vendor risk" [--limit N] [--all] [--json]

Shows the best 10 notes (8 when vectors are blended in); when more notes match the words,
a last line says how many and suggests --limit, for broad questions.

Best matches first: a word in a note's title counts ten times a word in its body
(FTS5 bm25). Each hit shows the note's date (frontmatter `last_updated`, else the
file's modified time), so when two notes disagree the newer one is easy to spot.
Archives are left out unless --all. A plain query is cut to its distinctive words
(no filler words, at most 12); they're ANDed, and if that finds nothing, ORed, and the
output says so. A query with FTS5 syntax (OR, NOT, "exact phrase", prefix*) runs as given.

With the optional vector store (okf_vectors.py, specs/vector-search.md), keyword and
vector rankings are blended: a query with search syntax leans on keywords, a plain question
on vectors. The first line says which ran; without the store it's keyword search as before.

Reads <data dir>/okf_brain.db, built by okf_daemon.py, and okf_vectors.db. Never writes.
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import sqlite3
import sys

from okf_common import DATA_DIR
try:
    from okf_common import cfg
except ImportError:  # an older okf_common without config: every key takes its default
    def cfg(*keys):
        raise KeyError(keys[0])

DB_FILE = os.path.join(DATA_DIR, "okf_brain.db")
TITLE_WEIGHT = 10.0
BODY_WEIGHT = 1.0
_WORD = re.compile(r"\w+", re.UNICODE)


DEFAULT_ARCHIVE_PARTS = ["Wiki/4-Archives/", "/Archive/"]


def is_archived(path, parts=None):
    if parts is None:
        try:
            parts = cfg("search", "archive_parts") or []
        except (KeyError, TypeError):
            parts = DEFAULT_ARCHIVE_PARTS
    return any(p in path or path.startswith(p) for p in parts)


def _note_date(last_updated, mtime):
    if last_updated:
        m = re.search(r"\d{4}-\d{2}-\d{2}", str(last_updated))
        if m:
            return m.group(0)
    if mtime:
        return datetime.date.fromtimestamp(float(mtime)).isoformat()
    return ""


def _run(conn, match, limit, include_archives, parts, counter=None):
    # Rank first without snippets: snippet() is costly, and with a broad OR query it would
    # otherwise be computed for every match before the list is cut to `limit`.
    ranked = conn.execute("SELECT rowid, filepath FROM files_fts WHERE files_fts MATCH ? "
                          "ORDER BY bm25(files_fts, 0.0, ?, ?)", (match, TITLE_WEIGHT, BODY_WEIGHT))
    keep = []
    for rowid, path in ranked:
        if not include_archives and is_archived(path, parts):
            continue
        if len(keep) >= limit:
            if counter is None:
                break
            counter[0] += 1  # a match past the limit: counted, not fetched
            if counter[0] >= COUNT_CAP:
                break
            continue
        keep.append((rowid, path))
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


def search(conn, query, limit=None, include_archives=False, parts=None, vectors=None,
           weights=None, info=None):
    """Returns (hits, how): how is "as given", "all words" or "any word".

    A query with search syntax (quotes, brackets, *, AND/OR/NOT) runs as given. A plain
    one runs as its distinctive words (see _plain_words), all of them, then any of them.

    vectors: a path to a vector store (okf_vectors.py) to blend in, or None for keyword
    only. weights: {"syntax": (kw, vec), "plain": (kw, vec)}, default WEIGHTS. info, if a
    dict, is filled with "mode" ("keyword + vector" or "keyword only"), "reason", "kind",
    and "more": how many notes matching the words weren't shown (up to COUNT_CAP).
    limit: None = DEFAULT_LIMIT, or BLEND_LIMIT when vectors are blended in."""
    info = info if info is not None else {}
    info.update({"mode": "keyword only", "reason": "vectors not asked for" if vectors is None else ""})
    info["more"] = 0
    vs = VectorSearch.open(vectors, conn) if vectors is not None else None
    if vs is None or vs.reason:
        if vs is not None:
            info["reason"] = vs.reason
        counter = [0]
        hits, how = _keyword(conn, query, limit or DEFAULT_LIMIT, include_archives, parts, counter)
        info["more"] = counter[0]
        return hits, how
    limit = limit or BLEND_LIMIT
    counter = [0]
    kw_hits, how = _keyword(conn, query, POOL, include_archives, parts, counter)
    kind = "syntax" if how == "as given" and _SYNTAX.search(query) else "plain"
    w_kw, w_vec = (weights or WEIGHTS)[kind]
    vec_ranked = vs.rank(query, conn, include_archives, parts) if w_vec else []
    score = {}
    for w, ranking in ((w_kw, [h["path"] for h in kw_hits]), (w_vec, [p for p, _ in vec_ranked])):
        if not w:
            continue
        for r, path in enumerate(ranking, 1):
            score[path] = score.get(path, 0.0) + float(w) / (RRF_K + r)
    by_path = {h["path"]: h for h in kw_hits}
    heads = dict(vec_ranked)
    hits = []
    for path in sorted(score, key=lambda p: -score[p])[:limit]:
        h = by_path.get(path)
        if h is None:
            words = heads.get(path, "").split()
            snippet = " ".join(words[:SNIPPET_WORDS]) + ("…" if len(words) > SNIPPET_WORDS else "")
            h = _hit_from_files(conn, path, snippet)
        hits.append(h)
    shown = {h["path"] for h in hits}
    info["more"] = counter[0] + sum(1 for h in kw_hits if h["path"] not in shown)
    info.update({"mode": "keyword + vector", "reason": "", "kind": kind})
    return hits, how


POOL = 50
RRF_K = 60
DEFAULT_LIMIT = 10
BLEND_LIMIT = 8   # blended results fill every slot; 8 keeps them as short as keyword's 10
COUNT_CAP = 200   # matches past the limit are counted up to this many
WEIGHTS = {"syntax": (2, 1), "plain": (1, 2)}  # pre-registered (specs/vector-search.md §4)
STALE_DAYS = 7
SNIPPET_WORDS = 12  # a vector-only hit's snippet: as long as a keyword snippet
_VECTOR_STRIP = re.compile(r'["()*]|\b(?:AND|OR|NOT|NEAR)\b')


def _hit_from_files(conn, path, snippet):
    desc = typ = lu_v = mt_v = None
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='files'").fetchone():
        cols = {r[1] for r in conn.execute("PRAGMA table_info(files)")}
        m = conn.execute("SELECT %s FROM files WHERE filepath = ?" % ", ".join(
            c if c in cols else "NULL" for c in ("description", "type", "last_updated", "mtime")),
            (path,)).fetchone()
        if m:
            desc, typ, lu_v, mt_v = m
    return {"path": path, "date": _note_date(lu_v, mt_v), "type": typ or "",
            "description": desc or "", "snippet": snippet or ""}


def vector_query(query):
    """The query as the vector side sees it: no quotes, brackets, * or operators."""
    return " ".join(_VECTOR_STRIP.sub(" ", query).split())


class VectorSearch(object):
    """A loaded vector store, or a reason it can't be used (`reason` non-empty)."""
    _cache = {}
    embedder_factory = None  # tests swap in a stub embedder

    def __init__(self, reason="", paths=None, hashes=None, heads=None, matrix=None, embedder=None):
        self.reason, self.paths, self.hashes, self.heads = reason, paths, hashes, heads
        self.matrix, self.embedder = matrix, embedder

    @classmethod
    def open(cls, store, conn=None, index_mtime=None):
        try:
            import okf_embed
            import okf_vectors
        except ImportError as e:  # pragma: no cover - both ship with Cairn
            return cls("cannot import %s" % e)
        if not os.path.exists(store):
            return cls("no vector store at %s" % store)
        if cls.embedder_factory is None:
            why = okf_embed.missing()
            if why:
                return cls(why)
        key = (os.path.abspath(store), os.path.getmtime(store))
        if key in cls._cache:
            return cls._cache[key]
        import numpy as np
        c = sqlite3.connect(pathlib.Path(os.path.abspath(store)).as_uri() + "?mode=ro", uri=True)
        try:
            meta = dict(c.execute("SELECT key, value FROM meta"))
            rows = c.execute("SELECT filepath, content_hash, head, vec FROM chunks").fetchall()
        except sqlite3.OperationalError as e:
            return cls("vector store unreadable (%s)" % e)
        finally:
            c.close()
        if (meta.get("model") != okf_embed.MODEL_NAME or meta.get("chunk_words") != str(okf_vectors.CHUNK_WORDS)
                or (cls.embedder_factory is None and meta.get("model_sha256") != okf_embed.FILE_SHA256["model.onnx"])):
            return cls("vector store is from another model or chunk size; run okf_vectors.py --rebuild")
        built = float(meta.get("built_epoch") or 0)
        if index_mtime is None and conn is not None:
            row = conn.execute("PRAGMA database_list").fetchone()
            index_mtime = os.path.getmtime(row[2]) if row and row[2] and os.path.exists(row[2]) else None
        if index_mtime and index_mtime - built > STALE_DAYS * 86400:
            return cls("vector store is %d days behind the index; run okf_vectors.py"
                       % ((index_mtime - built) // 86400))
        if not rows:
            return cls("vector store is empty")
        matrix = np.frombuffer(b"".join(r[3] for r in rows), dtype=np.float32).reshape(len(rows), -1)
        embedder = cls.embedder_factory() if cls.embedder_factory else okf_embed.Embedder()
        vs = cls("", [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows], matrix, embedder)
        cls._cache = {key: vs}
        return vs

    def rank(self, query, conn, include_archives=False, parts=None, pool=POOL):
        """[(path, head)] best first: a note scores its best chunk. Notes gone from the index,
        or changed since they were embedded, are left out (keyword search still finds them)."""
        np = __import__("numpy")
        text = vector_query(query)
        if not text:
            return []
        q = self.embedder.embed([text])[0]
        sims = self.matrix @ q
        current = _current_hashes(conn)
        out, seen = [], set()
        for i in np.argsort(-sims):
            path = self.paths[i]
            if path in seen:
                continue
            seen.add(path)
            if current is not None and current.get(path, None) != self.hashes[i]:
                continue
            if not include_archives and is_archived(path, parts):
                continue
            out.append((path, self.heads[i]))
            if len(out) >= pool:
                break
        return out


def _current_hashes(conn):
    """{path: content_hash} of the index, or None if it has no files table (then only
    files_fts paths are checked)."""
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='files'").fetchone():
        return {p: h or "" for p, h in conn.execute("SELECT filepath, content_hash FROM files")}
    return None


def _keyword(conn, query, limit, include_archives, parts, counter=None):
    if _SYNTAX.search(query):
        try:
            return _run(conn, query, limit, include_archives, parts, counter), "as given"
        except sqlite3.OperationalError:  # bad syntax: fall back to the plain words
            pass
    words = _plain_words(query)
    if not words:
        return [], "as given"
    hits = _run(conn, " ".join('"%s"' % w for w in words), limit, include_archives, parts, counter)
    how = "all words"
    if not hits and len(words) > 1:
        if counter is not None:
            counter[0] = 0
        hits = _run(conn, " OR ".join('"%s"' % w for w in words), limit, include_archives, parts, counter)
        how = "any word"
    return hits, how


def format_hits(hits, how, more=0):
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
    elif more:
        lines.append("(%s more notes match; for a broad question try --limit %d)"
                     % ("%d+" % more if more >= COUNT_CAP else more, len(hits) + min(more, 20)))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ranked full-text search over the vault index.")
    ap.add_argument("query")
    ap.add_argument("--limit", type=int, help="how many notes (default 10, or 8 with vectors)")
    ap.add_argument("--all", action="store_true", help="include archives")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--db", default=DB_FILE)
    ap.add_argument("--no-vectors", action="store_true", help="keyword search only")
    a = ap.parse_args(argv)
    if not os.path.exists(a.db):
        sys.exit("no index at %s: run okf_daemon.py first" % a.db)
    import okf_vectors
    store = okf_vectors.store_for(a.db)
    if a.no_vectors:
        store, why = None, "--no-vectors"
    elif okf_vectors.vectors_setting() == "off":
        store, why = None, "vectors are off in config"
    else:
        why = ""
    conn = sqlite3.connect(pathlib.Path(os.path.abspath(a.db)).as_uri() + "?mode=ro", uri=True)
    info = {}
    try:
        hits, how = search(conn, a.query, a.limit, a.all, vectors=store, info=info)
    finally:
        conn.close()
    reason = why or info.get("reason", "")
    if a.json:
        print(json.dumps({"how": how, "mode": info["mode"], "reason": reason, "more": info.get("more", 0),
                          "hits": hits},
                         ensure_ascii=False, indent=1))
        return
    # A user who never set vectors up (no store, or off) sees no vector messages at all.
    quiet = store is None and not a.no_vectors or (store and not os.path.exists(store))
    if info["mode"] == "keyword + vector":
        print("(keyword + vector)")
    elif not quiet:
        print("(keyword only: %s)" % reason)
    print(format_hits(hits, how, info.get("more", 0)))


if __name__ == "__main__":
    main()
