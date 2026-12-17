#!/usr/bin/env python3
"""Install Cairn's runtime scripts into a vault (specs/vault-install.md).

  python3 cairn/install.py <vault>              install or upgrade
  python3 cairn/install.py <vault> --dry-run    show what each file would get; write nothing
  python3 cairn/install.py <vault> --overwrite  replace hand-edited files or the vault's own
                                                copies too, after backing them up

Copies the files listed in cairn/MANIFEST into <vault>/AI/Scripts/ and writes
cairn.lock.json there: the Cairn commit, the date, and each file's SHA-256. Nobody edits
the installed copy; fix Cairn and install again. The lock is how this script and the
health line tell a hand edit from an installed file.

Rules:
  - A file that matches the lock is replaced by Cairn's version.
  - A file that doesn't match the lock (a hand edit), or a same-named file when there is
    no lock (the vault's own copy), stops the install before anything is written, unless
    --overwrite is given; then it is backed up first.
  - Files not in the manifest (.env, tests/, the vault's own tools) are never touched.
  - A file the manifest dropped is left in place and reported.
  - An iCloud placeholder (.<name>.icloud, the file evicted) stops the install as unreadable.
  - Every replaced file is backed up to <data dir>/backups/install-<time>/ with a
    restore.sh that puts the vault back as it was. Files are written to a temp name and
    renamed; the lock is written last.
  - It refuses to run from a checkout with uncommitted changes to manifest files, so the
    version in the lock always names code that exists in git.

It never writes the config, AGENTS.md, skills or notes (init.py creates missing starter
notes). Standard library only.
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
LOCK_NAME = "cairn.lock.json"


def read_manifest(source=HERE):
    """(files to install, repo-only files) from <source>/MANIFEST."""
    install, repo_only = [], []
    with open(os.path.join(source, "MANIFEST"), encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            (repo_only if line.startswith("!") else install).append(line.lstrip("!"))
    return install, repo_only


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def read_lock(scripts):
    path = os.path.join(scripts, LOCK_NAME)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def placeholder(scripts, name):
    return os.path.join(scripts, "." + name + ".icloud")


def plan(source, scripts, files, lock):
    """[(name, action, detail)]; action is new, replace, unchanged, edited, own copy,
    unreadable or dropped."""
    locked = (lock or {}).get("files", {})
    out = []
    for name in files:
        src, dst = os.path.join(source, name), os.path.join(scripts, name)
        if not os.path.exists(dst):
            if os.path.exists(placeholder(scripts, name)):
                out.append((name, "unreadable", "evicted by iCloud; open the folder in Finder to download it"))
            else:
                out.append((name, "new", ""))
            continue
        try:
            have = sha256(dst)
        except OSError as e:
            out.append((name, "unreadable", str(e)))
            continue
        if have == sha256(src):
            out.append((name, "unchanged", ""))
        elif name in locked and locked[name] == have:
            out.append((name, "replace", ""))
        elif name in locked:
            out.append((name, "edited", "differs from the lock: edited by hand"))
        else:
            out.append((name, "own copy", "not installed by Cairn (no lock entry)"))
    for name in sorted(set(locked) - set(files)):
        out.append((name, "dropped", "no longer in Cairn; left in place"))
    return out


BLOCKING = ("edited", "own copy")


def _write_atomic(path, data):
    tmp = path + ".cairn-tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def _restore_script(backup, scripts, saved, added, had_lock):
    q = lambda p: "'" + p.replace("'", "'\\''") + "'"  # noqa: E731
    lines = ["#!/bin/sh", "# Puts AI/Scripts back as it was before this install.", "set -e"]
    for name in saved:
        lines.append("cp -p %s %s" % (q(os.path.join(backup, name)), q(os.path.join(scripts, name))))
    for name in added:
        lines.append("rm -f %s" % q(os.path.join(scripts, name)))
    if had_lock:
        lines.append("cp -p %s %s" % (q(os.path.join(backup, LOCK_NAME)), q(os.path.join(scripts, LOCK_NAME))))
    else:
        lines.append("rm -f %s" % q(os.path.join(scripts, LOCK_NAME)))
    lines.append('echo "restored %d file(s)"' % (len(saved) + len(added)))
    path = os.path.join(backup, "restore.sh")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def install(vault, source=HERE, version="", data_dir=None, overwrite=False, dry_run=False,
            now=None, log=print):
    """Returns 0 on success (or nothing to do), 1 when blocked or unreadable."""
    scripts = os.path.join(vault, "AI", "Scripts")
    files, _ = read_manifest(source)
    lock = read_lock(scripts)
    steps = plan(source, scripts, files, lock)
    for name, action, detail in steps:
        log("  %-10s %s%s" % (action, name, ("  (%s)" % detail) if detail else ""))
    bad = [s for s in steps if s[1] == "unreadable"]
    blocked = [s for s in steps if s[1] in BLOCKING]
    if bad:
        log("install stopped: %d file(s) unreadable; nothing written" % len(bad))
        return 1
    if blocked and not overwrite:
        log("install stopped: %d file(s) would lose changes; nothing written. "
            "Port the change into Cairn, or rerun with --overwrite to back them up and replace them."
            % len(blocked))
        return 1
    writes = [s for s in steps if s[1] in ("new", "replace") + BLOCKING]
    if dry_run:
        log("dry run: %d file(s) would be written" % len(writes))
        return 0
    hashes = {n: sha256(os.path.join(source, n)) for n in files}
    if not writes and lock is not None and lock.get("files") == hashes:
        log("nothing to install: every file matches Cairn %s" % (lock.get("cairn_version") or version))
        return 0
    os.makedirs(scripts, exist_ok=True)
    now = now or datetime.datetime.now()
    if data_dir is None:
        sys.path.insert(0, source)
        from okf_common import DATA_DIR as data_dir  # noqa: E402
    backup = os.path.join(data_dir, "backups", "install-" + now.strftime("%Y-%m-%d-%H%M%S"))
    saved = [n for n, a, _ in writes if a != "new"]
    added = [n for n, a, _ in writes if a == "new"]
    os.makedirs(backup, exist_ok=True)
    for name in saved:
        shutil.copy2(os.path.join(scripts, name), os.path.join(backup, name))
    if lock is not None:
        shutil.copy2(os.path.join(scripts, LOCK_NAME), os.path.join(backup, LOCK_NAME))
    restore = _restore_script(backup, scripts, saved, added, lock is not None)
    for name, _, _ in writes:
        with open(os.path.join(source, name), "rb") as fh:
            data = fh.read()
        _write_atomic(os.path.join(scripts, name), data)
        shutil.copymode(os.path.join(source, name), os.path.join(scripts, name))
    new_lock = {"cairn_version": version, "installed": now.strftime("%Y-%m-%d %H:%M"),
                "files": hashes}
    _write_atomic(os.path.join(scripts, LOCK_NAME),
                  (json.dumps(new_lock, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    log("installed Cairn %s: %d file(s) written. Undo: sh '%s'" % (version, len(writes), restore))
    return 0


def git_version(repo=REPO, files=None):
    """(short commit, list of manifest files with uncommitted changes)."""
    def git(*args):
        return subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True).stdout
    commit = git("rev-parse", "--short", "HEAD").strip()
    paths = [os.path.join("cairn", f) for f in (files or [])] + [os.path.join("cairn", "MANIFEST")]
    dirty = [line[3:] for line in git("status", "--porcelain", "--", *paths).splitlines() if line.strip()]
    return commit, dirty


def resolve_version(commit, dirty, dev=False):
    """The version to record, or exit with why there is none.

    A normal install needs a clean checkout, so the lock names real code. --dev (tests and
    the fresh-setup check) installs uncommitted work and says so: '<commit>+dev'."""
    if not commit:
        sys.exit("install refused: not a git checkout, so there is no version to record")
    if dirty and not dev:
        sys.exit("install refused: commit these first, so the lock names real code: " + ", ".join(dirty))
    return commit + "+dev" if dev else commit


def main(argv=None):
    ap = argparse.ArgumentParser(description="Install Cairn's scripts into a vault.")
    ap.add_argument("vault")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--dev", action="store_true",
                    help="install uncommitted work, recorded as <commit>+dev (for tests)")
    args = ap.parse_args(argv)
    vault = os.path.abspath(os.path.expanduser(args.vault))
    if not os.path.isdir(vault):
        sys.exit("no such vault folder: %s" % vault)
    files, _ = read_manifest()
    version = resolve_version(*git_version(files=files), dev=args.dev)
    sys.exit(install(vault, version=version, overwrite=args.overwrite, dry_run=args.dry_run))


if __name__ == "__main__":
    main()
