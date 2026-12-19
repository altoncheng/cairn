#!/usr/bin/env python3
"""Turn grades and token counts into tables, a chart and the verdicts (specs/evaluation.md).

Usage: score.py --out <eval folder> --tasks <tasks.json> [--compare <earlier eval folder>]

--compare adds each setup's score change against an earlier run on the tasks both ran,
leaving out this run's held-out set (specs/evaluation-run2.md).

Writes score.md and chart.svg in the eval folder. Uses owner_grades.json if it exists.
"""
import argparse
import os
import sys

import evalkit as ek


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tasks", required=True, action="append", help="task file; repeat to add more")
    ap.add_argument("--compare")
    a = ap.parse_args()
    try:
        tasks = ek.load_tasks(a.tasks)
    except ek.EvalError as exc:
        sys.exit("score: %s" % exc)
    owner = ek.read_json(os.path.join(a.out, "owner_grades.json"))
    agreement = ek.owner_agreement(a.out, owner) if owner else None
    held = {t["id"] for t in tasks["tasks"] if ek.is_held(t, tasks)}
    base = {t["id"] for t in tasks["tasks"]} - held
    parts = []
    for title, only in (("All tasks", None), ("Seen before", base), ("Held out", held)):
        if only is not None and not only:
            continue
        parts += ["## %s" % title, "", ek.render_markdown(ek.score(a.out, tasks, owner, only=only), {})]
    if a.compare:
        parts += ["## Against %s (tasks both runs ran, this run's held-out set left out)" % os.path.basename(a.compare.rstrip("/")), "",
                  "| Condition | Tasks | Score change | 90% interval |", "|---|---|---|---|"]
        for cond, c in ek.compare_runs(a.out, a.compare, tasks, only=base).items():
            parts.append("| %s | %d | %+.2f | %+.2f to %+.2f |" % (cond, c["tasks"], c["change"], *c["interval"]))
        parts += ["", "The notes changed between the runs too: a difference is the system and the vault.", ""]
    tables = ek.score(a.out, tasks, owner)
    v = ek.verdicts(tables, a.out, tasks, owner)
    parts.append(ek.render_markdown({}, v, agreement))
    with open(os.path.join(a.out, "score.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    pts = {c: (t["score"], t["tokens_per_run"]) for c, t in tables.items() if t["tokens_per_run"] is not None}
    with open(os.path.join(a.out, "chart.svg"), "w", encoding="utf-8") as fh:
        fh.write(ek.render_svg(pts))
    print("\n".join(parts))


if __name__ == "__main__":
    main()
