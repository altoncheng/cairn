"""Builds the vector store for optional vector search (specs/vector-search.md).

    python3 okf_vectors.py [--db PATH] [--store PATH] [--rebuild]

Reads the main index (okf_brain.db, read-only), splits each note's indexed text into chunks
of about CHUNK_WORDS words with the note title in front, embeds them with okf_embed, and
keeps them in okf_vectors.db beside the index. Only notes whose text or content hash
changed are embedded again; notes no longer indexed are dropped. The store is written as a
copy under a unique temporary name and renamed into place, so a search never sees half a
build. A lock file keeps two builds from overlapping: a second one skips and says so.

Run it after okf_daemon.py, with a Python that has numpy, onnxruntime and tokenizers
(docs/vectors.md). Never reads or writes the vault.
"""
import argparse
import datetime
import hashlib
import os
import shutil
import sqlite3
import sys
import tempfile
import time

from okf_common import DATA_DIR
try:
    from okf_common import cfg
except ImportError:  # an older okf_common without config: every key takes its default
    def cfg(*keys):
        raise KeyError(keys[0])

import re

CHUNK_WORDS = 150
STALE_HOURS = 36  # more than this many hours old: the health line says STALE (missed runs)
# Pasted images (base64 text) are left out even where the index still holds them.
_DATA_URI = re.compile(r"data:[\w.+-]+/[\w.+-]+;base64,[A-Za-z0-9+/=]+")
HEAD_WORDS = 25
DB_FILE = os.path.join(DATA_DIR, "okf_brain.db")
STORE_FILE = os.path.join(DATA_DIR, "okf_vectors.db")
SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    filepath TEXT, n INTEGER, content_hash TEXT, text_hash TEXT, head TEXT, vec BLOB,
    PRIMARY KEY (filepath, n));
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def vectors_setting():
    try:
        v = cfg("search", "vectors")
    except (KeyError, TypeError):
        v = "auto"
    return v if v in ("auto", "off") else "auto"


def store_for(db):
    """The vector store that belongs with an index file."""
    if os.path.abspath(db) == os.path.abspath(DB_FILE):
        return STORE_FILE
    stem, _ = os.path.splitext(db)
    return stem + "_vectors.db"


def chunks(title, body, size=CHUNK_WORDS):
    words = _DATA_URI.sub("data:[embedded]", body or "").split()
    if not words:
        return [title or ""]
    return ["%s: %s" % (title, " ".join(words[i:i + size])) for i in range(0, len(words), size)]


def _text_hash(title, body):
    return hashlib.sha1(("%s\n%s" % (title, body)).encode("utf-8", "replace")).hexdigest()


def _ro(path):
    import pathlib
    return sqlite3.connect(pathlib.Path(os.path.abspath(path)).as_uri() + "?mode=ro", uri=True, timeout=30)


def read_index(db, retries=5):
    """{path: (content_hash, title, body)}, read in one transaction so each hash goes with
    the text of the same moment."""
    for attempt in range(retries):
        conn = _ro(db)
        try:
            has_files = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='files'").fetchone()
            conn.execute("BEGIN")
            if has_files:
                rows = conn.execute("SELECT t.filepath, f.content_hash, t.title, t.body FROM files_fts t "
                                    "LEFT JOIN files f ON f.filepath = t.filepath").fetchall()
            else:
                rows = conn.execute("SELECT filepath, NULL, title, body FROM files_fts").fetchall()
            conn.execute("COMMIT")
            return {p: (h or "", t or "", b or "") for p, h, t, b in rows}
        except sqlite3.OperationalError as e:
            if "locked" not in str(e) and "busy" not in str(e):
                raise
            time.sleep(1 + attempt)
        finally:
            conn.close()
    raise sqlite3.OperationalError("index stayed busy; try again later")


class Lock(object):
    """An exclusive lock on <store>.lock that the OS releases if the process dies."""

    def __init__(self, path):
        self.path, self.f = path, None

    def acquire(self):
        self.f = open(self.path, "a+")
        try:
            try:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except ImportError:  # Windows
                import msvcrt
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except (OSError, IOError):
            self.f.close()
            self.f = None
            return False

    def release(self):
        if self.f:
            self.f.close()
            self.f = None


def _meta(conn):
    try:
        return dict(conn.execute("SELECT key, value FROM meta"))
    except sqlite3.OperationalError:
        return {}


def build(db=DB_FILE, store=None, embedder=None, rebuild=False, log=print):
    """Bring the store up to date with the index. Returns a dict of counts, or None if
    another build holds the lock."""
    import okf_embed
    store = store or store_for(db)
    lock = Lock(store + ".lock")
    if not lock.acquire():
        log("another vector build is running; skipped")
        return None
    try:
        notes = read_index(db)
        if embedder is None:
            embedder = okf_embed.Embedder()
        model_hash = okf_embed.FILE_SHA256["model.onnx"]
        fd, tmp = tempfile.mkstemp(prefix=os.path.basename(store) + ".", suffix=".tmp",
                                   dir=os.path.dirname(os.path.abspath(store)))
        os.close(fd)
        try:
            if os.path.exists(store) and not rebuild:
                shutil.copyfile(store, tmp)
            else:
                open(tmp, "wb").close()
            conn = sqlite3.connect(tmp)
            conn.executescript(SCHEMA)
            meta = _meta(conn)
            if (meta.get("model") != okf_embed.MODEL_NAME or meta.get("model_sha256") != model_hash
                    or meta.get("chunk_words") != str(CHUNK_WORDS)):
                conn.execute("DELETE FROM chunks")
            have = {p: (ch, th) for p, ch, th in conn.execute(
                "SELECT filepath, content_hash, text_hash FROM chunks WHERE n = 0")}
            gone = [p for p in have if p not in notes]
            for p in gone:
                conn.execute("DELETE FROM chunks WHERE filepath = ?", (p,))
            todo = []
            for path, (chash, title, body) in sorted(notes.items()):
                th = _text_hash(title, body)
                if have.get(path) != (chash, th):
                    todo.append((path, chash, th, chunks(title, body)))
            texts = [c for _, _, _, cs in todo for c in cs]
            log("vectors: %d notes to embed (%d chunks), %d dropped, %d unchanged"
                % (len(todo), len(texts), len(gone), len(notes) - len(todo)))
            vecs = embedder.embed(texts) if texts else []
            k = 0
            for path, chash, th, cs in todo:
                conn.execute("DELETE FROM chunks WHERE filepath = ?", (path,))
                for n, text in enumerate(cs):
                    head = " ".join(text.split()[:HEAD_WORDS])
                    conn.execute("INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?)",
                                 (path, n, chash, th, head, vecs[k].astype("float32").tobytes()))
                    k += 1
            now = datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
            for key, value in (("model", okf_embed.MODEL_NAME), ("model_sha256", model_hash),
                               ("chunk_words", str(CHUNK_WORDS)), ("built", now),
                               ("built_epoch", str(int(time.time())))):
                conn.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, value))
            conn.commit()
            conn.close()
            os.replace(tmp, store)
            tmp = None
        finally:
            if tmp and os.path.exists(tmp):
                os.remove(tmp)
        return {"embedded": len(todo), "chunks": len(texts), "dropped": len(gone), "notes": len(notes)}
    finally:
        lock.release()


def store_status(store):
    """(built_epoch or None, note count) using the standard library only, for the health line."""
    if not os.path.exists(store):
        return None, 0
    conn = _ro(store)
    try:
        meta = _meta(conn)
        n = conn.execute("SELECT count(DISTINCT filepath) FROM chunks").fetchone()[0]
    except sqlite3.OperationalError:
        return None, 0
    finally:
        conn.close()
    return (int(meta["built_epoch"]) if meta.get("built_epoch") else None), n


def _age(seconds):
    seconds = max(0, int(seconds))
    if seconds < 3600:
        return "%dm" % (seconds // 60)
    if seconds < 2 * 86400:
        return "%dh" % (seconds // 3600)
    return "%dd" % (seconds // 86400)


def health(db=DB_FILE, store=None, now=None):
    """The health line's vector part ("vectors 3h old, 2 notes behind"), or "" when the
    store doesn't exist or vectors are off. Standard library only: cron's Python runs it."""
    store = store or store_for(db)
    if vectors_setting() == "off" or not os.path.exists(store):
        return ""
    built, _ = store_status(store)
    if built is None:
        return "vectors unreadable"
    conn = _ro(db)
    try:
        conn.execute("ATTACH DATABASE ? AS v", (__import__("pathlib").Path(os.path.abspath(store)).as_uri() + "?mode=ro",))
        behind = conn.execute("SELECT count(*) FROM files f LEFT JOIN v.chunks c "
                              "ON c.filepath = f.filepath AND c.n = 0 "
                              "WHERE c.filepath IS NULL OR c.content_hash IS NOT f.content_hash").fetchone()[0]
    except sqlite3.OperationalError:
        behind = None
    finally:
        conn.close()
    age = (now or time.time()) - built
    if age > STALE_HOURS * 3600:
        line = "vectors STALE (%s old; check the okf_vectors.py cron line and its log)" % _age(age)
    else:
        line = "vectors %s old" % _age(age)
    if behind:
        line += ", %d notes behind" % behind
    return line


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the vector store for vector search.")
    ap.add_argument("--db", default=DB_FILE)
    ap.add_argument("--store")
    ap.add_argument("--rebuild", action="store_true", help="embed every note again")
    a = ap.parse_args(argv)
    if vectors_setting() == "off":
        print("vectors are off (config search.vectors); nothing to do")
        return
    if not os.path.exists(a.db):
        sys.exit("no index at %s: run okf_daemon.py first" % a.db)
    import okf_embed
    try:
        build(a.db, a.store, rebuild=a.rebuild)
    except okf_embed.EmbedError as e:
        sys.exit("vectors: %s" % e)


if __name__ == "__main__":
    main()
