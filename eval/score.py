#!/usr/bin/env python3
"""Turn grades and token counts into tables, a chart and the verdicts (specs/evaluation.md).

Usage: score.py --out <eval folder> --tasks <tasks.json>

Writes score.md and chart.svg in the eval folder. Uses owner_grades.json if it exists.
"""
import argparse
import os
import sys

import evalkit as ek


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tasks", required=True)
    a = ap.parse_args()
    try:
        tasks = ek.load_tasks(a.tasks)
    except ek.EvalError as exc:
        sys.exit("score: %s" % exc)
    owner = ek.read_json(os.path.join(a.out, "owner_grades.json"))
    agreement = ek.owner_agreement(a.out, owner) if owner else None
    held = {t["id"] for t in tasks["tasks"] if t.get("held_out")}
    base = {t["id"] for t in tasks["tasks"]} - held
    parts = []
    for title, only in (("All tasks", None), ("First 13 (seen before)", base), ("Held out", held)):
        if only is not None and not only:
            continue
        parts += ["## %s" % title, "", ek.render_markdown(ek.score(a.out, tasks, owner, only=only), {})]
    tables = ek.score(a.out, tasks, owner)
    v = ek.verdicts(tables, a.out, tasks, owner)
    parts.append(ek.render_markdown({}, v, agreement))
    with open(os.path.join(a.out, "score.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    pts = {c: (t["score"], t["per_task_tokens"]) for c, t in tables.items() if t["per_task_tokens"] is not None}
    with open(os.path.join(a.out, "chart.svg"), "w", encoding="utf-8") as fh:
        fh.write(ek.render_svg(pts))
    print("\n".join(parts))


if __name__ == "__main__":
    main()
