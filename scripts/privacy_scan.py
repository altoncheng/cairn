#!/usr/bin/env python3
"""Block personal data from being committed or pushed.

Usage:
  python3 scripts/privacy_scan.py --staged     pre-commit: scan files staged for commit
  python3 scripts/privacy_scan.py --all        scan every tracked file (CI, pre-push audit)
  python3 scripts/privacy_scan.py FILE...      scan the given files

Two kinds of checks:
  1. Built-in patterns anyone would want blocked: home-directory paths, iCloud vault
     paths, email addresses, API keys and private keys.
  2. Personal terms (names, note titles, places) listed one per line in
     `.privacy-terms` at the repo root, which is gitignored and never ships, or in
     the PRIVACY_TERMS environment variable (newline-separated; set it as a CI secret).
     Matching is case-insensitive and on word boundaries.

It can't read inside a binary file (an image, say), so it blocks them all, except the exact
files listed in `.privacy-reviewed`: one `<sha256>  <path>` per line (the output of
`shasum -a 256 <path>`), added only after a person has looked at the file. Any change to
the file blocks it again.

Exits 1 and prints file:line for every hit. Standard library only.
"""
import hashlib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Built from pieces so this file doesn't match its own patterns.
_HOME = "/" + "Users" + "/"
_ICLOUD = "Mobile " + "Documents"
PATTERNS = [
    ("home directory path", re.compile(re.escape(_HOME) + r"[A-Za-z0-9._-]+")),
    ("home directory path", re.compile(r"C:\\" + r"Users\\[A-Za-z0-9._-]+", re.I)),
    ("iCloud path", re.compile(re.escape(_ICLOUD) + "|iCloud" + "~md~obsidian")),
    ("email address", re.compile(r"[A-Za-z0-9._%+-]+@(?!example\.(?:com|org))[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("API key", re.compile(r"\b(?:sk-ant-|sk-|ghp_|gho_|github_pat_|xox[bp]-|AKIA)[A-Za-z0-9_-]{12,}")),
    ("private key", re.compile("-----BEGIN [A-Z ]*" + "PRIVATE KEY-----")),
    ("OAuth token variable with a value", re.compile(r"CLAUDE_CODE_OAUTH_TOKEN\s*=\s*\S{8,}")),
]
# Example addresses in docs are fine: user@example.com.


def personal_terms():
    terms = []
    path = os.path.join(ROOT, ".privacy-terms")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            terms += f.read().splitlines()
    terms += os.environ.get("PRIVACY_TERMS", "").splitlines()
    terms = [t.strip() for t in terms if t.strip() and not t.strip().startswith("#")]
    return [(t, re.compile(r"(?<![A-Za-z0-9])" + re.escape(t) + r"(?![A-Za-z0-9])", re.I)) for t in terms]


def reviewed_binaries():
    """(sha256, path) of each binary file a person has checked by eye."""
    path = os.path.join(ROOT, ".privacy-reviewed")
    if not os.path.isfile(path):
        return set()
    with open(path, encoding="utf-8") as f:
        rows = [line.split(None, 1) for line in f if line.strip() and not line.startswith("#")]
    return {(row[0].lower(), row[1].strip()) for row in rows if len(row) == 2}


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def git_files(args):
    out = subprocess.run(["git", "-C", ROOT] + args, capture_output=True, text=True, check=True).stdout
    return [f for f in out.split("\0") if f]


def scan(paths):
    terms = personal_terms()
    reviewed = reviewed_binaries()
    hits = []
    for rel in paths:
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except UnicodeDecodeError:
            lines = []
            if (sha256(path), rel.replace(os.sep, "/")) not in reviewed:
                hits.append((rel, 0, "binary file: check it by eye, then list it in .privacy-reviewed"))
        for kind, rx in [(k, r) for k, r in PATTERNS] + [("personal term", r) for _, r in terms]:
            for i, line in enumerate(lines, 1):
                if rx.search(line):
                    hits.append((rel, i, kind))
        for _, rx in terms:  # file names can leak too
            if rx.search(rel):
                hits.append((rel, 0, "personal term in the file name"))
    return hits


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--staged":
        paths = git_files(["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"])
    elif argv[0] == "--all":
        paths = git_files(["ls-files", "-z"])
    else:
        paths = [os.path.relpath(os.path.abspath(p), ROOT) for p in argv]
    hits = scan(paths)
    for rel, line, kind in hits:
        # Report where and what kind, never the matched text itself.
        print("%s:%s: %s" % (rel, line, kind))
    if hits:
        print("\nprivacy scan: %d hit(s). Remove them, or if a hit is wrong, reword it." % len(hits))
        return 1
    print("privacy scan: clean (%d file(s), %d personal term(s) checked)" % (len(paths), len(personal_terms())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
