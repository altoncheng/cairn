#!/usr/bin/env python3
"""Run the tasks headless in each condition's copy, task by task (specs/evaluation.md).

Usage: run.py --out <eval folder> --tasks <tasks.json> [--max-runs N] [--fixed] [--model sonnet]

Resumable: a run whose result file exists is skipped, so run it once a day with
--max-runs to spread the work. --fixed measures what each condition loads before
doing anything (one no-tool run per condition); do it once, before or after.
"""
import argparse
import os
import sys

import evalkit as ek


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tasks", required=True, action="append", help="task file; repeat to add more")
    ap.add_argument("--max-runs", type=int)
    ap.add_argument("--fixed", action="store_true")
    ap.add_argument("--model", default="sonnet")
    a = ap.parse_args()
    try:
        tasks = ek.load_tasks(a.tasks)
        runner = ek.cli_runner(a.model)
        if a.fixed:
            print("fixed-token runs:", ek.run_fixed(a.out, runner))
            return
        n = ek.run_all(a.out, tasks, runner, max_runs=a.max_runs)
    except ek.EvalError as exc:
        sys.exit("run: %s" % exc)
    left = sum(1 for tid, cond, r in ek.run_plan(tasks) if not os.path.exists(ek.result_path(a.out, cond, tid, r)))
    print("ran %d; %d left" % (n, left))


if __name__ == "__main__":
    main()
