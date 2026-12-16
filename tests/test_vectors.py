"""Tests for optional vector search (specs/vector-search.md): okf_embed, okf_vectors, and the
blend in okf_search. Tests that need numpy use a stub embedder; the one that needs the real
model is skipped where it isn't installed."""
import json
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = tempfile.mkdtemp(prefix="okf_vectors_test_")
os.environ.setdefault("OKF_DATA_DIR", DATA)
sys.path.insert(0, os.path.join(ROOT, "cairn"))
import okf_embed  # noqa: E402
import okf_search  # noqa: E402
import okf_vectors  # noqa: E402

try:
    import numpy as np
except ImportError:  # plain Python: stub-embedder tests skip
    np = None

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "embed_reference.json")
CHROMA_MODEL = os.path.expanduser("~/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx")

# The stub "understands" a few synonyms, like a tiny embedding model.
GROUPS = [{"eat", "food", "nutrition", "meal", "diet"}, {"vendor", "supplier", "third"},
          {"risk", "danger"}, {"shooting", "jumpshot", "elbow", "form"}, {"plants", "garden", "water"},
          {"answer", "key"}]


class StubEmbedder(object):
    calls = 0

    def embed(self, texts, batch=32):
        StubEmbedder.calls += len(texts)
        out = np.zeros((len(texts), len(GROUPS) + 1), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in t.lower().replace(":", " ").replace("?", " ").split():
                hit = [g for g, words in enumerate(GROUPS) if w in words]
                out[i, hit[0] if hit else len(GROUPS)] += 1 if hit else 0.05
            out[i] /= np.linalg.norm(out[i]) or 1
        return out


NOTES = [("Wiki/Nutrition.md", "Nutrition", "diet and meal planning, protein, vegetables"),
         ("Wiki/Vendor Risk.md", "Vendor Risk", "how to assess a vendor and its risk"),
         ("Wiki/Shooting.md", "Shooting", "elbow in, follow through on the jumpshot"),
         ("Wiki/Exam.md", "Exam", "the answer key for the practice exam"),
         ("Wiki/4-Archives/Old Food.md", "Old Food", "food diary from years ago")]


def make_index(path, notes=NOTES):
    conn = sqlite3.connect(path)
    conn.execute("CREATE VIRTUAL TABLE files_fts USING fts5(filepath UNINDEXED, title, body, "
                 "tokenize='porter unicode61')")
    conn.execute("CREATE TABLE files (filepath TEXT PRIMARY KEY, content_hash TEXT, mtime REAL, type TEXT, "
                 "description TEXT, tags TEXT, last_updated TEXT)")
    for p, t, b in notes:
        conn.execute("INSERT INTO files_fts VALUES (?, ?, ?)", (p, t, b))
        conn.execute("INSERT INTO files VALUES (?, ?, 1765000000, 'Reference', '', '[]', NULL)", (p, "h-" + t))
    conn.commit()
    conn.close()


@unittest.skipIf(np is None, "needs numpy")
class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="okf_vec_")
        self.db = os.path.join(self.dir, "okf_brain.db")
        make_index(self.db)
        self.store = okf_vectors.store_for(self.db)
        okf_search.VectorSearch.embedder_factory = StubEmbedder
        okf_search.VectorSearch._cache = {}
        self.orig = dict(okf_embed.FILE_SHA256)

    def tearDown(self):
        okf_search.VectorSearch.embedder_factory = None
        okf_search.VectorSearch._cache = {}
        shutil.rmtree(self.dir, ignore_errors=True)

    def build(self, **kw):
        return okf_vectors.build(self.db, self.store, embedder=StubEmbedder(), log=lambda *a: None, **kw)

    def conn(self):
        return sqlite3.connect(self.db)

    def search(self, query, **kw):
        info = {}
        conn = self.conn()
        try:
            hits, how = okf_search.search(conn, query, vectors=self.store, info=info,
                                          parts=["Wiki/4-Archives/"], **kw)
        finally:
            conn.close()
        return [h["path"] for h in hits], hits, info


class Embedder(unittest.TestCase):
    @unittest.skipUnless(os.path.isdir(CHROMA_MODEL) and not okf_embed.missing_libraries(),
                         "needs the model and libraries")
    def test_matches_reference(self):
        ref = json.load(open(FIXTURE))
        e = okf_embed.Embedder(CHROMA_MODEL)
        got = e.embed(ref["texts"])
        self.assertLess(float(abs(got - __import__("numpy").asarray(ref["vectors"])).max()), 1e-4)

    def test_missing_model_message(self):
        d = tempfile.mkdtemp()
        try:
            with self.assertRaises(okf_embed.EmbedError) as cm:
                okf_embed.check_model(os.path.join(d, "nope"), os.path.join(d, "v.json"))
            self.assertIn("no model folder", str(cm.exception))
            for name in okf_embed.FILE_SHA256:
                open(os.path.join(d, name), "w").write("not a model")
            with self.assertRaises(okf_embed.EmbedError) as cm:
                okf_embed.check_model(d, os.path.join(d, "v.json"))
            self.assertIn("SHA-256", str(cm.exception))
        finally:
            shutil.rmtree(d)

    def test_no_network(self):
        real = socket.socket

        def refuse(*a, **k):
            raise AssertionError("network used")
        socket.socket = refuse
        try:
            if os.path.isdir(CHROMA_MODEL) and not okf_embed.missing_libraries():
                okf_embed.Embedder(CHROMA_MODEL).embed(["hello"])
            else:
                with self.assertRaises(okf_embed.EmbedError):
                    okf_embed.Embedder(os.path.join(tempfile.gettempdir(), "no-model-here"))
        finally:
            socket.socket = real


class Store(Base):
    def test_chunks(self):
        body = " ".join("w%d" % i for i in range(320))
        cs = okf_vectors.chunks("T", body)
        self.assertEqual(len(cs), 3)
        self.assertTrue(all(c.startswith("T: ") for c in cs))
        self.assertEqual(okf_vectors.chunks("T", ""), ["T"])
        self.assertEqual(okf_vectors.chunks("T", "see data:image/png;base64,iVBORw0KGgo= here"),
                         ["T: see data:[embedded] here"])

    def test_only_changed_notes(self):
        first = self.build()
        self.assertEqual(first["embedded"], len(NOTES))
        again = self.build()
        self.assertEqual(again["embedded"], 0)
        conn = self.conn()
        conn.execute("UPDATE files_fts SET body = 'new text about food' WHERE filepath = 'Wiki/Exam.md'")
        conn.execute("UPDATE files SET content_hash = 'h2' WHERE filepath = 'Wiki/Exam.md'")
        conn.execute("DELETE FROM files_fts WHERE filepath = 'Wiki/Shooting.md'")
        conn.execute("DELETE FROM files WHERE filepath = 'Wiki/Shooting.md'")
        conn.commit()
        conn.close()
        third = self.build()
        self.assertEqual((third["embedded"], third["dropped"]), (1, 1))
        s = sqlite3.connect(self.store)
        paths = {p for (p,) in s.execute("SELECT DISTINCT filepath FROM chunks")}
        self.assertNotIn("Wiki/Shooting.md", paths)
        self.assertEqual(s.execute("SELECT content_hash FROM chunks WHERE filepath='Wiki/Exam.md'").fetchone(), ("h2",))

    def test_hash_and_text_read_together(self):
        notes = okf_vectors.read_index(self.db)
        self.assertEqual(notes["Wiki/Exam.md"][0], "h-Exam")
        self.assertIn("answer key", notes["Wiki/Exam.md"][2])

    def test_build_is_atomic(self):
        self.build()
        before = open(self.store, "rb").read()

        class Boom(StubEmbedder):
            def embed(self, texts, batch=32):
                raise RuntimeError("model crashed")
        conn = self.conn()
        conn.execute("UPDATE files SET content_hash = 'h3' WHERE filepath = 'Wiki/Exam.md'")
        conn.commit()
        conn.close()
        with self.assertRaises(RuntimeError):
            okf_vectors.build(self.db, self.store, embedder=Boom(), log=lambda *a: None)
        self.assertEqual(open(self.store, "rb").read(), before)
        self.assertEqual([f for f in os.listdir(self.dir) if f.endswith(".tmp")], [])
        main_conn = sqlite3.connect(self.db)
        self.assertEqual(main_conn.execute("SELECT name FROM sqlite_master WHERE name='chunks'").fetchone(), None)
        main_conn.close()

    def test_skips_when_locked(self):
        lock = okf_vectors.Lock(self.store + ".lock")
        self.assertTrue(lock.acquire())
        try:
            msgs = []
            self.assertIsNone(okf_vectors.build(self.db, self.store, embedder=StubEmbedder(), log=msgs.append))
            self.assertIn("skipped", msgs[0])
            self.assertFalse(os.path.exists(self.store))
        finally:
            lock.release()

    def test_meta_written(self):
        self.build()
        meta = dict(sqlite3.connect(self.store).execute("SELECT key, value FROM meta"))
        self.assertEqual(meta["model"], okf_embed.MODEL_NAME)
        self.assertEqual(meta["chunk_words"], str(okf_vectors.CHUNK_WORDS))
        self.assertEqual(meta["model_sha256"], okf_embed.FILE_SHA256["model.onnx"])
        self.assertTrue(meta["built"].endswith("Z"))
        built, n = okf_vectors.store_status(self.store)
        self.assertEqual(n, len(NOTES))
        self.assertLess(abs(built - time.time()), 60)


class Health(unittest.TestCase):
    def test_health_silent_without_vectors(self):
        d = tempfile.mkdtemp()
        try:
            db = os.path.join(d, "okf_brain.db")
            make_index(db)
            self.assertEqual(okf_vectors.health(db), "")
            import okf_memory
            self.assertNotIn("vectors", okf_memory.health_line([], "x", None, okf_vectors.health(db)))
        finally:
            shutil.rmtree(d)


class HealthWithStore(Base):
    def test_health_shows_vectors(self):
        self.build()
        now = time.time() + 3 * 3600
        self.assertEqual(okf_vectors.health(self.db, now=now), "vectors 3h old")
        conn = self.conn()
        conn.execute("UPDATE files SET content_hash = 'new' WHERE filepath = 'Wiki/Exam.md'")
        conn.execute("INSERT INTO files VALUES ('Wiki/New.md', 'h', 1, 'Reference', '', '[]', NULL)")
        conn.commit()
        conn.close()
        self.assertEqual(okf_vectors.health(self.db, now=now), "vectors 3h old, 2 notes behind")
        self.assertTrue(okf_vectors.health(self.db, now=time.time() + 40 * 3600).startswith("vectors STALE (40h old"))
        import okf_memory
        self.assertIn(" · vectors 3h old, 2 notes behind · snapshot",
                      okf_memory.health_line([], "x", None, okf_vectors.health(self.db, now=now)))


class Blend(Base):
    def test_blend_by_query_kind(self):
        self.build()
        paths, _, info = self.search("What should I eat?")
        self.assertEqual(info["mode"], "keyword + vector")
        self.assertEqual(info["kind"], "plain")
        self.assertEqual(paths[0], "Wiki/Nutrition.md")  # no shared words: vectors found it
        paths, _, info = self.search('"answer key"')
        self.assertEqual(info["kind"], "syntax")
        self.assertEqual(paths[0], "Wiki/Exam.md")
        # keyword-only weights for syntax: only keyword matches come back
        paths, _, _ = self.search('"answer key"', weights={"syntax": (1, 0), "plain": (1, 2)})
        self.assertEqual(paths, ["Wiki/Exam.md"])
        # bad syntax falls back to plain words, so it's a plain query
        _, _, info = self.search('vendor "risk')
        self.assertEqual(info["kind"], "plain")

    def test_query_stripped(self):
        self.assertEqual(okf_search.vector_query('"answer key" OR (vendor* AND NOT risk)'),
                         "answer key vendor risk")

    def test_stale_hits_dropped(self):
        self.build()
        conn = self.conn()
        conn.execute("UPDATE files SET content_hash = 'changed' WHERE filepath = 'Wiki/Nutrition.md'")
        conn.commit()
        conn.close()
        paths, _, _ = self.search("What should I eat?")
        self.assertNotIn("Wiki/Nutrition.md", paths)  # changed since embedding; no keyword match either
        conn = self.conn()
        conn.execute("UPDATE files SET content_hash = 'h-Nutrition' WHERE filepath = 'Wiki/Nutrition.md'")
        conn.execute("DELETE FROM files WHERE filepath = 'Wiki/Shooting.md'")
        conn.execute("DELETE FROM files_fts WHERE filepath = 'Wiki/Shooting.md'")
        conn.commit()
        conn.close()
        paths, _, _ = self.search("jumpshot form")
        self.assertNotIn("Wiki/Shooting.md", paths)

    def test_archives_left_out(self):
        self.build()
        paths, _, _ = self.search("food")
        self.assertNotIn("Wiki/4-Archives/Old Food.md", paths)
        paths, _, _ = self.search("food", include_archives=True)
        self.assertIn("Wiki/4-Archives/Old Food.md", paths)

    def test_vector_hit_snippet(self):
        self.build()
        _, hits, _ = self.search("What should I eat?")
        self.assertTrue(hits[0]["snippet"].startswith("Nutrition: diet and meal"))

    def test_falls_back_and_says_why(self):
        paths, _, info = self.search("vendor risk")
        self.assertEqual(info["mode"], "keyword only")
        self.assertIn("no vector store", info["reason"])
        self.assertEqual(paths[0], "Wiki/Vendor Risk.md")
        self.build()
        s = sqlite3.connect(self.store)
        s.execute("UPDATE meta SET value = '99' WHERE key = 'chunk_words'")
        s.commit()
        s.close()
        okf_search.VectorSearch._cache = {}
        _, _, info = self.search("vendor risk")
        self.assertIn("another model or chunk size", info["reason"])
        self.build(rebuild=True)
        s = sqlite3.connect(self.store)
        s.execute("UPDATE meta SET value = ? WHERE key = 'built_epoch'", (str(int(time.time()) - 9 * 86400),))
        s.commit()
        s.close()
        okf_search.VectorSearch._cache = {}
        _, _, info = self.search("vendor risk")
        self.assertIn("days behind", info["reason"])
        okf_search.VectorSearch._cache = {}
        okf_search.VectorSearch.embedder_factory = None
        saved = okf_embed.missing
        okf_embed.missing = lambda folder=None: "missing numpy"
        try:
            _, _, info = self.search("vendor risk")
            self.assertEqual(info["reason"], "missing numpy")
        finally:
            okf_embed.missing = saved

    def test_auto_is_quiet(self):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            okf_search.main(["vendor risk", "--db", self.db])
        self.assertNotIn("keyword only", out.getvalue())
        self.assertIn("Vendor Risk", out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            okf_search.main(["vendor risk", "--db", self.db, "--json"])
        data = json.loads(out.getvalue())
        self.assertEqual(data["mode"], "keyword only")
        self.assertIn("no vector store", data["reason"])
        self.build()
        okf_search.VectorSearch._cache = {}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            okf_search.main(["vendor risk", "--db", self.db])
        self.assertTrue(out.getvalue().startswith("(keyword + vector)"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            okf_search.main(["vendor risk", "--db", self.db, "--no-vectors"])
        self.assertTrue(out.getvalue().startswith("(keyword only: --no-vectors)"))


    def test_blend_default_limit_and_more_hint(self):
        notes = NOTES + [("Wiki/Food %d.md" % i, "Food %d" % i, "food notes number %d" % i) for i in range(12)]
        os.remove(self.db)
        make_index(self.db, notes)
        paths, _, info = self.search("food")
        self.assertEqual(len(paths), okf_search.DEFAULT_LIMIT)  # no store yet: keyword only
        self.assertGreater(info["more"], 0)
        self.build()
        okf_search.VectorSearch._cache = {}
        paths, hits, info = self.search("food")
        self.assertEqual(info["mode"], "keyword + vector")
        self.assertEqual(len(paths), okf_search.BLEND_LIMIT)
        self.assertEqual(info["more"], 12 - sum(1 for p in paths if p.startswith("Wiki/Food ")))
        text = okf_search.format_hits(hits, "all words", info["more"])
        self.assertIn("more notes match; for a broad question try --limit", text.splitlines()[-1])
        paths, _, _ = self.search("food", limit=20)
        self.assertGreater(len(paths), okf_search.BLEND_LIMIT)


class KeywordHint(unittest.TestCase):
    def test_keyword_more_hint(self):
        d = tempfile.mkdtemp()
        try:
            db = os.path.join(d, "okf_brain.db")
            make_index(db, [("Wiki/N%d.md" % i, "N%d" % i, "shared word") for i in range(13)])
            conn = sqlite3.connect(db)
            info = {}
            hits, how = okf_search.search(conn, "shared", info=info, parts=[])
            conn.close()
            self.assertEqual((len(hits), info["more"]), (okf_search.DEFAULT_LIMIT, 3))
            self.assertTrue(okf_search.format_hits(hits, how, 3).endswith(
                "(3 more notes match; for a broad question try --limit 13)"))
            self.assertNotIn("more notes", okf_search.format_hits(hits[:2], how, 0))
        finally:
            shutil.rmtree(d)



class NoWorkaroundTest(unittest.TestCase):
    def test_cfg_imported_directly(self):
        """No fallback for an older okf_common (specs/vault-install.md)."""
        for name in ("okf_search.py", "okf_embed.py", "okf_vectors.py"):
            with open(os.path.join(ROOT, "cairn", name)) as fh:
                src = fh.read()
            self.assertIn("from okf_common import cfg", src)
            self.assertNotIn("an older okf_common", src, name)


if __name__ == "__main__":
    unittest.main()
