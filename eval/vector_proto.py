#!/usr/bin/env python3
"""Prototype (queue 21): does local vector search close the wording gap?

    vector_proto.py embed --dir <frozen dir> [--index strip_images]
    vector_proto.py run   --dir <frozen dir> --set searchset.json --mode vector|hybrid [--index strip_images] [--held-out]

Throwaway: not part of Cairn's indexer. Embeds the notes of a frozen index with the
all-MiniLM-L6-v2 ONNX model that ChromaDB keeps in ~/.cache/chroma (local; no download,
no paid API), as ~150-word chunks with the note title in front. A note's vector score is
its best chunk. "hybrid" blends the keyword ranking and the vector ranking by reciprocal
rank fusion (score = sum of 1/(60 + rank)). Results go through search_bench's scoring, so
they compare with the keyword runs on the same frozen copy.

Needs Python 3.8+ with numpy and chromadb (Homebrew python3 here), not cron's 3.7.
"""
import argparse
import os
import re
import sqlite3
import sys

os.environ.setdefault("HF_HUB_OFFLINE", "1")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import search_bench as sb  # noqa: E402
import okf_search  # noqa: E402

CHUNK_WORDS = 150
RRF_K = 60
POOL = 50


def chunks(title, body):
    words = (body or "").split()
    if not words:
        return [title]
    out = []
    for i in range(0, len(words), CHUNK_WORDS):
        out.append("%s: %s" % (title, " ".join(words[i:i + CHUNK_WORDS])))
    return out


def _db(args):
    return os.path.join(args.dir, "variants", args.index + ".db") if args.index else os.path.join(args.dir, "okf_brain.db")


def _store(args):
    return os.path.join(args.dir, "vectors_%s.npz" % (args.index or "base"))


def embed(db, store, batch=64):
    import numpy as np
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
    ef = ONNXMiniLM_L6_V2()
    conn = sqlite3.connect(sb._ro_uri(db), uri=True)
    rows = conn.execute("SELECT filepath, title, body FROM files_fts").fetchall()
    conn.close()
    texts, owners = [], []
    for path, title, body in rows:
        for c in chunks(title, body):
            texts.append(c)
            owners.append(path)
    vecs = []
    for i in range(0, len(texts), batch):
        vecs.extend(ef(texts[i:i + batch]))
        if i % (batch * 20) == 0:
            print("  %d of %d chunks" % (i, len(texts)), flush=True)
    m = np.asarray(vecs, dtype="float32")
    m /= np.linalg.norm(m, axis=1, keepdims=True) + 1e-9
    np.savez_compressed(store, vectors=m, owners=np.asarray(owners))
    return len(rows), len(texts)


class Vectors(object):
    def __init__(self, store):
        import numpy as np
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
        d = np.load(store)
        self.np, self.m, self.owners = np, d["vectors"], list(d["owners"])
        self.ef = ONNXMiniLM_L6_V2()

    def rank(self, query, parts=None):
        np = self.np
        words = re.findall(r"\w+", query.replace('"', " "))
        text = " ".join(w for w in words if w not in ("AND", "OR", "NOT", "NEAR"))
        q = np.asarray(self.ef([text])[0], dtype="float32")
        q /= np.linalg.norm(q) + 1e-9
        sims = self.m @ q
        best = {}
        for idx in np.argsort(-sims)[:POOL * 20]:
            p = self.owners[idx]
            if p not in best:
                best[p] = float(sims[idx])
        ordered = [p for p, _ in sorted(best.items(), key=lambda kv: -kv[1])]
        return [p for p in ordered if not okf_search.is_archived(p, parts)][:POOL]


def make_variant(vectors, mode):
    def search(conn, query, limit=sb.TOP):
        vec = vectors.rank(query)
        if mode == "vector":
            paths = vec[:limit]
        else:
            kw, _ = okf_search.search(conn, query, limit=POOL)
            score = {}
            for ranking in ([h["path"] for h in kw], vec):
                for r, p in enumerate(ranking, 1):
                    score[p] = score.get(p, 0.0) + 1.0 / (RRF_K + r)
            paths = [p for p, _ in sorted(score.items(), key=lambda kv: -kv[1])][:limit]
        hits = [{"path": p} for p in paths]
        text = okf_search.format_hits([dict(path=p, date="", type="", description="", snippet="") for p in paths],
                                      "as given")
        return hits, text
    return search


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    e = sub.add_parser("embed")
    e.add_argument("--dir", required=True)
    e.add_argument("--index")
    r = sub.add_parser("run")
    r.add_argument("--dir", required=True)
    r.add_argument("--index")
    r.add_argument("--set", required=True)
    r.add_argument("--mode", choices=["vector", "hybrid"], required=True)
    r.add_argument("--held-out", action="store_true")
    a = ap.parse_args()
    if a.cmd == "embed":
        notes, n = embed(_db(a), _store(a))
        print("embedded %d notes as %d chunks -> %s" % (notes, n, _store(a)))
    elif a.cmd == "run":
        name = "vproto_" + a.mode
        sb.VARIANTS[name] = make_variant(Vectors(_store(a)), a.mode)
        result = sb.run(_db(a), sb.load_set(a.set), name, a.held_out)
        out = "%s%s%s.json" % (name, "__" + a.index if a.index else "", "_final" if a.held_out else "")
        sb.write_json(os.path.join(a.dir, out), result)
        print(sb.report(result))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
