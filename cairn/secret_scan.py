"""Keeps secrets out of the vault's git repo.

    python3 AI/Scripts/secret_scan.py --staged         # pre-commit: what's about to be committed
    python3 AI/Scripts/secret_scan.py --history        # every commit on every branch
    python3 AI/Scripts/secret_scan.py --install-hook   # write .git/hooks/pre-commit to run --staged

Fails (exit 1) on credential-looking text (API keys, OAuth tokens, private keys, password
assignments) or on files that must never be committed: databases, plus the names in config
`secrets.never_commit` (default .env, credentials.json, token.json). Prints file, line and
the kind of secret, never the value. Personal notes are not its concern: .gitignore decides
which notes are tracked at all. It runs git in the vault, wherever it starts. Standard library only.
"""
import os
import re
import subprocess
import sys

from okf_common import cfg, DATA_DIR, VAULT_PATH

PATTERNS = {
    "Anthropic key": r"sk-ant-[A-Za-z0-9_\-]{20,}",
    "Claude OAuth token": r"CLAUDE_CODE_OAUTH_TOKEN\s*=\s*['\"]?[A-Za-z0-9_\-]{20,}",
    "OpenAI key": r"\bsk-(?:proj-)?[A-Za-z0-9]{32,}",
    "Google API key": r"AIza[0-9A-Za-z_\-]{35}",
    "GitHub token": r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|github_pat_[A-Za-z0-9_]{40,}",
    "Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "AWS key": r"\bAKIA[0-9A-Z]{16}\b",
    "private key": r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----",
    "Google OAuth client secret": r"GOCSPX-[A-Za-z0-9_\-]{20,}",
    "Google refresh token": r"\b1//0[A-Za-z0-9_\-]{30,}",
    "password or secret assignment":
        r"(?i)\b(?:password|passwd|api_key|secret_key|client_secret)\s*[:=]\s*['\"][^'\"\s]{8,}['\"]",
}
COMPILED = [(name, re.compile(p)) for name, p in PATTERNS.items()]
DATABASE = re.compile(r"\.(db|sqlite3?)(-\w+)?$")


def forbidden(path):
    """True for a path that must never be committed, whatever it holds."""
    return os.path.basename(path) in cfg("secrets", "never_commit") or bool(DATABASE.search(path))


def scan_text(label, text):
    out = []
    for name, rx in COMPILED:
        for m in rx.finditer(text):
            out.append("%s:%d: %s" % (label, text.count("\n", 0, m.start()) + 1, name))
    return out


def _git(*args):
    r = subprocess.run(["git", "-C", VAULT_PATH] + list(args), capture_output=True)
    if r.returncode:
        sys.exit("secret scan: git %s failed: %s" % (args[0], r.stderr.decode("utf-8", "ignore").strip()))
    return r.stdout


def staged():
    problems = []
    names = _git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").decode().split("\0")
    for path in [n for n in names if n]:
        if forbidden(path):
            problems.append("%s: must never be committed" % path)
            continue
        problems += scan_text(path, _git("show", ":" + path).decode("utf-8", "ignore"))
    return problems


def history():
    problems = []
    names = set(_git("log", "--all", "--pretty=format:", "--name-only").decode().splitlines())
    problems += ["%s: in history, must never be committed" % n for n in sorted(names) if n and forbidden(n)]
    log = _git("log", "--all", "-p", "--no-color", "--pretty=format:commit %h").decode("utf-8", "ignore")
    commit = "?"
    for chunk in re.split(r"^(commit \w+)$", log, flags=re.M):
        if chunk.startswith("commit "):
            commit = chunk.split()[1]
            continue
        added = "\n".join(l[1:] for l in chunk.splitlines() if l.startswith("+") and not l.startswith("+++"))
        problems += ["commit " + p for p in scan_text(commit, added)]
    return problems


HOOK = """#!/bin/sh
# Written by secret_scan.py --install-hook: blocks secrets and never-commit files.
# Fails closed: with no Python 3.10+ to run the scan, the commit stops (git commit --no-verify skips it).
PY="%s/venv/bin/python"
[ -x "$PY" ] || PY=python3
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null || { echo "pre-commit: no Python 3.10+ for the secret scan; commit stopped" >&2; exit 1; }
exec "$PY" AI/Scripts/secret_scan.py --staged
"""


def install_hook(vault=VAULT_PATH, data_dir=DATA_DIR):
    hooks = os.path.join(vault, ".git", "hooks")
    if not os.path.isdir(hooks):
        sys.exit("secret scan: %s is not a git repo; nothing to install" % vault)
    path = os.path.join(hooks, "pre-commit")
    body = HOOK % data_dir
    if os.path.exists(path):
        with open(path) as f:
            if f.read() == body:
                print("secret scan: pre-commit hook already installed")
                return
        sys.exit("secret scan: %s already exists; merge it by hand (see docs/setup.md)" % path)
    with open(path, "w") as f:
        f.write(body)
    os.chmod(path, 0o755)
    print("secret scan: pre-commit hook installed at %s" % path)


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if argv[:1] == ["--install-hook"]:
        return install_hook()
    if argv[:1] == ["--staged"]:
        problems = staged()
    elif argv[:1] == ["--history"]:
        problems = history()
    else:
        sys.exit(__doc__)
    if problems:
        print("secret scan: BLOCKED\n  " + "\n  ".join(problems), file=sys.stderr)
        sys.exit(1)
    print("secret scan: clean")


if __name__ == "__main__":
    main()
