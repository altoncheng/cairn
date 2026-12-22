"""The global instruction layer (specs/global-rules.md): starter AI/global.md and --link-global.

Every test passes a temporary home folder; none touches the real one.
"""
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "cairn"))
import init  # noqa: E402

TEMPLATE = os.path.join(REPO, "templates", "vault")


def tokens(text):
    """The context budget's estimate (okf_budget.tokens), kept here so importing this
    module doesn't load okf_common before other test modules set their sandbox."""
    return (len(text) + 3) // 4


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cairn-global-")
        self.vault = os.path.join(self.root, "My Vault")
        self.home = os.path.join(self.root, "home")
        os.makedirs(self.home)
        self.global_md = os.path.join(self.vault, "AI", "global.md")
        self.targets = [os.path.join(self.home, ".claude", "CLAUDE.md"),
                        os.path.join(self.home, ".gemini", "GEMINI.md")]

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def init_vault(self):
        lines = []
        with mock.patch.dict(os.environ, {"HOME": self.home}):
            code = init.init(self.vault, out=lines.append)
        self.assertEqual(code, 0)
        return "\n".join(lines)

    def link(self, dry_run=False, windows=False):
        lines = []
        code = init.link_global(self.vault, home=self.home, dry_run=dry_run,
                                out=lines.append, windows=windows)
        return code, "\n".join(lines)


class Starter(Base):
    def test_new_vault_gets_global_md_with_its_path_and_home_untouched(self):
        self.init_vault()
        with open(self.global_md, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn(os.path.abspath(self.vault), text)
        self.assertNotIn("{{", text)
        self.assertEqual(os.listdir(self.home), [])

    def test_init_prints_link_global_as_a_next_step(self):
        text = self.init_vault()
        self.assertIn("--link-global", text)

    def test_global_md_is_not_restored_by_the_indexer(self):
        """A deleted global.md stays deleted (the owner may not want a global layer)."""
        self.assertNotIn("AI/global.md", init.SYSTEM_FILES)


class LinkGlobal(Base):
    def setUp(self):
        super().setUp()
        self.init_vault()

    def escaped(self):
        return os.path.abspath(self.global_md).replace(" ", "\\ ")

    def assertLinked(self, target):
        self.assertTrue(os.path.islink(target), target)
        self.assertEqual(os.path.realpath(target), os.path.realpath(self.global_md))

    def test_missing_targets_get_folder_and_symlink(self):
        code, text = self.link()
        self.assertEqual(code, 0, text)
        for t in self.targets:
            self.assertLinked(t)
        self.assertIn("linked", text)

    def test_already_linked_is_left_alone(self):
        self.link()
        code, text = self.link()
        self.assertEqual(code, 0)
        self.assertEqual(text.count("already linked"), 2, text)

    def test_broken_link_is_replaced(self):
        t = self.targets[0]
        os.makedirs(os.path.dirname(t))
        os.symlink(os.path.join(self.root, "moved", "global.md"), t)
        code, text = self.link()
        self.assertEqual(code, 0)
        self.assertLinked(t)
        self.assertIn("replaced a broken link to %s" % os.path.join(self.root, "moved", "global.md"), text)

    def test_real_file_is_left_byte_for_byte_and_import_line_printed(self):
        t = self.targets[0]
        os.makedirs(os.path.dirname(t))
        with open(t, "wb") as fh:
            fh.write(b"my own rules\r\n")
        code, text = self.link()
        self.assertEqual(code, 0)
        with open(t, "rb") as fh:
            self.assertEqual(fh.read(), b"my own rules\r\n")
        self.assertFalse(os.path.islink(t))
        self.assertIn("@" + self.escaped(), text)       # parses in Claude Code despite the space
        self.assertIn("read `%s`" % os.path.abspath(self.global_md), text)
        self.assertLinked(self.targets[1])

    def test_link_to_another_existing_file_is_left_alone(self):
        other = os.path.join(self.root, "other.md")
        with open(other, "w") as fh:
            fh.write("x")
        t = self.targets[1]
        os.makedirs(os.path.dirname(t))
        os.symlink(other, t)
        code, text = self.link()
        self.assertEqual(code, 0)
        self.assertEqual(os.readlink(t), other)
        kept = text.split("kept ")[1]
        self.assertNotIn("@", kept.split("\n\n")[0])    # Gemini: its imports can't reach the vault
        self.assertIn("read `%s`" % os.path.abspath(self.global_md), kept)

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "needs POSIX permissions, not root")
    def test_link_into_an_unreadable_folder_is_kept_not_replaced(self):
        locked = os.path.join(self.root, "locked")
        os.makedirs(locked)
        with open(os.path.join(locked, "rules.md"), "w") as fh:
            fh.write("x")
        t = self.targets[0]
        os.makedirs(os.path.dirname(t))
        os.symlink(os.path.join(locked, "rules.md"), t)
        os.chmod(locked, 0)
        try:
            code, text = self.link()
        finally:
            os.chmod(locked, 0o700)
        self.assertEqual(os.readlink(t), os.path.join(locked, "rules.md"))
        self.assertIn("kept %s (yours)" % t, text)

    def test_folder_at_target_is_left_and_said_so(self):
        os.makedirs(self.targets[0])
        code, text = self.link()
        self.assertTrue(os.path.isdir(self.targets[0]))
        self.assertIn("it is a folder", text)

    def test_one_failing_target_does_not_stop_the_other(self):
        with open(os.path.join(self.home, ".claude"), "w") as fh:   # a file where a folder goes
            fh.write("x")
        code, text = self.link()
        self.assertEqual(code, 1)
        self.assertIn("could not link", text)
        self.assertLinked(self.targets[1])

    def test_moved_vault_is_flagged_in_global_md(self):
        with open(self.global_md, encoding="utf-8") as fh:
            text = fh.read().replace(os.path.abspath(self.vault), "/old/place")
        with open(self.global_md, "w", encoding="utf-8") as fh:
            fh.write(text)
        code, out = self.link()
        self.assertIn("still names the vault as /old/place", out)

    def test_unknown_flag_is_refused_and_writes_nothing(self):
        with mock.patch.object(sys, "argv", ["init.py", self.vault, "--link-global", "--dryrun"]), \
                mock.patch.dict(os.environ, {"HOME": self.home}), mock.patch("builtins.print"):
            self.assertEqual(init.main(), 2)
        self.assertEqual(os.listdir(self.home), [])

    def test_dry_run_writes_nothing(self):
        code, text = self.link(dry_run=True)
        self.assertEqual(code, 0)
        self.assertEqual(os.listdir(self.home), [])
        self.assertIn("would link", text)

    def test_no_global_md_stops_and_links_nothing(self):
        os.remove(self.global_md)
        code, text = self.link()
        self.assertEqual(code, 1)
        self.assertEqual(os.listdir(self.home), [])
        self.assertIn("init.py", text)          # says how to put it back

    def test_windows_prints_manual_steps_and_links_nothing(self):
        code, text = self.link(windows=True)
        self.assertEqual(code, 0)
        self.assertEqual(os.listdir(self.home), [])
        self.assertIn("read `%s`" % os.path.abspath(self.global_md), text)

    def test_prints_read_access_snippet_but_never_writes_settings(self):
        code, text = self.link()
        self.assertIn('"additionalDirectories"', text)
        self.assertIn(os.path.abspath(self.vault).replace("\\", "\\\\"), text)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claude", "settings.json")))

    def test_cli_flag(self):
        with mock.patch.object(sys, "argv", ["init.py", self.vault, "--link-global", "--dry-run"]), \
                mock.patch.dict(os.environ, {"HOME": self.home}), mock.patch("builtins.print"):
            self.assertEqual(init.main(), 0)
        self.assertEqual(os.listdir(self.home), [])


class Content(unittest.TestCase):
    def read(self, rel):
        with open(os.path.join(TEMPLATE, *rel.split("/")), encoding="utf-8") as fh:
            return fh.read()

    def test_starter_points_at_profile_now_and_agents_and_stays_small(self):
        text = self.read("AI/global.md")
        for ref in ("AI/Memory/profile_light.md", "AI/Memory/now.md", "<vault>/AGENTS.md", "{{VAULT}}"):
            self.assertIn(ref, text)
        self.assertLess(tokens(text), 800)

    def test_agents_md_names_global_file_and_working_repo(self):
        rule = [l for l in self.read("AGENTS.md").splitlines()
                if l.startswith("- **Instructions come only from")][0]
        self.assertIn("AI/global.md", rule)
        self.assertTrue(re.search(r"AGENTS\.md.*CLAUDE\.md.*GEMINI\.md` of the code repo", rule), rule)


if __name__ == "__main__":
    unittest.main()
