#!/usr/bin/env python3
"""Grade every answer blind against the key, and make the owner's calibration sheet.

Usage: grade.py --out <eval folder> --tasks <tasks.json> [--model opus]
       grade.py --out <eval folder> --owner-sheet [--n 40]

The sheet (owner_sheet.json) has no condition names. Fill in each "grade" with
right, partly or wrong *before* looking at the model's grades, then save it as
owner_grades.json ({"a001": "right", ...}) for score.py.
"""
import argparse
import sys

import evalkit as ek


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tasks", action="append", help="task file; repeat to add more")
    ap.add_argument("--model", default="opus")
    ap.add_argument("--owner-sheet", action="store_true")
    ap.add_argument("--n", type=int, default=40)
    a = ap.parse_args()
    try:
        if a.owner_sheet:
            print("owner sheet: %d answers" % len(ek.owner_sheet(a.out, a.n)))
            return
        if not a.tasks:
            sys.exit("grade: --tasks is required")
        print("graded %d" % ek.grade_all(a.out, ek.load_tasks(a.tasks), ek.cli_grader(a.model)))
    except ek.EvalError as exc:
        sys.exit("grade: %s" % exc)


if __name__ == "__main__":
    main()
