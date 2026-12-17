"""Tests for install.py and the installed-copy health check (specs/vault-install.md)."""
import ast
import datetime
import glob
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAIRN = os.path.join(ROOT, "cairn")
sys.path.insert(0, CAIRN)
os.environ.setdefault("OKF_DATA_DIR", tempfile.mkdtemp(prefix="okf_install_test_"))
import install  # noqa: E402

T0 = datetime.datetime(2026, 12, 15, 9, 0, 0)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cairn_install_")
        self.src = os.path.join(self.tmp, "src")
        self.vault = os.path.join(self.tmp, "vault")
        self.data = os.path.join(self.tmp, "data")
        self.scripts = os.path.join(self.vault, "AI", "Scripts")
        os.makedirs(self.src)
        os.makedirs(self.vault)
        self.set_source({"a.py": "print('a1')\n", "b.py": "print('b1')\n"}, repo_only=["tool.py"])
        self.log = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def set_source(self, files, repo_only=()):
        for name in os.listdir(self.src):
            os.remove(os.path.join(self.src, name))
        for name, text in files.items():
            with open(os.path.join(self.src, name), "w") as fh:
                fh.write(text)
        with open(os.path.join(self.src, "MANIFEST"), "w") as fh:
            fh.write("# test\n" + "".join(n + "\n" for n in files) + "".join("!" + n + "\n" for n in repo_only))

    def run_install(self, minute=0, **kw):
        kw.setdefault("version", "abc1234")
        return install.install(self.vault, source=self.src, data_dir=self.data,
                               now=T0 + datetime.timedelta(minutes=minute), log=self.log.append, **kw)

    def read(self, name):
        with open(os.path.join(self.scripts, name)) as fh:
            return fh.read()

    def write(self, name, text):
        os.makedirs(self.scripts, exist_ok=True)
        with open(os.path.join(self.scripts, name), "w") as fh:
            fh.write(text)

    def lock(self):
        with open(os.path.join(self.scripts, install.LOCK_NAME)) as fh:
            return json.load(fh)

    def snapshot(self):
        out = {}
        for p in glob.glob(os.path.join(self.scripts, "**"), recursive=True):
            if os.path.isfile(p):
                with open(p, "rb") as fh:
                    out[p] = fh.read()
        return out

    def test_fresh_install_copies_files_and_writes_matching_lock(self):
        self.assertEqual(self.run_install(), 0)
        self.assertEqual(self.read("a.py"), "print('a1')\n")
        lock = self.lock()
        self.assertEqual(lock["cairn_version"], "abc1234")
        self.assertEqual(lock["files"], {"a.py": sha(b"print('a1')\n"), "b.py": sha(b"print('b1')\n")})
        self.assertFalse(os.path.exists(os.path.join(self.scripts, "tool.py")))

    def test_rerun_with_nothing_changed_writes_nothing(self):
        self.run_install()
        before = {p: os.stat(p).st_mtime_ns for p in self.snapshot()}
        self.assertEqual(self.run_install(minute=5, version="def5678"), 0)
        self.assertEqual({p: os.stat(p).st_mtime_ns for p in self.snapshot()}, before)
        self.assertEqual(self.lock()["cairn_version"], "abc1234")
        self.assertIn("nothing to install", self.log[-1])

    def test_upgrade_replaces_files_that_match_the_lock(self):
        self.run_install()
        self.set_source({"a.py": "print('a2')\n", "b.py": "print('b1')\n"})
        self.assertEqual(self.run_install(minute=1, version="def5678"), 0)
        self.assertEqual(self.read("a.py"), "print('a2')\n")
        self.assertEqual(self.lock()["cairn_version"], "def5678")
        self.assertEqual(self.lock()["files"]["a.py"], sha(b"print('a2')\n"))

    def test_hand_edit_blocks_everything_unless_overwrite(self):
        self.run_install()
        self.write("a.py", "print('edited')\n")
        self.set_source({"a.py": "print('a2')\n", "b.py": "print('b2')\n"})
        before = self.snapshot()
        self.assertEqual(self.run_install(minute=1), 1)
        self.assertEqual(self.snapshot(), before)
        self.assertTrue(any("edited" in line and "a.py" in line for line in self.log))
        self.assertEqual(self.run_install(minute=2, overwrite=True), 0)
        self.assertEqual(self.read("a.py"), "print('a2')\n")
        backup = os.path.join(self.data, "backups", "install-2026-12-15-090200", "a.py")
        with open(backup) as fh:
            self.assertEqual(fh.read(), "print('edited')\n")

    def test_vaults_own_copy_blocks_unless_overwrite(self):
        self.write("a.py", "print('vault copy')\n")
        self.assertEqual(self.run_install(), 1)
        self.assertFalse(os.path.exists(os.path.join(self.scripts, install.LOCK_NAME)))
        self.assertTrue(any("own copy" in line for line in self.log))
        self.assertEqual(self.run_install(minute=1, overwrite=True), 0)
        self.assertEqual(self.read("a.py"), "print('a1')\n")

    def test_files_not_in_manifest_are_untouched(self):
        self.write(".env", "SECRET=x\n")
        self.write("okf_budget.py", "print('mine')\n")
        os.makedirs(os.path.join(self.scripts, "tests"))
        self.write("tests/test_mine.py", "pass\n")
        self.run_install()
        self.assertEqual(self.read(".env"), "SECRET=x\n")
        self.assertEqual(self.read("okf_budget.py"), "print('mine')\n")
        self.assertEqual(self.read("tests/test_mine.py"), "pass\n")

    def test_dropped_file_is_left_and_reported(self):
        self.run_install()
        self.set_source({"a.py": "print('a1')\n"})
        self.assertEqual(self.run_install(minute=1), 0)
        self.assertEqual(self.read("b.py"), "print('b1')\n")
        self.assertTrue(any("dropped" in line and "b.py" in line for line in self.log))
        self.assertNotIn("b.py", self.lock()["files"])

    def test_dry_run_writes_nothing(self):
        self.assertEqual(self.run_install(dry_run=True), 0)
        self.assertFalse(os.path.exists(self.scripts))
        self.assertTrue(any("new" in line and "a.py" in line for line in self.log))

    def test_interrupted_install_is_caught_next_time(self):
        self.run_install()
        self.set_source({"a.py": "print('a2')\n", "b.py": "print('b2')\n"})
        self.write("a.py", "print('a2')\n")  # the crash wrote a.py; the lock still says a1
        self.assertEqual(self.run_install(minute=1), 0)  # a.py already matches Cairn: fine
        self.write("b.py", "print('half')\n")
        self.set_source({"a.py": "print('a3')\n", "b.py": "print('b3')\n"})
        self.assertEqual(self.run_install(minute=2), 1)

    def test_icloud_placeholder_is_unreadable_not_edited(self):
        self.run_install()
        os.remove(os.path.join(self.scripts, "a.py"))
        self.write(".a.py.icloud", "stub")
        self.assertEqual(self.run_install(minute=1), 1)
        self.assertTrue(any("unreadable" in line and "a.py" in line for line in self.log))
        self.assertFalse(any(line.strip().startswith("edited") for line in self.log))

    def test_restore_script_puts_the_vault_back(self):
        self.write("a.py", "print('vault copy')\n")
        self.run_install(overwrite=True)
        restore = os.path.join(self.data, "backups", "install-2026-12-15-090000", "restore.sh")
        subprocess.run(["sh", restore], check=True, capture_output=True)
        self.assertEqual(self.read("a.py"), "print('vault copy')\n")
        self.assertFalse(os.path.exists(os.path.join(self.scripts, "b.py")))
        self.assertFalse(os.path.exists(os.path.join(self.scripts, install.LOCK_NAME)))
        self.assertTrue(any("Undo: sh" in line for line in self.log))

    def test_unclean_checkout_refused_unless_dev(self):
        self.assertEqual(install.resolve_version("abc1234", []), "abc1234")
        with self.assertRaises(SystemExit) as e:
            install.resolve_version("abc1234", ["cairn/okf_daemon.py"])
        self.assertIn("cairn/okf_daemon.py", str(e.exception.code))
        self.assertEqual(install.resolve_version("abc1234", ["cairn/okf_daemon.py"], dev=True), "abc1234+dev")
        self.assertEqual(install.resolve_version("abc1234", [], dev=True), "abc1234+dev")
        with self.assertRaises(SystemExit):
            install.resolve_version("", [], dev=True)

    def test_health_line(self):
        import okf_common  # imported late: test_okf sets its config before the first import
        self.assertEqual(okf_common.cairn_health(self.scripts), "")
        self.run_install()
        self.assertEqual(okf_common.cairn_health(self.scripts), "cairn abc1234")
        self.write("b.py", "print('edited')\n")
        self.assertEqual(okf_common.cairn_health(self.scripts), "cairn abc1234 · cairn: 1 edited (b.py)")


class RepoTest(unittest.TestCase):
    def test_manifest_covers_every_script(self):
        files, repo_only = install.read_manifest(CAIRN)
        scripts = {os.path.basename(p) for p in glob.glob(os.path.join(CAIRN, "*.py"))}
        self.assertEqual(scripts - set(files) - set(repo_only), set(), "add these to cairn/MANIFEST")
        self.assertEqual((set(files) | set(repo_only)) - scripts, set(), "MANIFEST names missing files")
        self.assertNotIn("init.py", files)

    @unittest.skipUnless(hasattr(sys, "stdlib_module_names"), "needs Python 3.10+")
    def test_core_scripts_stdlib_only(self):
        files, _ = install.read_manifest(CAIRN)
        own = {os.path.splitext(f)[0] for f in glob.glob1(CAIRN, "*.py")}
        allowed = {"yaml"}  # the indexer's one dependency (design I12)
        for name in files:
            with open(os.path.join(CAIRN, name)) as fh:
                tree = ast.parse(fh.read())
            for node in tree.body:  # top level only: optional imports sit inside functions
                mods = []
                if isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    mods = [node.module]
                for m in mods:
                    top = m.split(".")[0]
                    self.assertTrue(top in sys.stdlib_module_names or top in own or top in allowed,
                                    "%s imports %s at top level" % (name, m))

    def test_installed_layout_runs_without_the_checkout(self):
        """The daemon's init import is optional once installed (init.py stays in the repo)."""
        with open(os.path.join(CAIRN, "okf_daemon.py")) as fh:
            src = fh.read()
        self.assertIn("except ImportError:  # installed in a vault", src)


if __name__ == "__main__":
    unittest.main()
