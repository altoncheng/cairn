"""Tests for new_project.py: kinds, stacks, the managed .cairn/ folder, --update and --adopt
(specs/project-factory.md). Run: python3 -m unittest discover -s tests -v

Nothing here touches the real vault or ~/Code: every project and vault is a temp folder.
The web stack's own tests need node and the network (npm install), the swift stack's need
XCTest (full Xcode); each is skipped when its tools are missing.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "cairn"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_okf  # noqa: E402,F401  (sets the one shared test config before any cairn module loads)

import new_project  # noqa: E402
from okf_common import extract_frontmatter  # noqa: E402
from okf_memory import simple_fields  # noqa: E402


def fields(text):
    return simple_fields(extract_frontmatter(text)[0])

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
STRATEGY_SECTIONS = ("The question", "The fastest test", "The loop", "Pivots", "Promotion gate", "Debt")


def git(repo, *args, check=True):
    return subprocess.run(["git", "-C", repo] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, check=check).stdout


def tree(repo):
    """{relative path: bytes} for every file outside .git."""
    out = {}
    for folder, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
        for name in files:
            path = os.path.join(folder, name)
            with open(path, "rb") as fh:
                out[os.path.relpath(path, repo)] = fh.read()
    return out


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="okf-np-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.vault = os.path.join(self.root, "vault")
        os.makedirs(os.path.join(self.vault, "Wiki"))
        self.code = os.path.join(self.root, "code")
        self._env = {k: os.environ.get(k) for k in GIT_ENV}
        os.environ.update(GIT_ENV)
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def make(self, name="Tide Game", kind="software", stack="none", git_init=True):
        return new_project.new_project(name, "a game: about tides", kind, stack, projects_dir=self.code,
                                       vault=self.vault, today=datetime.date(2027, 2, 1), git=git_init)

    def read(self, *parts):
        with open(os.path.join(*parts), encoding="utf-8") as fh:
            return fh.read()


class Scaffold(Base):
    def test_repo_and_pointer_note(self):
        self.assertEqual(new_project.slugify("My Game: Tides!"), "my-game-tides")
        repo, note = self.make(git_init=False)
        self.assertEqual(repo, os.path.join(self.code, "tide-game"))
        for named in ("AGENTS.md", "docs/brief.md", "docs/strategy.md"):
            text = self.read(repo, named)
            self.assertNotIn("<PROJECT NAME>", text)
            self.assertIn("Tide Game", text)
        fm = fields(self.read(note))
        self.assertEqual((fm["kind"], fm["status"], str(fm["started"])), ("software", "active", "2027-02-01"))
        self.assertIn("strategy", fm["next"])
        with self.assertRaises(FileExistsError):
            self.make(git_init=False)

    def test_bad_kind_or_stack_or_work_with_stack(self):
        for kind, stack in (("game", "none"), ("software", "cobol"), ("work", "python")):
            with self.assertRaises(ValueError):
                self.make(kind=kind, stack=stack, git_init=False)
        self.assertFalse(os.path.exists(os.path.join(self.code, "tide-game")))


class Managed(Base):
    def test_strategy_rules_and_lock(self):
        for kind in ("software", "work"):
            repo, _ = self.make("P " + kind, kind=kind, git_init=False)
            strategy = self.read(repo, "docs", "strategy.md")
            for section in STRATEGY_SECTIONS:
                self.assertIn("## " + section, strategy)
            rules = self.read(repo, ".cairn", "rules.md")
            self.assertIn("First task", rules)
            self.assertIn("docs/strategy.md", rules)
            self.assertIn("Read `.cairn/rules.md` first", self.read(repo, "AGENTS.md"))
            lock = json.loads(self.read(repo, ".cairn", "lock.json"))
            self.assertEqual((lock["kind"], lock["stack"]), (kind, "none"))
            self.assertEqual(set(lock["files"]), set(new_project.managed_files(kind, "none")))
            for rel, digest in lock["files"].items():
                with open(os.path.join(repo, rel), "rb") as fh:
                    self.assertEqual(new_project._sha(fh.read()), digest, rel)

    def test_project_secret_scan_needs_no_vault_code(self):
        data = new_project.managed_files("software", "none")[".cairn/secret_scan.py"].decode()
        self.assertNotRegex(data, r"(?m)^from okf_common|^import okf_common")


class WorkKind(Base):
    def test_layout(self):
        repo, note = self.make("Pitch", kind="work", git_init=False)
        for rel in ("docs/brief.md", "docs/rubric.md", "docs/strategy.md", "specs/_TEMPLATE.md",
                    "drafts/README.md", "deliverables/README.md", "reviews/README.md"):
            self.assertTrue(os.path.isfile(os.path.join(repo, rel)), rel)
        for software_only in ("src", "experiments", ".claude"):
            self.assertFalse(os.path.exists(os.path.join(repo, software_only)), software_only)
        ignore = self.read(repo, ".gitignore")
        for pattern in ("*.mov", "*.psd", "renders/", ".env"):
            self.assertIn(pattern, ignore.splitlines())
        self.assertIn("work", self.read(repo, ".cairn", "rules.md").lower())
        self.assertEqual(fields(self.read(note))["kind"], "work")


class Stacks(Base):
    def test_every_ci_action_pinned_and_dependabot(self):
        for stack in new_project.STACKS:
            files = new_project.managed_files("software", stack)
            ci = files[".github/workflows/ci.yml"].decode()
            uses = re.findall(r"uses:\s*(\S+)", ci)
            self.assertTrue(uses, stack)
            for u in uses:
                self.assertRegex(u, r"@[0-9a-f]{40}$", "%s: %s" % (stack, u))
            self.assertNotIn("{{", ci)
            self.assertIn("secret_scan.py --repo . --history", ci)
            self.assertIn("github-actions", files[".github/dependabot.yml"].decode())

    def test_python_first_commit_passes_its_tests_and_base_checks(self):
        repo, _ = self.make("Py", stack="python")
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=repo,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        for cmd in (["check_links.py", "."], ["secret_scan.py", "--repo", ".", "--history"]):
            r = subprocess.run([sys.executable, os.path.join(".cairn", cmd[0])] + cmd[1:], cwd=repo,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
            self.assertEqual(r.returncode, 0, r.stdout)
        if shutil.which("ruff"):
            self.assertEqual(subprocess.run(["ruff", "check", "src", "tests"], cwd=repo).returncode, 0)
        self.assertEqual(git(repo, "status", "--porcelain"), "")

    @unittest.skipUnless(shutil.which("npm") and os.environ.get("CAIRN_NETWORK_TESTS"),
                         "needs npm and CAIRN_NETWORK_TESTS=1 (npm install downloads packages)")
    def test_web_first_commit_passes_lint_and_tests(self):
        repo, _ = self.make("Web", stack="web")
        self.assertTrue(os.path.isfile(os.path.join(repo, "package-lock.json")))
        for script in ("lint", "test"):
            r = subprocess.run(["npm", "run", script], cwd=repo, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, universal_newlines=True)
            self.assertEqual(r.returncode, 0, r.stdout)

    @unittest.skipUnless(shutil.which("swift") and subprocess.run(["xcrun", "--find", "xctest"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
                         if shutil.which("xcrun") else False, "needs swift with XCTest (full Xcode)")
    def test_swift_first_commit_passes(self):
        repo, _ = self.make("Sw", stack="swift")
        r = subprocess.run(["swift", "test"], cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True)
        self.assertEqual(r.returncode, 0, r.stdout)


class Hook(Base):
    def test_commit_with_a_key_is_blocked(self):
        repo, _ = self.make()
        head = git(repo, "rev-parse", "HEAD")
        with open(os.path.join(repo, "src", "config.py"), "w") as fh:
            fh.write("aws = 'AKIA" + "Q" * 16 + "'\n")
        git(repo, "add", "-A")
        r = subprocess.run(["git", "-C", repo, "commit", "-qm", "oops"], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, universal_newlines=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("AWS key", r.stderr)
        self.assertEqual(git(repo, "rev-parse", "HEAD"), head)


class Update(Base):
    def stale(self, repo, rel, old=b"old version\n"):
        """Make a managed file look like an older Cairn wrote it: file and lock agree on old content."""
        with open(os.path.join(repo, rel), "wb") as fh:
            fh.write(old)
        lock_path = os.path.join(repo, ".cairn", "lock.json")
        lock = json.loads(self.read(lock_path))
        lock["files"][rel] = new_project._sha(old)
        with open(lock_path, "w") as fh:
            json.dump(lock, fh)
        git(repo, "commit", "-qam", "older cairn")

    def test_updates_on_a_branch_and_leaves_main(self):
        repo, _ = self.make()
        self.stale(repo, ".cairn/rules.md")
        main = git(repo, "rev-parse", "HEAD")
        report = new_project.update(repo, today=datetime.date(2027, 3, 1))
        self.assertEqual(report["branch"], "cairn-update-2027-03-01")
        self.assertEqual(report["updated"], [".cairn/rules.md"])
        self.assertEqual(git(repo, "rev-parse", "HEAD"), main)
        self.assertEqual(self.read(repo, ".cairn", "rules.md"), "old version\n")
        on_branch = git(repo, "show", "cairn-update-2027-03-01:.cairn/rules.md")
        self.assertIn("First task", on_branch)
        self.assertEqual(git(repo, "status", "--porcelain"), "")

    def test_up_to_date_makes_no_branch(self):
        repo, _ = self.make()
        report = new_project.update(repo)
        self.assertEqual(report["branch"], "")
        self.assertNotIn("cairn-update", git(repo, "branch"))

    def test_locally_edited_file_is_left_alone(self):
        repo, _ = self.make()
        self.stale(repo, ".cairn/rules.md")
        with open(os.path.join(repo, ".github", "workflows", "ci.yml"), "a") as fh:
            fh.write("      - run: echo mine\n")
        git(repo, "commit", "-qam", "my CI step")
        report = new_project.update(repo, today=datetime.date(2027, 3, 1))
        self.assertIn(".github/workflows/ci.yml", report["kept_local"])
        self.assertIn("echo mine", git(repo, "show", report["branch"] + ":.github/workflows/ci.yml"))

    def test_dirty_repo_refused(self):
        repo, _ = self.make()
        self.stale(repo, ".cairn/rules.md")
        with open(os.path.join(repo, "notes.txt"), "w") as fh:
            fh.write("wip")
        before = tree(repo)
        with self.assertRaises(RuntimeError):
            new_project.update(repo)
        self.assertEqual(tree(repo), before)
        self.assertNotIn("cairn-update", git(repo, "branch"))


class Adopt(Base):
    def existing_repo(self):
        repo = os.path.join(self.root, "old-repo")
        os.makedirs(os.path.join(repo, ".github", "workflows"))
        for rel, text in (("README.md", "# Old\n"), ("AGENTS.md", "# mine\n"),
                          (".github/workflows/ci.yml", "name: mine\n")):
            with open(os.path.join(repo, rel), "w") as fh:
                fh.write(text)
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "init")
        return repo

    def test_adds_only_cairn_and_note(self):
        repo = self.existing_repo()
        before = tree(repo)
        report = new_project.adopt(repo, "Old Repo", vault=self.vault, today=datetime.date(2027, 3, 1))
        self.assertEqual(tree(repo), before)  # main untouched
        git(repo, "checkout", "-q", report["branch"])
        after = tree(repo)
        for rel, data in before.items():
            self.assertEqual(after[rel], data, rel)
        added = sorted(set(after) - set(before))
        self.assertTrue(added)
        self.assertTrue(all(rel.startswith(".cairn" + os.sep) for rel in added), added)
        self.assertIn("docs/strategy.md", report["missing"])
        self.assertNotIn(".github/workflows/ci.yml", report["missing"])
        fm = fields(self.read(report["note"]))
        self.assertEqual((fm["kind"], fm["status"]), ("software", "active"))

    def test_then_update_keeps_the_repos_own_ci(self):
        repo = self.existing_repo()
        branch = new_project.adopt(repo, "Old Repo", vault=self.vault)["branch"]
        git(repo, "merge", "-q", branch)
        report = new_project.update(repo, today=datetime.date(2027, 3, 2))
        self.assertIn(".github/workflows/ci.yml", report["kept_local"])
        self.assertEqual(git(repo, "show", report["branch"] + ":.github/workflows/ci.yml"), "name: mine\n")

    def test_dirty_or_already_adopted_refused(self):
        repo = self.existing_repo()
        with open(os.path.join(repo, "README.md"), "a") as fh:
            fh.write("wip\n")
        with self.assertRaises(RuntimeError):
            new_project.adopt(repo, "Old Repo", vault=self.vault)
        git(repo, "checkout", "-q", "--", "README.md")
        made, _ = self.make()
        with self.assertRaises(RuntimeError):
            new_project.adopt(made, "Tide Game", vault=self.vault)


class LinkCheck(Base):
    def test_broken_relative_link_reported(self):
        import check_links
        os.makedirs(os.path.join(self.root, "d"))
        with open(os.path.join(self.root, "d", "a.md"), "w") as fh:
            fh.write("[ok](a.md) [web](https://x.y) [gone](missing.md#x)\n`[code](nope.md)`\n"
                     "```\n[fenced](nope.md)\n```\n")
        self.assertEqual(check_links.broken_links(os.path.join(self.root, "d")), ["a.md:1: missing.md#x"])


if __name__ == "__main__":
    unittest.main()
