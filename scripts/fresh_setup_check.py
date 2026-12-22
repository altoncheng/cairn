"""Fresh-setup check: follow docs/setup.md on a throwaway vault and run every installed script.

    python3 scripts/fresh_setup_check.py          # exit 0 if every step passes
    python3 scripts/fresh_setup_check.py --keep   # keep the temp folder to look at

Runs init.py, install.py (twice), then the installed copies in <vault>/AI/Scripts/ the way
cron does: no OKF_VAULT_PATH or OKF_CONFIG, so each script must find the vault from where it
sits. AI is off. Spec: specs/fresh-setup.md. Standard library only (the daemon needs PyYAML).
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class StepFailed(Exception):
    pass


class Check:
    def __init__(self, root):
        self.root = root
        self.vault = os.path.join(root, "My Vault")       # a space, like most real vault paths
        self.data = os.path.join(root, "data")
        self.scripts = os.path.join(self.vault, "AI", "Scripts")
        env = {k: v for k, v in os.environ.items()
               if k not in ("OKF_VAULT_PATH", "OKF_CONFIG", "OKF_ENV_FILE")}
        env.update(OKF_DATA_DIR=self.data, CLAUDE_CODE_OAUTH_TOKEN="",
                   OKF_CLAUDE_BIN=os.path.join(root, "no-claude"),
                   GIT_AUTHOR_NAME="check", GIT_AUTHOR_EMAIL="check@example.com",
                   GIT_COMMITTER_NAME="check", GIT_COMMITTER_EMAIL="check@example.com",
                   # git hooks call `python3`: make it this Python, as setup-python does in CI
                   PATH=os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""))
        self.env = env

    def run(self, cmd, cwd=None):
        r = subprocess.run(cmd, cwd=cwd or self.root, env=self.env, capture_output=True,
                           text=True, timeout=300)
        out = r.stdout + r.stderr
        if r.returncode != 0 or "Traceback (most recent call last)" in out:
            raise StepFailed("exit %d\n%s" % (r.returncode, out))
        return out

    def repo(self, script, *args):
        return self.run([sys.executable, os.path.join(REPO, "cairn", script), *args])

    def installed(self, script, *args):
        return self.run([sys.executable, os.path.join(self.scripts, script), *args], cwd=self.vault)

    def git(self, *args):
        return self.run(["git", "-C", self.vault, *args])


def _snapshot(folder):
    out = {}
    for name in sorted(os.listdir(folder)):
        p = os.path.join(folder, name)
        if os.path.isfile(p):
            with open(p, "rb") as fh:
                out[name] = fh.read()
    return out


def init(c):
    os.makedirs(c.data)
    c.repo("init.py", c.vault)


# --dev: the check runs before a commit too; a normal install refuses uncommitted scripts.
def install(c):
    c.repo("install.py", c.vault, "--dev")
    if not os.path.isfile(os.path.join(c.scripts, "cairn.lock.json")):
        raise StepFailed("no cairn.lock.json after install")


def install_again(c):
    before = _snapshot(c.scripts)
    c.repo("install.py", c.vault, "--dev")
    changed = [n for n, b in _snapshot(c.scripts).items() if before.get(n) != b]
    if changed:
        raise StepFailed("a second install changed: %s" % ", ".join(changed))


def guard_baseline(c):
    c.installed("vault_guard.py", "--init")


def daemon(c):
    c.installed("okf_daemon.py")
    for rel in ("AI/Memory/now.md", "AI/System/index.md", "AI/System/log.md"):
        if not os.path.isfile(os.path.join(c.vault, rel)):
            raise StepFailed("daemon did not write %s" % rel)
    with open(os.path.join(c.vault, "AI/System/log.md"), encoding="utf-8") as fh:
        health = [l for l in fh.read().splitlines() if l.startswith("> health:")]
    if not health or "cairn " not in health[0]:
        raise StepFailed("health line missing or without 'cairn <version>': %r" % health)
    db = sqlite3.connect(os.path.join(c.data, "okf_brain.db"))
    try:
        n = db.execute("SELECT count(*) FROM files WHERE filepath LIKE '%.md'").fetchone()[0]
    finally:
        db.close()
    if n < 5:
        raise StepFailed("index holds %d notes; the starter vault has more" % n)


def daemon_again(c):
    c.installed("okf_daemon.py")


def filer(c):
    c.installed("okf_file_thoughts.py")


def sync_tidy(c):
    c.installed("okf_sync_tidy.py")


def wiki_lint(c):
    c.installed("okf_wiki_lint.py")


def mind_review(c):
    c.installed("okf_mind_review.py", "--status")


def search(c):
    out = c.installed("okf_search.py", "--no-vectors", "where things go")
    if "Where Things Go" not in out:
        raise StepFailed("search did not find the starter map:\n" + out)


def git_and_hook(c):
    c.git("init", "-q")
    c.installed("secret_scan.py", "--install-hook")
    c.git("add", "-A")
    c.git("commit", "-q", "-m", "fresh vault")       # runs the hook; a block fails the step


def _new_project(c, *args):
    """new_project.py against the fresh vault, with project folders inside the check's temp root."""
    path = os.path.join(c.vault, "AI", "okf.config.json")
    with open(path, encoding="utf-8") as fh:
        conf = json.load(fh)
    conf.update(projects_dir=os.path.join(c.root, "code"), work_dir=os.path.join(c.root, "work"))
    conf_path = os.path.join(c.root, "project-config.json")
    with open(conf_path, "w", encoding="utf-8") as fh:
        json.dump(conf, fh)
    saved = dict(c.env)
    c.env.update(OKF_VAULT_PATH=c.vault, OKF_CONFIG=conf_path)
    try:
        return c.repo("new_project.py", *args)
    finally:
        c.env = saved


def project_software(c):
    _new_project(c, "Tide Game", "a game about tides")
    repo = os.path.join(c.root, "code", "tide-game")
    c.run([sys.executable, ".cairn/check_links.py", "."], cwd=repo)
    c.run([sys.executable, ".cairn/secret_scan.py", "--repo", ".", "--history"], cwd=repo)
    if c.run(["git", "-C", repo, "status", "--porcelain"]).strip():
        raise StepFailed("the new project's first commit left files uncommitted")
    c.installed("vault_guard.py", "--accept", "Wiki/1-Projects/Tide Game/Tide Game.md")


def project_work(c):
    _new_project(c, "Pitch", "a business plan", "--kind", "work")
    repo = os.path.join(c.root, "work", "pitch")
    for rel in ("docs/strategy.md", "docs/rubric.md", ".cairn/rules.md", ".cairn/lock.json"):
        if not os.path.isfile(os.path.join(repo, rel)):
            raise StepFailed("work project is missing " + rel)
    c.run([sys.executable, ".cairn/check_links.py", "."], cwd=repo)
    c.installed("vault_guard.py", "--accept", "Wiki/1-Projects/Pitch/Pitch.md")


def daemon_sees_projects(c):
    c.installed("okf_daemon.py")
    with open(os.path.join(c.vault, "AI/Memory/now.md"), encoding="utf-8") as fh:
        now = fh.read()
    for line in ("Tide Game (software)", "Pitch (work)"):
        if line not in now:
            raise StepFailed("now.md does not list %r:\n%s" % (line, now))


def link_global(c):
    """--link-global against a throwaway home folder (specs/global-rules.md): both links made."""
    home = os.path.join(c.root, "home")
    os.makedirs(home)
    saved = c.env
    c.env = dict(saved, HOME=home)
    try:
        c.repo("init.py", c.vault, "--link-global")
    finally:
        c.env = saved
    source = os.path.realpath(os.path.join(c.vault, "AI", "global.md"))
    for rel in ((".claude", "CLAUDE.md"), (".gemini", "GEMINI.md")):
        target = os.path.join(home, *rel)
        if not os.path.islink(target) or os.path.realpath(target) != source:
            raise StepFailed("%s is not a link to %s" % (target, source))


def guard_strict(c):
    c.installed("vault_guard.py")


STEPS = [init, install, install_again, guard_baseline, daemon, daemon_again, filer,
         sync_tidy, wiki_lint, mind_review, search, git_and_hook, project_software, project_work,
         daemon_sees_projects, link_global, guard_strict]


def run(steps=STEPS, root=None, log=print):
    """Run the steps in order; return 0 if all pass, 1 at the first failure."""
    c = Check(root or tempfile.mkdtemp(prefix="cairn-fresh-"))
    for i, step in enumerate(steps, 1):
        name = step.__name__.replace("_", " ")
        try:
            step(c)
        except (StepFailed, subprocess.TimeoutExpired) as e:
            log("FAIL %2d. %s\n%s" % (i, name, e))
            return 1
        log("ok   %2d. %s" % (i, name))
    log("fresh setup: all %d steps passed" % len(steps))
    return 0


def main():
    if sys.version_info < (3, 10):
        sys.exit("fresh setup: needs Python 3.10+ (this is %d.%d)" % sys.version_info[:2])
    root = tempfile.mkdtemp(prefix="cairn-fresh-")
    try:
        code = run(root=root)
    finally:
        if "--keep" in sys.argv:
            print("kept: %s" % root)
        else:
            shutil.rmtree(root, ignore_errors=True)
    sys.exit(code)


if __name__ == "__main__":
    main()
