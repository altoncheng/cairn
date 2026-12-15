"""Tests for eval/search_bench.py (specs/search.md)."""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "eval"))
import search_bench as sb  # noqa: E402
import okf_embed  # noqa: E402
import okf_search  # noqa: E402
import okf_vectors  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import numpy as np
except ImportError:
    np = None


def make_db(path):
    conn = sqlite3.connect(path)
    conn.execute("CREATE VIRTUAL TABLE files_fts USING fts5(filepath UNINDEXED, title, body, "
                 "tokenize='porter unicode61')")
    conn.execute("CREATE TABLE files (filepath TEXT PRIMARY KEY, mtime REAL, type TEXT, "
                 "description TEXT, last_updated TEXT)")
    rows = [("Wiki/Trading.md", "Trading", "risk risk vendor"),
            ("Wiki/Manufacturing.md", "Manufacturing", "a vendor and some risk"),
            ("Wiki/Vendor Risk.md", "Vendor Risk", "how to assess a vendor"),
            ("Wiki/Shooting.md", "Shooting", "elbow at the brow, follow through")]
    for p, t, b in rows:
        conn.execute("INSERT INTO files_fts VALUES (?, ?, ?)", (p, t, b))
        conn.execute("INSERT INTO files VALUES (?, 1765000000, 'Reference', ?, NULL)", (p, t))
    conn.commit()
    conn.close()


QUERIES = [
    {"id": "q1", "query": "vendor risk", "expect": ["Wiki/Vendor Risk.md"], "kind": "words", "source": "agent"},
    {"id": "q2", "query": "assess", "expect": ["Wiki/Vendor Risk.md"], "kind": "words", "source": "agent"},
    {"id": "q3", "query": "jumpshot form", "expect": ["Wiki/Shooting.md"], "kind": "wording", "source": "cards"},
    {"id": "q4", "query": "elbow", "expect": ["Wiki/Shooting.md#Form"], "kind": "section", "source": "owner"},
    {"id": "q5", "query": "follow through", "expect": ["Wiki/Shooting.md"], "kind": "current", "source": "eval"},
]


class Bench(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.live = os.path.join(self.tmp, "live dir", "okf_brain.db")
        os.makedirs(os.path.dirname(self.live))
        make_db(self.live)
        self.bench = os.path.join(self.tmp, "bench")
        self.db = sb.freeze(self.live, self.bench)
        self.queries = [dict(q) for q in QUERIES]

    def test_freeze_copies_once_per_day(self):
        self.assertTrue(os.path.exists(self.db))
        self.assertEqual(sb.file_hash(self.db), sb.file_hash(self.db))
        with self.assertRaises(sb.BenchError):
            sb.freeze(self.live, self.bench)

    def test_bench_report(self):
        res = sb.run(self.db, self.queries, "ranked", include_held_out=True)
        m = res["metrics"]
        self.assertEqual(m["tuning"]["n"], 5)
        self.assertEqual(m["tuning"]["hit1"], 3)  # q1, q2, q5; q3 has no shared words; q4 wants a section
        self.assertIn("wording", m["kinds"])
        self.assertGreater(m["tuning"]["tokens"], 0)
        text = sb.report(res)
        self.assertIn("hit@1 3 of 5", text)

    def test_old_variant_is_unranked(self):
        old = sb.run(self.db, self.queries[:1], "old")
        new = sb.run(self.db, self.queries[:1], "ranked")
        self.assertEqual(old["rows"][0]["top"][0], "Wiki/Trading.md")  # row order
        self.assertEqual(new["rows"][0]["rank"], 1)

    def test_section_expected(self):
        self.assertIsNone(sb._hit_rank([{"path": "Wiki/Shooting.md"}], ["Wiki/Shooting.md#Form"]))
        self.assertEqual(sb._hit_rank([{"path": "Wiki/Shooting.md", "section": "Shooting › Form"}],
                                      ["Wiki/Shooting.md#Form"]), 1)

    def test_held_out_seed(self):
        qs = [{"id": "w%d" % i, "query": "x", "expect": ["a"], "kind": k}
              for i, k in enumerate(["words"] * 10 + ["wording"] * 5)]
        a = [q["held_out"] for q in sb.split([dict(q) for q in qs])]
        b = [q["held_out"] for q in sb.split([dict(q) for q in qs])]
        self.assertEqual(a, b)
        held = [q for q in sb.split(qs) if q["held_out"]]
        self.assertEqual(sum(1 for q in held if q["kind"] == "words"), 2)
        self.assertEqual(sum(1 for q in held if q["kind"] == "wording"), 1)

    def test_held_out_not_scored_unless_asked(self):
        self.queries[0]["held_out"] = True
        res = sb.run(self.db, self.queries, "ranked")
        self.assertEqual(res["metrics"]["tuning"]["n"], 4)
        self.assertEqual(res["metrics"]["held_out"]["n"], 0)

    def test_compare_needs_same_copy(self):
        a = sb.run(self.db, self.queries, "old")
        b = dict(sb.run(self.db, self.queries, "ranked"), db_hash="other")
        with self.assertRaises(sb.BenchError):
            sb.compare(a, b)

    def test_keep_rule(self):
        def res(hit3, tokens, held=None):
            m = {"tuning": {"hit3": hit3, "tokens": tokens}, "held_out": {"hit3": held or 0}}
            return {"db_hash": "x", "metrics": m, "held_out_included": held is not None}
        self.assertTrue(sb.compare(res(10, 100), res(12, 110))[0])
        self.assertFalse(sb.compare(res(10, 100), res(11, 100))[0])     # gain too small
        self.assertFalse(sb.compare(res(10, 100), res(12, 111))[0])     # tokens up > 10%
        self.assertFalse(sb.compare(res(10, 100, 5), res(12, 100, 3))[0])  # held out fell 2
        self.assertTrue(sb.compare(res(10, 100, 5), res(12, 100, 4))[0])

    def test_unfinished_set_refused(self):
        path = os.path.join(self.tmp, "set.json")
        with open(path, "w") as fh:
            json.dump({"queries": [{"id": "a", "query": "x", "expect": [], "kind": "odd"}]}, fh)
        with self.assertRaises(sb.BenchError) as cm:
            sb.load_set(path)
        self.assertIn("needs query and expect", str(cm.exception))
        self.assertIn("kind must be", str(cm.exception))

    def test_transcript_queries(self):
        proj = os.path.join(self.tmp, "projects", "p")
        os.makedirs(proj)
        cmd1 = "sqlite3 db \"SELECT filepath FROM files_fts WHERE files_fts MATCH 'vendor risk' LIMIT 10;\""
        cmd2 = "python3 cairn/okf_search.py \"basketball form\""
        lines = [{"message": {"content": [{"type": "tool_use", "input": {"command": c}}]}} for c in (cmd1, cmd2, cmd1)]
        lines.append({"message": {"content": [{"type": "text", "text": "MATCH 'secret words'"}]}})
        lines.append({"message": {"content": [{"type": "tool_use", "input": {"command": "x MATCH 'keywords'"}}]}})
        with open(os.path.join(proj, "s.jsonl"), "w") as fh:
            fh.write("\n".join(json.dumps(l) for l in lines) + "\nnot json MATCH\n")
        found = sb.agent_queries(os.path.join(self.tmp, "projects"))
        self.assertEqual(found, [{"query": "vendor risk", "times": 2}, {"query": "basketball form", "times": 1}])

    def test_spot_check_gate(self):
        qs = [{"id": "a%02d" % i, "source": "agent"} for i in range(30)] + [{"id": "o1", "source": "owner"}]
        pick = sb.spotcheck(qs, "agent")
        self.assertEqual(len(pick), 10)
        self.assertEqual(pick, sb.spotcheck(qs, "agent"))
        self.assertTrue(all(q["source"] == "agent" for q in pick))
        self.assertTrue(sb.spotcheck_passes(8, 10))
        self.assertFalse(sb.spotcheck_passes(7, 10))
        self.assertFalse(sb.spotcheck_passes(0, 0))

    def test_derived_variant_compares_with_its_base(self):
        conn = sqlite3.connect(self.db)
        conn.execute("INSERT INTO files_fts VALUES ('Wiki/Pic.md', 'Pic', 'garden data:image/png;base64,QUJDRA== tomato')")
        conn.commit()
        conn.close()
        base = sb.run(self.db, self.queries, "ranked")
        dest = sb.derive(self.db, "strip_images", sb.strip_images)
        self.assertEqual(sb.base_copy(dest), os.path.abspath(self.db))
        body = sqlite3.connect(dest).execute("SELECT body FROM files_fts WHERE filepath='Wiki/Pic.md'").fetchone()[0]
        self.assertNotIn("QUJDRA", body)
        self.assertIn("tomato", body)
        variant = sb.run(dest, self.queries, "ranked")
        self.assertEqual(base["db_hash"], variant["db_hash"])
        sb.compare(base, variant)  # same base copy: no error

    def test_split_keeps_existing_flags(self):
        qs = [{"id": "w%d" % i, "query": "x", "expect": ["a"], "kind": "words"} for i in range(10)]
        sb.split(qs)
        before = {q["id"]: q["held_out"] for q in qs}
        qs += [{"id": "n%d" % i, "query": "x", "expect": ["a"], "kind": "words"} for i in range(10)]
        sb.split(qs, tag="v2")
        self.assertEqual({q["id"]: q["held_out"] for q in qs if q["id"] in before}, before)
        self.assertEqual(sum(1 for q in qs if q["held_out"] == "v2"), 2)
        self.assertTrue(all(q["held_out"] in (False, "v2") for q in qs if q["id"].startswith("n")))

    def test_compare_lists_lost_phrases(self):
        self.queries.append({"id": "q6", "query": '"vendor risk"', "expect": ["Wiki/Vendor Risk.md"],
                             "kind": "words", "source": "agent"})
        base = sb.run(self.db, self.queries, "ranked")
        after = json.loads(json.dumps(base))
        for r in after["rows"]:
            if r["id"] == "q6":
                r["rank"] = None
        _, reasons = sb.compare(base, after)
        self.assertIn("exact lookups lost from the top 3 (reported, not a gate): q6", reasons)
        self.assertEqual(sb.lost_phrases(base, base), [])

    def test_held_tag(self):
        self.queries[0]["held_out"] = True
        self.queries[1]["held_out"] = "v2"
        res = sb.run(self.db, self.queries, "ranked", include_held_out=True)
        self.assertEqual(res["metrics"]["held_out_by_tag"]["v2"]["n"], 1)
        _, reasons = sb.compare(res, res, held_tag="v2")
        self.assertTrue(any(r.startswith("held-out v2 hit@3") for r in reasons))
        with self.assertRaises(sb.BenchError):
            sb.compare(res, res, held_tag="v3")

    def test_blend_run_refuses_keyword_only(self):
        with self.assertRaises(sb.BenchError) as cm:
            sb.run(self.db, self.queries, "blend")
        self.assertIn("fell back to keyword only", str(cm.exception))


@unittest.skipIf(np is None, "needs numpy")
class BenchVectors(unittest.TestCase):
    def setUp(self):
        import test_vectors
        self.tv = test_vectors
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "okf_brain.db")
        make_db(self.db)
        conn = sqlite3.connect(self.db)
        conn.execute("ALTER TABLE files ADD COLUMN content_hash TEXT")
        conn.commit()
        conn.close()
        okf_search.VectorSearch.embedder_factory = test_vectors.StubEmbedder
        okf_search.VectorSearch._cache = {}
        self.queries = [dict(q) for q in QUERIES]

    def tearDown(self):
        okf_search.VectorSearch.embedder_factory = None
        okf_search.VectorSearch._cache = {}
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_freeze_builds_vectors(self):
        live = os.path.join(self.dir, "live.db")
        shutil.copyfile(self.db, live)
        dest = sb.freeze(live, os.path.join(self.dir, "bench"))
        saved = okf_embed.missing
        okf_embed.missing = lambda folder=None: ""
        try:
            okf_vectors.build(dest, okf_vectors.store_for(dest), embedder=self.tv.StubEmbedder(),
                              log=lambda *a: None)
        finally:
            okf_embed.missing = saved
        self.assertTrue(os.path.exists(okf_vectors.store_for(dest)))
        res = sb.run(dest, self.queries, "blend")
        self.assertEqual(res["metrics"]["tuning"]["n"], 5)
        msgs = []
        okf_embed.missing = lambda folder=None: "missing numpy"
        try:
            self.assertIsNone(sb.build_vectors(dest, log=msgs.append))
        finally:
            okf_embed.missing = saved
        self.assertIn("no vectors", msgs[0])

    def test_weight_grid_recorded(self):
        okf_vectors.build(self.db, okf_vectors.store_for(self.db), embedder=self.tv.StubEmbedder(),
                          log=lambda *a: None)
        g = sb.grid(self.db, self.queries)
        self.assertEqual(len(g["pairs"]), len(sb.GRID_SYNTAX) * len(sb.GRID_PLAIN))
        self.assertEqual((tuple(g["default"]["syntax"]), tuple(g["default"]["plain"])),
                         (okf_search.WEIGHTS["syntax"], okf_search.WEIGHTS["plain"]))
        if g["best"]["metrics"]["hit3"] - g["default"]["metrics"]["hit3"] < sb.KEEP_TUNING_GAIN:
            self.assertIs(g["adopt"], g["default"])
        self.assertNotIn("_grid", sb.VARIANTS)

