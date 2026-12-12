#!/usr/bin/env python3
"""
Vault integrity guard: the deterministic check behind the Claude Code hook.

Run standalone:   python3 vault_guard.py            (strict: every watched note)
As the hook:      python3 vault_guard.py --hook   (Claude Code hook JSON on stdin)
Check some files: python3 vault_guard.py --target "<relpath>" ["<relpath>" ...]
Accept a change:  python3 vault_guard.py --accept "<relpath>"
First baseline:   python3 vault_guard.py --init

TARGET MODE: you edit notes all the time outside the AI (Obsidian, phone, sync).
Strict-checking the whole vault on every AI edit blamed the AI for your writing
and re-fired the same alert on every edit. In --target mode only the files the AI
just wrote are checked strictly; drift in any OTHER note is treated as yours and
absorbed into the baseline silently. Nothing is lost: the replaced baseline copy
goes to vault-guard/history/<timestamp>/ and each absorption is logged to
vault-guard/absorbed.log. Sync conflict copies still fail hard. The hook also
checks notes changed by shell commands, so scripted edits are caught too.

Exits non-zero on damage: the agent must stop and look.

The baseline protects from the moment it's taken; it can't audit earlier edits.

Checks:
  1. file set matches the baseline by name; no sync conflict copies ("Name N.md" beside "Name.md")
  2. every note's ordered content text matches the baseline (append-only edits by
     you are allowed and reported, mutation/deletion fails)
  3. table blocks match baseline block-for-block
  4. multi-line paragraph grouping matches baseline
  5. no bare list/heading markers
  6. no blank lines between bullets
"""
import os, re, sys, shutil, time

# The BASELINE (a copy of every watched note) deliberately lives outside the vault
# with the other derived data: megabytes of duplicated Markdown in a synced folder
# get copied to every device. Override with OKF_DATA_DIR.
from okf_common import DATA_DIR as OKF, VAULT_PATH as V, cfg
BASE = os.path.join(OKF, "vault-guard", "baseline")
HIST = os.path.join(OKF, "vault-guard", "history", time.strftime("%Y%m%d-%H%M%S"))
ALOG = os.path.join(OKF, "vault-guard", "absorbed.log")


# Notes never content-checked, matched by FILE NAME rather than path so a
# folder reorganization doesn't silently stop excluding them (that happened):
# generated notes, old single-file kanban boards. Set in config: guard.skip_names.
EX_NAMES = set(cfg("guard", "skip_names"))

# Bases kanban card folders: one note per card in "<Board>/", with "<Board>.base"
# beside the folder (or inside it). Cards are created, moved and trashed
# constantly by you and by scheduled jobs, and real titles like "Halo 3" beside
# "Halo" look exactly like sync conflict copies, so the whole folder is skipped,
# matched by layout rather than by name so new boards are covered too.
def is_card_dir(dp):
    dp = os.path.normpath(dp)
    name = os.path.basename(dp) + ".base"
    return (os.path.isfile(os.path.join(os.path.dirname(dp), name))
            or os.path.isfile(os.path.join(dp, name)))

# Notes you write by hand (journal, logs). Content, table and paragraph checks
# still apply, but the cosmetic checks (blank lines between bullets, bare markers)
# don't: those catch an AI's formatting regressions, and your own fresh entries
# are your own formatting. Set in config: guard.own_writing (the journal is
# always included).
LIVE = set(cfg("guard", "own_writing")) | {cfg("journal", "file")}

B = re.compile(r"^([ \t]*)([-*+]|\d+[.)])[ \t]+(.*)$")
H = re.compile(r"^(#{1,6})[ \t]+(.*)$")
FENCE = re.compile(r"^[ \t]*(```|~~~)")

fails, appends, absorbed = [], [], []


def body(t):
    if t.startswith("---\n"):
        i = t.find("\n---", 3)
        if i != -1:
            return t[t.find("\n", i + 1) + 1:]
    return t


def norm(s):
    s = s.replace("​", "").replace(" ", " ")
    return re.sub(r"\s+", "", s).replace("\\*", "*").replace("\\_", "_")


def payloads(t):
    out, fence = [], False
    for line in body(t).split("\n"):
        if FENCE.match(line):
            fence = not fence
            out.append("```")
            continue
        if fence:
            out.append(norm(line))
            continue
        if not line.strip():
            continue
        m = H.match(line)
        if m:
            out.append(norm(m.group(2)))
            continue
        m = B.match(line)
        if m:
            out.append(norm(m.group(3)))
            continue
        out.append(norm(line))
    return [x for x in out if x]


def table_blocks(t):
    out, cur = [], 0
    for l in t.split("\n"):
        if l.lstrip().startswith("|"):
            cur += 1
        else:
            if cur:
                out.append(cur)
            cur = 0
    if cur:
        out.append(cur)
    return out


def para_runs(t):
    r, cur, fence = [], 0, False
    for l in body(t).split("\n"):
        if FENCE.match(l):
            fence = not fence
            cur = 0
            continue
        if fence:
            continue
        p = l.strip() and not B.match(l) and not H.match(l) and not l.lstrip().startswith("|")
        if p:
            cur += 1
        else:
            if cur > 1:
                r.append(cur)
            cur = 0
    if cur > 1:
        r.append(cur)
    return r


def is_subsequence(small, big):
    """True if every line of `small` appears in `big` in the same order."""
    it = iter(big)
    return all(x in it for x in small)


WATCHED = tuple(cfg("guard", "watched"))  # AI/ is never baselined; vault-root files aren't scanned


def accept(rel):
    rel = os.path.normpath(rel)
    if not rel.startswith(WATCHED):
        # A baseline copy of a file the scan never visits reads as "FILE
        # DISAPPEARED" on every later run (AGENTS.md and index.md, 2026-12-09).
        print(f"not watched, nothing to accept: {rel}")
        return
    src, dst = os.path.join(V, rel), os.path.join(BASE, rel)
    if not os.path.exists(src):
        # A note deliberately deleted or moved: drop its baseline copy (2026-12-11).
        if os.path.exists(dst):
            os.remove(dst)
        print(f"baseline dropped (note is gone): {rel}")
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    print(f"baseline refreshed: {rel}")


def absorb(rel, why):
    """Take a non-target change as yours: back up the old baseline copy, then
    refresh it (or drop it, if the note is gone)."""
    old, src = os.path.join(BASE, rel), os.path.join(V, rel)
    if os.path.exists(old):
        bak = os.path.join(HIST, rel)
        os.makedirs(os.path.dirname(bak), exist_ok=True)
        shutil.copy2(old, bak)
    if os.path.exists(src):
        os.makedirs(os.path.dirname(old), exist_ok=True)
        shutil.copy2(src, old)
    elif os.path.exists(old):
        os.remove(old)
    absorbed.append(f"{rel} ({why})")
    with open(ALOG, "a", encoding="utf-8") as fh:
        fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{why}\t{rel}\n")


def watched_notes():
    """Vault-relative paths of the watched notes (card folders skipped)."""
    md = []
    for base in (w.strip("/") for w in WATCHED):
        for dp, dn, fn in os.walk(os.path.join(V, base)):
            if "/venv/" in dp or "__pycache__" in dp or is_card_dir(dp):
                dn[:] = []  # skip the whole card folder, Archive/ and Repeats/ included
                continue
            md += [os.path.relpath(os.path.join(dp, f), V) for f in fn if f.endswith(".md")]
    return md


def init():
    """Take the first baseline: copy every watched note that has no baseline copy yet."""
    n = 0
    for rel in watched_notes():
        dst = os.path.join(BASE, rel)
        if not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(V, rel), dst)
            n += 1
    print(f"baseline: {n} note(s) added under {BASE}")


DAMAGE = re.compile(r"CONTENT CHANGED|TABLE STRUCTURE|PARAGRAPH GROUPING|conflict copy|"
                    r"FILE DISAPPEARED|MISSING|BARE MARKER|BLANK LINE BETWEEN BULLETS")


def hook(stdin=None):
    """Claude Code hook entry point (JSON on stdin). Register it three ways:

      PostToolUse  Write|Edit|NotebookEdit  check the file the agent wrote
      PreToolUse   Bash                     stamp the start time
      PostToolUse  Bash                     check every watched note the command changed

    The Bash pair closes a blind spot: edits made with sed or scripts never fired the
    file hook, so the next edit absorbed them as if you had made them. Exits 2 (which
    wakes the agent) only for damage; new or moved files are reported without
    interrupting. Pure Python, so it needs no jq and works on any OS.
    """
    import json
    try:
        payload = json.load(stdin or sys.stdin)
    except ValueError:
        return 0
    event, tool = payload.get("hook_event_name", ""), payload.get("tool_name", "")
    targets = []
    if tool == "Bash":
        use_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(payload.get("tool_use_id") or ""))
        if not use_id:
            return 0
        stamps = os.path.join(OKF, "vault-guard", "bash-stamps")
        stamp = os.path.join(stamps, use_id)
        if event == "PreToolUse":
            os.makedirs(stamps, exist_ok=True)
            for f in os.listdir(stamps):  # stamps orphaned by denied or failed commands
                fp = os.path.join(stamps, f)
                if time.time() - os.path.getmtime(fp) > 86400:
                    os.remove(fp)
            open(stamp, "w").close()
            t = time.time() - 2  # a write in the same second as the stamp must count
            os.utime(stamp, (t, t))
            return 0
        if not os.path.exists(stamp):
            return 0
        since = os.path.getmtime(stamp)
        os.remove(stamp)
        targets = [r for r in watched_notes() if os.path.getmtime(os.path.join(V, r)) >= since]
    else:
        ti, tr = payload.get("tool_input") or {}, payload.get("tool_response") or {}
        f = ti.get("file_path") or (tr.get("filePath") if isinstance(tr, dict) else "") or ""
        vault = os.path.realpath(V)
        f = os.path.realpath(f) if f else ""
        if f.startswith(vault + os.sep):
            targets = [os.path.relpath(f, vault)]
    if not targets:
        return 0
    import subprocess
    out = subprocess.run([sys.executable, os.path.abspath(__file__), "--target"] + targets,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True).stdout
    if "ALL CHECKS PASSED" in out:
        return 0
    damage = [l for l in out.splitlines() if DAMAGE.search(l)]
    new = [l for l in out.splitlines() if "NEW FILE" in l]
    me = os.path.abspath(__file__)
    if damage:
        print(json.dumps({"systemMessage": "vault_guard (%s): DAMAGE DETECTED\n%s\n\nStop and inspect before "
              "further edits. Accept intentional changes with:\n  python3 \"%s\" --accept \"<relpath>\""
              % (tool, "\n".join(damage), me)}))
        return 2
    if new:
        print(json.dumps({"systemMessage": "vault_guard: new or moved file(s) noticed:\n%s\n"
              "Baseline when convenient: vault_guard.py --accept \"<relpath>\"" % "\n".join(new)}))
    return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--hook":
        sys.exit(hook())
    if len(sys.argv) > 2 and sys.argv[1] == "--accept":
        accept(sys.argv[2])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--init":
        init()
        return
    if not os.path.isdir(BASE):
        print("No baseline yet. Take one with: python3 vault_guard.py --init")
        return
    # --target takes one or more paths. All files a single Bash command touched
    # must be checked in ONE run: checking them one at a time would absorb the
    # second as yours while checking the first.
    targets = None
    if len(sys.argv) > 2 and sys.argv[1] == "--target":
        targets = set(sys.argv[2:])

    md = watched_notes()
    # Report file-set drift BY NAME rather than as a bare count: you add
    # notes while this runs, and "count is 195, expected 194" costs a round trip
    # to find out which. Still fails hard: an unexplained addition is what a
    # sync conflict copy looks like.
    known = set()
    for dp, dn, fn in os.walk(BASE):
        if is_card_dir(os.path.join(V, os.path.relpath(dp, BASE))):
            dn[:] = []
            continue
        for f in fn:
            if f.endswith(".md"):
                known.add(os.path.relpath(os.path.join(dp, f), BASE))
    known |= {p for p in md if p.startswith("AI/")}  # AI/ is never baselined
    have = set(md)
    conflicts = set()
    for p in md:
        m = re.match(r"^(.*) \d{1,2}\.md$", p)
        if m and (m.group(1) + ".md") in have:
            conflicts.add(p)
            fails.append(f"sync conflict copy: {p}")
    for p in sorted(set(md) - known - conflicts):
        if targets is not None:
            absorb(p, "new")  # baseline new notes so they're protected from here on
        else:
            fails.append(f"NEW FILE (accept it if it's yours): {p}")
    for p in sorted(known - set(md)):
        if not p.startswith("AI/"):
            if targets is not None and p not in targets:
                absorb(p, "removed or moved")
            else:
                fails.append(f"FILE DISAPPEARED: {p}")

    checked = 0
    for dp, dn, fn in os.walk(BASE):
        if is_card_dir(os.path.join(V, os.path.relpath(dp, BASE))):
            dn[:] = []
            continue
        for f in fn:
            if not f.endswith(".md"):
                continue
            rel = os.path.relpath(os.path.join(dp, f), BASE)
            if os.path.basename(rel) in EX_NAMES or rel.startswith("AI/"):
                continue
            cur = os.path.join(V, rel)
            if not os.path.exists(cur):
                fails.append(f"MISSING: {rel}")
                continue
            checked += 1
            o = open(os.path.join(dp, f), encoding="utf-8").read()
            c = open(cur, encoding="utf-8").read()
            a, b = payloads(o), payloads(c)

            # You edit your own notes while this runs: appending at the end, and
            # also INSERTING in the middle. Either way nothing existing is altered or
            # removed, i.e. the baseline is a subsequence of the current file. Treat
            # that as your writing, not damage. Mutation or deletion breaks the
            # subsequence and still fails hard.
            if len(b) > len(a) and is_subsequence(a, b):
                appends.append(f"{rel} (+{len(b)-len(a)} new lines by you)")
                continue
            if targets is not None and rel not in targets:
                if a != b or table_blocks(o) != table_blocks(c) or para_runs(o) != para_runs(c):
                    absorb(rel, "edited outside Claude")
                continue
            if a != b:
                w = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
                fails.append(f"CONTENT CHANGED: {rel} ({len(a)}->{len(b)} lines, first diff at {w})")
            if table_blocks(o) != table_blocks(c):
                fails.append(f"TABLE STRUCTURE: {rel} {table_blocks(o)} -> {table_blocks(c)}")
            if para_runs(o) != para_runs(c):
                fails.append(f"PARAGRAPH GROUPING: {rel} {para_runs(o)} -> {para_runs(c)}")
            if rel not in LIVE:
                for l in c.split("\n"):
                    if re.fullmatch(r"[-*+]|\d+[.)]|#{1,6}", l.strip()):
                        fails.append(f"BARE MARKER: {rel}: {l.strip()!r}")
                        break
                if re.search(r"^[-*+] .*\n\n(?=[ \t]*[-*+] )", body(c), re.M):
                    fails.append(f"BLANK LINE BETWEEN BULLETS: {rel}")

    print(f"checked {checked} notes against baseline")
    if absorbed:
        print(f"  absorbed {len(absorbed)} change(s) made outside Claude (old copies in {HIST}):")
        for x in absorbed:
            print("    ~", x)
    if appends:
        print(f"  {len(appends)} note(s) grew by your own edits (append-only, not damage):")
        for x in appends:
            print("    ~", x)
    if fails:
        print(f"\n*** {len(fails)} FAILURE(S) — STOP, DO NOT CONTINUE EDITING ***")
        for x in fails[:25]:
            print("  -", x)
        sys.exit(1)
    print("ALL CHECKS PASSED — safe to continue")


if __name__ == "__main__":
    main()
