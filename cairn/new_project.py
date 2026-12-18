#!/usr/bin/env python3
"""Start, update or adopt a Cairn project (specs/project-factory.md).

  python3 cairn/new_project.py "My Game" "a small roguelike about tides" --stack python
  python3 cairn/new_project.py "Pitch Deck" "a business plan for X" --kind work
  python3 cairn/new_project.py --update ~/Code/my-game
  python3 cairn/new_project.py --adopt ~/Code/old-repo "Old Repo" [--kind software] [--stack none]

A project is one of two kinds, run by the same playbook:
  software  specs -> failing tests -> code, CI green from the first commit.
            --stack python | web | swift | none (default none). Lives in config "projects_dir".
  work      an animation, a business plan, writing: specs, a rubric, fresh-context reviews,
            drafts/ -> deliverables/. Lives in config "work_dir".

Every project gets docs/strategy.md (the first task: how the project runs) and a .cairn/
folder that Cairn manages: the shared rules, the secret scan (also a pre-commit hook) and the
link checker, plus a lock (.cairn/lock.json) with the hash of every managed file.
--update brings managed files up to date on a new branch (cairn-update-<date>); it skips any
managed file edited locally and reports it. --adopt brings an existing repo under Cairn by
adding .cairn/ only, on a branch (cairn-adopt-<date>). Both refuse a repo with uncommitted
changes, and neither ever pushes. The vault gets one pointer note, Wiki/1-Projects/<Name>/<Name>.md,
whose frontmatter (kind, status, next) feeds now.md and the weekly review.
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from okf_common import VAULT_PATH, cfg  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TEMPLATE = os.path.join(REPO, "templates", "project")
KINDS = ("software", "work")
STACKS = ("python", "web", "swift", "none")
LOCK = os.path.join(".cairn", "lock.json")
FIRST_NEXT = "fill in docs/strategy.md with the owner"


def slugify(name):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "", name.lower().replace(" ", "-"))).strip("-")


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", repo] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True)
    if check and r.returncode:
        raise RuntimeError("git %s failed: %s" % (args[0], r.stderr.strip()))
    return r.stdout


def cairn_version():
    """Cairn's short commit, with '+dev' if the template or the managed scripts have uncommitted changes."""
    commit = _git(REPO, "rev-parse", "--short", "HEAD", check=False).strip() or "unknown"
    dirty = _git(REPO, "status", "--porcelain", "--", "templates/project", "cairn/secret_scan.py",
                 "cairn/check_links.py", check=False).strip()
    return commit + "+dev" if dirty else commit


def stack_info(stack):
    with open(os.path.join(TEMPLATE, "stacks", stack, "stack.json"), encoding="utf-8") as fh:
        return json.load(fh)


def managed_files(kind, stack):
    """{relative path: bytes} for every file Cairn manages in a project of this kind and stack.
    The one source for scaffolding, --update and --adopt."""
    if kind not in KINDS:
        raise ValueError("kind must be one of: " + ", ".join(KINDS))
    if stack not in STACKS:
        raise ValueError("stack must be one of: " + ", ".join(STACKS))
    rules = _read(os.path.join(TEMPLATE, "rules", "common.md")) + _read(os.path.join(TEMPLATE, "rules", kind + ".md"))
    info = stack_info(stack)
    ci = _read(os.path.join(TEMPLATE, "ci", "base.yml")).decode("utf-8")
    ci = ci.replace("{{RUNS_ON}}", info["runs_on"]).replace("{{STACK_STEPS}}\n", info["steps"])
    files = {
        ".cairn/rules.md": rules,
        ".cairn/secret_scan.py": _read(os.path.join(HERE, "secret_scan.py")),
        ".cairn/check_links.py": _read(os.path.join(HERE, "check_links.py")),
        ".github/workflows/ci.yml": ci.encode("utf-8"),
        ".github/dependabot.yml": _read(os.path.join(TEMPLATE, "common", ".github", "dependabot.yml")),
        "specs/_TEMPLATE.md": _read(os.path.join(TEMPLATE, kind, "specs", "_TEMPLATE.md")),
    }
    if kind == "software":
        for rel in (".claude/agents/code-reviewer.md", ".claude/skills/prototype/SKILL.md"):
            files[rel] = _read(os.path.join(TEMPLATE, "software", *rel.split("/")))
    return files


def _overlay(src, dest, skip, fill):
    """Copy src's files into dest. A .gitignore is appended to an existing one; paths in skip are left out."""
    for folder, _dirs, names in os.walk(src):
        for name in sorted(names):
            if name == "stack.json":
                continue
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, src).replace(os.sep, "/")
            if rel in skip:
                continue
            target = os.path.join(dest, *rel.split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            data = fill(_read(path))
            if name == ".gitignore" and os.path.exists(target):
                with open(target, "ab") as fh:
                    fh.write(data)
            else:
                with open(target, "wb") as fh:
                    fh.write(data)


def _write_managed(repo, files):
    for rel, data in files.items():
        target = os.path.join(repo, *rel.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as fh:
            fh.write(data)


def _write_lock(repo, kind, stack, hashes):
    lock = {"cairn": cairn_version(), "kind": kind, "stack": stack, "files": dict(sorted(hashes.items()))}
    os.makedirs(os.path.join(repo, ".cairn"), exist_ok=True)
    with open(os.path.join(repo, LOCK), "w", encoding="utf-8") as fh:
        json.dump(lock, fh, indent=2)
        fh.write("\n")


def read_lock(repo):
    path = os.path.join(repo, LOCK)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def install_hook(repo):
    """The secret-scan pre-commit hook. Returns a note when an existing different hook was kept."""
    r = subprocess.run([sys.executable, os.path.join(repo, ".cairn", "secret_scan.py"), "--repo", repo,
                        "--install-hook"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    return "" if r.returncode == 0 else (r.stderr.strip() or r.stdout.strip())


def pointer_note(vault, name, kind, repo, desc, today, origin="scaffolded from Cairn's project template"):
    """Write the project's vault note if it doesn't exist. Returns its path, or '' with no vault."""
    if not vault or not os.path.isdir(vault):
        return ""
    note_dir = os.path.join(vault, *cfg("projects_notes").split("/"), name)
    note = os.path.join(note_dir, name + ".md")
    if os.path.exists(note):
        return note
    os.makedirs(note_dir, exist_ok=True)
    shown = repo.replace(os.path.expanduser("~"), "~", 1)
    what = "specs, code and tests" if kind == "software" else "specs, drafts, reviews and deliverables"
    with open(note, "w", encoding="utf-8") as fh:
        fh.write("---\ntype: Project\ndescription: %s\ntags: [project]\nkind: %s\nstatus: active\nnext: %s\n"
                 "repo: %s\nstarted: %s\n---\n\n"
                 "# %s\n\n> **Repo:** `%s`: %s live there. This note holds the why, decisions and status; "
                 "keep `status` (active, paused, done) and `next` current. The brief is `docs/brief.md` "
                 "and the strategy `docs/strategy.md` in the repo.\n\n## Goal\n\n%s\n\n## Status log\n\n- %s: %s\n"
                 % (desc.replace(": ", " - "), kind, FIRST_NEXT, shown, today, name, shown, what, desc, today,
                    origin + "."))
    return note


def new_project(name, desc="", kind="software", stack=None, projects_dir=None, vault=VAULT_PATH,
                today=None, git=True):
    """Returns (repo path, note path or ""). Raises FileExistsError if the folder exists."""
    today = (today or datetime.date.today()).isoformat()
    desc = desc or "<fill in: one-line description>"
    stack = stack or "none"
    if kind == "work" and stack != "none":
        raise ValueError("a work project has no stack")
    managed = managed_files(kind, stack)
    base = projects_dir or cfg("projects_dir" if kind == "software" else "work_dir")
    slug = slugify(name)
    if not slug:
        raise ValueError("the name needs at least one letter or digit")
    dest = os.path.join(os.path.expanduser(base), slug)
    if os.path.exists(dest):
        raise FileExistsError(dest)

    def fill(data):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return data
        return text.replace("<PROJECT NAME>", name).replace("<KIND>", kind).encode("utf-8")

    os.makedirs(dest)
    _overlay(os.path.join(TEMPLATE, "common"), dest, managed, fill)
    _overlay(os.path.join(TEMPLATE, kind), dest, managed, fill)
    if kind == "software":
        _overlay(os.path.join(TEMPLATE, "stacks", stack), dest, managed, fill)
    _write_managed(dest, managed)
    _write_lock(dest, kind, stack, {rel: _sha(data) for rel, data in managed.items()})
    for cmd in stack_info(stack)["after_scaffold"] if kind == "software" else []:
        if shutil.which(cmd[0]):
            subprocess.run(cmd, cwd=dest, check=True, stdout=subprocess.DEVNULL)
        else:
            print("NOTE: %s not found; run `%s` in %s and commit what it writes" % (cmd[0], " ".join(cmd), dest))
    if git:
        _git(dest, "init", "-q")
        kept = install_hook(dest)
        if kept:
            print("NOTE: " + kept)
        _git(dest, "add", "-A")
        _git(dest, "commit", "-qm", "Scaffold %s from Cairn's project template (%s%s)"
             % (name, kind, ", " + stack if kind == "software" else ""))
    note = pointer_note(vault, name, kind, dest, desc, today)
    return dest, note


def _require_clean(repo):
    if not os.path.isdir(os.path.join(repo, ".git")):
        raise RuntimeError("%s is not a git repo" % repo)
    dirty = _git(repo, "status", "--porcelain").strip()
    if dirty:
        raise RuntimeError("%s has uncommitted changes; commit or stash them first:\n%s" % (repo, dirty))


def _on_branch(repo, branch, write, message):
    """Run write() on a new branch from HEAD, commit, and return to the starting branch.
    Returns the branch name, or '' if write() changed nothing (the branch is then deleted)."""
    start = _git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    name, n = branch, 2
    while _git(repo, "rev-parse", "--verify", "--quiet", "refs/heads/" + name, check=False).strip():
        name, n = "%s-%d" % (branch, n), n + 1
    _git(repo, "checkout", "-q", "-b", name)
    try:
        write()
        _git(repo, "add", "-A")
        changed = _git(repo, "status", "--porcelain").strip()
        if changed:
            _git(repo, "commit", "-qm", message)
    finally:
        _git(repo, "checkout", "-q", start)
    if not changed:
        _git(repo, "branch", "-q", "-D", name)
        return ""
    return name


def update(repo, today=None):
    """Bring managed files up to date. Returns a report dict: branch, updated, added, kept_local, current."""
    repo = os.path.abspath(os.path.expanduser(repo))
    _require_clean(repo)
    lock = read_lock(repo)
    if not lock:
        raise RuntimeError("%s has no %s; use --adopt first" % (repo, LOCK))
    new = managed_files(lock["kind"], lock["stack"])
    report = {"branch": "", "updated": [], "added": [], "kept_local": [], "current": []}
    hashes = dict(lock.get("files", {}))
    writes = {}
    for rel, data in sorted(new.items()):
        path = os.path.join(repo, *rel.split("/"))
        if not os.path.exists(path):
            writes[rel] = data
            report["added"].append(rel)
            hashes[rel] = _sha(data)
            continue
        have = _sha(_read(path))
        if have == _sha(data):
            report["current"].append(rel)
            hashes[rel] = have
        elif hashes.get(rel) == have:
            writes[rel] = data
            report["updated"].append(rel)
            hashes[rel] = _sha(data)
        else:
            report["kept_local"].append(rel)  # edited here, or the project's own file: never overwritten

    def write():
        _write_managed(repo, writes)
        _write_lock(repo, lock["kind"], lock["stack"], hashes)

    date = (today or datetime.date.today()).isoformat()
    if writes or hashes != lock.get("files", {}):
        report["branch"] = _on_branch(repo, "cairn-update-" + date, write,
                                      "Update Cairn-managed files (%s)" % cairn_version())
    return report


def adopt(repo, name, kind="software", stack="none", vault=VAULT_PATH, today=None, desc=""):
    """Add .cairn/ to an existing repo on a branch, and its vault note. Never changes an existing file.
    Returns a report dict: branch, note, missing (template files the repo lacks), hook."""
    repo = os.path.abspath(os.path.expanduser(repo))
    _require_clean(repo)
    if read_lock(repo):
        raise RuntimeError("%s already has %s; use --update" % (repo, LOCK))
    managed = managed_files(kind, stack)
    cairn_only = {rel: data for rel, data in managed.items() if rel.startswith(".cairn/")}
    for rel in cairn_only:
        if os.path.exists(os.path.join(repo, *rel.split("/"))):
            raise RuntimeError("%s already exists; adopt would overwrite it" % rel)
    missing = sorted(rel for rel in managed if rel not in cairn_only
                     and not os.path.exists(os.path.join(repo, *rel.split("/"))))
    for rel in ("AGENTS.md", "docs/brief.md", "docs/strategy.md"):
        if not os.path.exists(os.path.join(repo, *rel.split("/"))):
            missing.append(rel)

    def write():
        _write_managed(repo, cairn_only)
        _write_lock(repo, kind, stack, {rel: _sha(data) for rel, data in cairn_only.items()})

    date = (today or datetime.date.today()).isoformat()
    branch = _on_branch(repo, "cairn-adopt-" + date, write, "Adopt Cairn's shared project rules (%s)" % cairn_version())
    note = pointer_note(vault, name, kind, repo, desc or "<fill in: one-line description>", date,
                        origin="brought under Cairn (adopted)")
    return {"branch": branch, "note": note, "missing": missing}


def _flag(argv, name, default=None):
    if name in argv:
        i = argv.index(name)
        if i + 1 >= len(argv):
            raise ValueError("%s needs a value" % name)
        value = argv[i + 1]
        del argv[i:i + 2]
        return value
    return default


def main(argv=None):
    argv = list(argv if argv is not None else sys.argv[1:])
    try:
        kind = _flag(argv, "--kind", "software")
        stack = _flag(argv, "--stack")
        if argv[:1] == ["--update"] and len(argv) == 2:
            r = update(argv[1])
            if r["branch"]:
                print("Committed on branch %s (main unchanged). Review it, then merge." % r["branch"])
            else:
                print("Everything Cairn manages is up to date.")
            for key, label in (("updated", "updated"), ("added", "added"), ("kept_local", "edited here, left alone")):
                for rel in r[key]:
                    print("  %s: %s" % (label, rel))
            return 0
        if argv[:1] == ["--adopt"] and len(argv) in (3, 4):
            r = adopt(argv[1], argv[2], kind, stack or "none", desc=argv[3] if len(argv) == 4 else "")
            print("Added .cairn/ on branch %s (no existing file changed). Review it, then merge." % r["branch"])
            if r["note"]:
                print("Vault note: %s" % r["note"])
            print("Next: add 'Read `.cairn/rules.md` first.' to AGENTS.md, and install the hook:\n"
                  "  python3 .cairn/secret_scan.py --repo . --install-hook")
            if r["missing"]:
                print("The template has these and this repo doesn't (add them if they fit):")
                for rel in r["missing"]:
                    print("  " + rel)
            return 0
        if not argv or argv[0].startswith("--") or len(argv) > 2:
            print(__doc__)
            return 2
        repo, note = new_project(argv[0], argv[1] if len(argv) > 1 else "", kind, stack)
    except (FileExistsError, ValueError, RuntimeError) as e:
        print("ERROR: %s" % e)
        return 1
    print("Created: %s" % repo)
    if note:
        print("Vault note: %s" % note)
        print("If the vault runs the edit checker: vault_guard.py --accept \"%s\""
              % os.path.relpath(note, VAULT_PATH))
    print("First task: fill in docs/strategy.md with the owner.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
