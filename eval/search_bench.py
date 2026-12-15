#!/usr/bin/env python3
"""Score search against a fixed set of queries with known answers (specs/search.md).

    search_bench.py freeze  --dir <bench dir> [--db <live index>]
    search_bench.py run     --dir <bench dir> --set searchset.json --variant ranked [--held-out]
    search_bench.py compare <before.json> <after.json>
    search_bench.py split   --set searchset.json
    search_bench.py queries [--projects ~/.claude/projects] --out candidates.json
    search_bench.py spotcheck --set searchset.json --source agent

No model or network calls. The test set (searchset.json) is private: keep it in the data
folder, never in the repo. Each query:
    {"id": "q01", "query": "vendor risk", "expect": ["Wiki/Note.md", "Wiki/Other.md#Heading"],
     "kind": "words|wording|section|current", "source": "eval|cards|agent|owner",
     "held_out": false}
A hit is any expected answer among the top results; one written "path#Heading" counts
only when that section comes back (whole-note search never returns sections).
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import pathlib
import random
import re
import shutil
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "cairn"))
import okf_search  # noqa: E402

SEED = 12345
KINDS = ("words", "wording", "section", "current")
TOP = 10
KEEP_TUNING_GAIN = 2      # tuning hit@3 must rise by at least this many queries
KEEP_HELD_OUT_LOSS = 1    # held-out hit@3 may fall by at most this many
KEEP_TOKEN_RISE = 0.10    # mean result tokens may rise by at most 10%


class BenchError(Exception):
    pass


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


# ---------- the frozen index ----------

def _ro_uri(path):
    return pathlib.Path(os.path.abspath(path)).as_uri() + "?mode=ro"


def freeze(live_db, bench_dir, today=None):
    """Copy the live index (consistently, via SQLite's backup) into <bench dir>/<date>/."""
    if not os.path.exists(live_db):
        raise BenchError("no index at %s" % live_db)
    day = (today or datetime.date.today()).isoformat()
    out = os.path.join(bench_dir, day)
    os.makedirs(out, exist_ok=True)
    dest = os.path.join(out, "okf_brain.db")
    if os.path.exists(dest):
        raise BenchError("%s already exists: one frozen copy per day" % dest)
    src = sqlite3.connect(_ro_uri(live_db), uri=True)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    return dest


# ---------- the test set ----------

def load_set(path):
    data = read_json(path)
    queries = data["queries"] if isinstance(data, dict) else data
    problems = []
    seen = set()
    for q in queries:
        qid = q.get("id")
        if not qid or qid in seen:
            problems.append("missing or repeated id: %r" % qid)
        seen.add(qid)
        if not q.get("query") or not q.get("expect"):
            problems.append("%s: needs query and expect" % qid)
        if q.get("kind") not in KINDS:
            problems.append("%s: kind must be one of %s" % (qid, ", ".join(KINDS)))
    if problems:
        raise BenchError("test set problems:\n  " + "\n  ".join(problems))
    return queries


def split(queries, seed=SEED, share=0.2):
    """Mark a random fifth of each kind held out (at least one per kind). Deterministic."""
    rng = random.Random(seed)
    for kind in KINDS:
        ids = sorted(q["id"] for q in queries if q["kind"] == kind)
        rng.shuffle(ids)
        n = max(1, int(round(len(ids) * share))) if ids else 0
        held = set(ids[:n])
        for q in queries:
            if q["kind"] == kind:
                q["held_out"] = q["id"] in held
    return queries


# ---------- running a variant ----------

def _old_search(conn, query, limit=TOP):
    """The command agents used before 2026-12-14: no ORDER BY, so row order."""
    try:
        rows = conn.execute("SELECT filepath, snippet(files_fts, 2, '[', ']', '…', 12) FROM files_fts "
                            "WHERE files_fts MATCH ? LIMIT ?", (query, limit)).fetchall()
    except sqlite3.OperationalError:
        rows = []
    hits = [{"path": p, "snippet": s or ""} for p, s in rows]
    text = "\n".join("%s|%s" % (h["path"], h["snippet"]) for h in hits)
    return hits, text


def _ranked_search(conn, query, limit=TOP):
    hits, how = okf_search.search(conn, query, limit=limit)
    return hits, okf_search.format_hits(hits, how)


VARIANTS = {"old": _old_search, "ranked": _ranked_search}


def _hit_rank(hits, expect):
    """1-based rank of the first hit matching any expected answer, or None."""
    for rank, h in enumerate(hits, 1):
        for e in expect:
            path, _, heading = e.partition("#")
            if h.get("path") != path:
                continue
            if not heading:
                return rank
            if heading.strip().lower() in (h.get("section") or "").lower():
                return rank
    return None


def base_copy(db):
    """The frozen copy a database belongs to: itself, or for <frozen>/variants/x.db, <frozen>/okf_brain.db."""
    d = os.path.dirname(os.path.abspath(db))
    if os.path.basename(d) == "variants":
        return os.path.join(os.path.dirname(d), "okf_brain.db")
    return os.path.abspath(db)


def derive(frozen_db, name, transform):
    """Copy a frozen index to <frozen>/variants/<name>.db and apply transform(conn) to the copy.
    Index changes are benchmarked this way, on the same notes as the baseline."""
    out = os.path.join(os.path.dirname(os.path.abspath(frozen_db)), "variants")
    os.makedirs(out, exist_ok=True)
    dest = os.path.join(out, name + ".db")
    if os.path.exists(dest):
        os.remove(dest)
    src = sqlite3.connect(_ro_uri(frozen_db), uri=True)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)
        transform(dst)
        dst.commit()
    finally:
        src.close()
        dst.close()
    return dest


def strip_images(conn):
    """Variant: the index as okf_daemon builds it once data: URIs are skipped (queue 20)."""
    import okf_common
    rows = conn.execute("SELECT rowid, filepath, title, body FROM files_fts WHERE body LIKE '%;base64,%'").fetchall()
    for rowid, path, title, body in rows:
        conn.execute("DELETE FROM files_fts WHERE rowid = ?", (rowid,))
        conn.execute("INSERT INTO files_fts (filepath, title, body) VALUES (?, ?, ?)",
                     (path, title, okf_common.strip_data_uris(body)))
    conn.execute("INSERT INTO files_fts(files_fts) VALUES ('optimize')")
    return len(rows)


TRANSFORMS = {"strip_images": strip_images}


def run(db, queries, variant, include_held_out=False):
    if variant not in VARIANTS:
        raise BenchError("unknown variant %r (have: %s)" % (variant, ", ".join(sorted(VARIANTS))))
    conn = sqlite3.connect(_ro_uri(db), uri=True)
    rows = []
    try:
        for q in queries:
            if q.get("held_out") and not include_held_out:
                continue
            hits, text = VARIANTS[variant](conn, q["query"])
            rows.append({"id": q["id"], "kind": q["kind"], "held_out": bool(q.get("held_out")),
                         "rank": _hit_rank(hits, q["expect"]), "tokens": len(text) // 4,
                         "top": [h["path"] for h in hits[:3]]})
    finally:
        conn.close()
    return {"variant": variant, "db": os.path.abspath(db), "db_hash": file_hash(base_copy(db)),
            "index": os.path.basename(db),
            "date": datetime.date.today().isoformat(), "held_out_included": include_held_out,
            "rows": rows, "metrics": metrics(rows)}


def _summary(rows):
    n = len(rows)
    ranks = [r["rank"] for r in rows]
    return {"n": n,
            "hit1": sum(1 for x in ranks if x == 1),
            "hit3": sum(1 for x in ranks if x and x <= 3),
            "mrr": round(sum(1.0 / x for x in ranks if x) / n, 3) if n else None,
            "tokens": round(sum(r["tokens"] for r in rows) / float(n), 1) if n else None}


def metrics(rows):
    out = {"tuning": _summary([r for r in rows if not r["held_out"]]),
           "held_out": _summary([r for r in rows if r["held_out"]]),
           "kinds": {}}
    for kind in KINDS:
        kr = [r for r in rows if r["kind"] == kind and not r["held_out"]]
        if kr:
            out["kinds"][kind] = _summary(kr)
    return out


def report(result):
    m = result["metrics"]
    lines = ["%s on %s, index %s (copy %s)" % (result["variant"], os.path.basename(os.path.dirname(result["db"])),
                                              result.get("index", ""), result["db_hash"])]

    def line(label, s):
        if not s["n"]:
            return "  %-10s (none)" % label
        return "  %-10s hit@1 %d of %d, hit@3 %d of %d, MRR %.3f, %s tokens" % (
            label, s["hit1"], s["n"], s["hit3"], s["n"], s["mrr"], s["tokens"])
    lines.append(line("tuning", m["tuning"]))
    for kind, s in m["kinds"].items():
        lines.append(line("  " + kind, s))
    if result["held_out_included"]:
        lines.append(line("held out", m["held_out"]))
    return "\n".join(lines)


# ---------- the keep rule ----------

def compare(before, after):
    """Apply the keep rule fixed in specs/search.md. Returns (keep, reasons)."""
    if before["db_hash"] != after["db_hash"]:
        raise BenchError("scored on different index copies (%s vs %s): compare on one frozen copy"
                         % (before["db_hash"], after["db_hash"]))
    b, a = before["metrics"], after["metrics"]
    reasons = []
    gain = a["tuning"]["hit3"] - b["tuning"]["hit3"]
    ok_gain = gain >= KEEP_TUNING_GAIN
    reasons.append("tuning hit@3 %+d (need +%d)" % (gain, KEEP_TUNING_GAIN))
    ok_held = True
    if before["held_out_included"] and after["held_out_included"]:
        loss = b["held_out"]["hit3"] - a["held_out"]["hit3"]
        ok_held = loss <= KEEP_HELD_OUT_LOSS
        reasons.append("held-out hit@3 %+d (may fall by %d)" % (-loss, KEEP_HELD_OUT_LOSS))
    else:
        reasons.append("held out not checked (run both with --held-out at the end of a step)")
    bt, at = b["tuning"]["tokens"] or 0, a["tuning"]["tokens"] or 0
    ok_tokens = bt == 0 or at <= bt * (1 + KEEP_TOKEN_RISE)
    reasons.append("result tokens %.0f -> %.0f (may rise %d%%)" % (bt, at, KEEP_TOKEN_RISE * 100))
    return ok_gain and ok_held and ok_tokens, reasons


# ---------- building the set ----------

_MATCH = re.compile(r"MATCH\s+'((?:[^']|'')+)'", re.I)
_SEARCH = re.compile(r"okf_search\.py[\"']?\s+(\"[^\"]+\"|'[^']+')")


def agent_queries(projects_dir):
    """Full-text query strings agents ran, from Claude Code transcripts. Keeps nothing else."""
    found = {}
    for path in sorted(glob.glob(os.path.join(projects_dir, "*", "*.jsonl"))):
        try:
            fh = open(path, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                if "MATCH" not in line and "okf_search" not in line:
                    continue
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                content = (msg.get("message") or {}).get("content")
                if not isinstance(content, list):
                    continue
                for part in content:
                    if not isinstance(part, dict) or part.get("type") != "tool_use":
                        continue
                    cmd = (part.get("input") or {}).get("command") or ""
                    for m in _MATCH.finditer(cmd):
                        q = m.group(1).replace("''", "'").strip()
                        if q and not q.startswith("<") and q.lower() != "keywords":
                            found[q] = found.get(q, 0) + 1
                    for m in _SEARCH.finditer(cmd):
                        q = m.group(1)[1:-1].strip()
                        if q:
                            found[q] = found.get(q, 0) + 1
    return [{"query": q, "times": n} for q, n in sorted(found.items(), key=lambda x: (-x[1], x[0]))]


def spotcheck(queries, source, n=10, seed=SEED):
    """Pick n labels from one source for the owner to check."""
    pool = sorted((q for q in queries if q.get("source") == source), key=lambda q: q["id"])
    rng = random.Random(seed)
    return rng.sample(pool, min(n, len(pool)))


def spotcheck_passes(agreed, checked):
    """The labeling agent's labels stand only if the owner agrees with at least 8 in 10."""
    return checked > 0 and agreed * 10 >= 8 * checked


# ---------- command line ----------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    f = sub.add_parser("freeze")
    f.add_argument("--dir", required=True)
    f.add_argument("--db", default=okf_search.DB_FILE)
    r = sub.add_parser("run")
    r.add_argument("--dir", required=True, help="the frozen copy's folder, or the bench dir (latest copy)")
    r.add_argument("--set", required=True)
    r.add_argument("--variant", default="ranked")
    r.add_argument("--held-out", action="store_true")
    r.add_argument("--index", help="a variant index from derive (default: the frozen copy)")
    d = sub.add_parser("derive")
    d.add_argument("--dir", required=True, help="the frozen copy's folder")
    d.add_argument("--transform", required=True, choices=sorted(TRANSFORMS))
    c = sub.add_parser("compare")
    c.add_argument("before")
    c.add_argument("after")
    s = sub.add_parser("split")
    s.add_argument("--set", required=True)
    q = sub.add_parser("queries")
    q.add_argument("--projects", default=os.path.expanduser("~/.claude/projects"))
    q.add_argument("--out", required=True)
    k = sub.add_parser("spotcheck")
    k.add_argument("--set", required=True)
    k.add_argument("--source", default="agent")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "freeze":
            print("frozen:", freeze(a.db, a.dir))
        elif a.cmd == "run":
            db = os.path.join(a.dir, "variants", a.index + ".db") if a.index else os.path.join(a.dir, "okf_brain.db")
            if not a.index and not os.path.exists(db):
                days = sorted(d for d in os.listdir(a.dir) if os.path.exists(os.path.join(a.dir, d, "okf_brain.db")))
                if not days:
                    raise BenchError("no frozen copy in %s: run freeze first" % a.dir)
                db = os.path.join(a.dir, days[-1], "okf_brain.db")
            result = run(db, load_set(a.set), a.variant, a.held_out)
            name = "%s%s%s.json" % (a.variant, "__" + a.index if a.index else "", "_final" if a.held_out else "")
            write_json(os.path.join(os.path.dirname(base_copy(db)), name), result)
            print(report(result))
        elif a.cmd == "derive":
            frozen = os.path.join(a.dir, "okf_brain.db")
            n = []
            dest = derive(frozen, a.transform, lambda conn: n.append(TRANSFORMS[a.transform](conn)))
            print("derived %s (%s rows changed)" % (dest, n[0] if n else "?"))
        elif a.cmd == "compare":
            keep, reasons = compare(read_json(a.before), read_json(a.after))
            print(("KEEP" if keep else "REVERT") + "\n  " + "\n  ".join(reasons))
        elif a.cmd == "split":
            data = read_json(a.set)
            queries = data["queries"] if isinstance(data, dict) else data
            load_set(a.set)
            split(queries)
            write_json(a.set, data)
            print("held out: %d of %d" % (sum(1 for x in queries if x["held_out"]), len(queries)))
        elif a.cmd == "queries":
            found = agent_queries(a.projects)
            write_json(a.out, found)
            print("%d distinct queries written to %s" % (len(found), a.out))
        elif a.cmd == "spotcheck":
            for x in spotcheck(load_set(a.set), a.source):
                print("%s  %r  ->  %s" % (x["id"], x["query"], ", ".join(x["expect"])))
        else:
            ap.print_help()
    except BenchError as exc:
        sys.exit("search_bench: %s" % exc)


if __name__ == "__main__":
    main()
