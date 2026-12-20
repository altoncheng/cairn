#!/usr/bin/env python3
"""Snapshot the vault once and build every condition's copy (specs/evaluation.md).

Usage: make_copies.py --vault <vault> --out <eval folder> --tasks <tasks.json>
                      --memory <exported memory .md> [--scripts <folder with okf_daemon.py>] [--seed-db <okf_brain.db>] [--no-index]

The eval folder must be outside the vault (the data folder is the right place).
After this, nothing in the harness reads or writes the real vault.
"""
import argparse
import sys

import evalkit as ek


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tasks", required=True, action="append", help="task file; repeat to add more")
    ap.add_argument("--memory", required=True, help="the owner's exported built-in agent memory")
    ap.add_argument("--scripts", help="folder holding okf_daemon.py and vault_guard.py, to index the full copies")
    ap.add_argument("--seed-db", help="the owner's okf_brain.db, to keep its descriptions (AI stays off)")
    ap.add_argument("--guard-hook", help="the edit checker's hook script, as a path inside the vault "
                    "(e.g. AI/Scripts/vault_guard_hook.sh); installed in the full-system copies")
    ap.add_argument("--no-index", action="store_true")
    ap.add_argument("--work-root", help="where the setups run; must have no CLAUDE.md or .claude/ in any folder "
                    "above it, so not inside your home folder (on macOS, a folder in the Shared user folder)")
    a = ap.parse_args()
    try:
        tasks = ek.load_tasks(a.tasks)
        m = ek.make_copies(a.vault, a.out, tasks, a.memory, index=not a.no_index, scripts=a.scripts, seed_db=a.seed_db, work_root=a.work_root,
                            guard_hook=a.guard_hook)
    except ek.EvalError as exc:
        sys.exit("make_copies: %s" % exc)
    print("snapshot %s: %d conditions in %s" % (m["snapshot_date"], len(tasks.get("conditions") or ek.CONDITIONS), a.out))
    for cond, lines in m["removed_lines"].items():
        print("  %s: removed %d AGENTS.md line(s), kept %d long line(s) that mention it"
              % (cond, len(lines), len(m["kept_mentions"].get(cond, []))))


if __name__ == "__main__":
    main()
