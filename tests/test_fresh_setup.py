"""The fresh-setup check (specs/fresh-setup.md) and pinned CI actions (queue 3)."""
import os
import re
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
import fresh_setup_check as fresh  # noqa: E402


@unittest.skipIf(sys.version_info < (3, 10), "Cairn needs Python 3.10+; the check runs every script")
class FreshSetup(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cairn-fresh-test-")
        self.lines = []

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_fresh_vault_setup_runs_end_to_end(self):
        code = fresh.run(root=self.root, log=self.lines.append)
        self.assertEqual(code, 0, "\n".join(self.lines))
        self.assertEqual(len([l for l in self.lines if l.startswith("ok ")]), len(fresh.STEPS))

    def test_a_failing_step_stops_the_check(self):
        def broken(c):
            raise fresh.StepFailed("boom output")

        def never(c):
            self.fail("ran a step after a failure")

        code = fresh.run(steps=[fresh.init, broken, never], root=self.root, log=self.lines.append)
        self.assertEqual(code, 1)
        self.assertIn("FAIL  2. broken\nboom output", "\n".join(self.lines))


class PinnedActions(unittest.TestCase):
    def test_every_action_is_pinned_to_a_commit(self):
        with open(os.path.join(REPO, ".github", "workflows", "ci.yml")) as fh:
            uses = re.findall(r"uses:\s*(\S+)", fh.read())
        self.assertTrue(uses)
        for u in uses:
            self.assertRegex(u, r"@[0-9a-f]{40}$", u)

    def test_dependabot_watches_the_actions(self):
        with open(os.path.join(REPO, ".github", "dependabot.yml")) as fh:
            self.assertIn('package-ecosystem: "github-actions"', fh.read())


if __name__ == "__main__":
    unittest.main()
