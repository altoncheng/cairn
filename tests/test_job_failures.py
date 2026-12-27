"""Scheduled jobs that fail must say so (first self-review, 2026-12-26)."""
import datetime
import json
import os
import subprocess
import sys
import unittest
import unittest.mock

import test_okf  # noqa: F401  (sets OKF_CONFIG for every test before okf_common loads)
from test_okf import SCRIPTS, Sandbox

RUNNER = """
import sys
sys.path.insert(0, %r)
import okf_common
def ok(): print("fine")
def crash(): raise ValueError("private detail")
def refuse(): sys.exit("no index")
def code(): return 3
sys.exit(okf_common.run_job(sys.argv[1], globals()[sys.argv[2]]))
""" % SCRIPTS


class Failures(Sandbox):
    def setUp(self):
        super().setUp()
        import okf_common
        self.c = okf_common

    def job(self, how, *args, name="okf_test"):
        return subprocess.run([sys.executable, "-c", RUNNER, name, how, *args], env=self.env,
                              capture_output=True, text=True, timeout=60)

    def health(self, now=None):
        return self.c.jobs_health(self.data, now)

    def test_success_says_nothing(self):
        self.assertEqual(self.job("ok").returncode, 0)
        self.assertEqual(self.health(), "")

    def test_crash_error_exit_and_code_are_reported_and_still_fail(self):
        for how, why in (("crash", "ValueError"), ("refuse", "exit 1"), ("code", "exit 3")):
            r = self.job(how, name="okf_" + how)
            self.assertNotEqual(r.returncode, 0, how)
            self.assertIn("okf_%s 1 in 24h (%s" % (how, why), self.health())
        self.assertIn("Traceback", self.job("crash").stderr)
        self.assertIn("no index", self.job("refuse").stderr)
        self.assertTrue(self.health().startswith("JOBS FAILED: "))

    def test_only_the_error_type_is_kept(self):
        self.job("crash")
        self.assertNotIn("private", self.health())
        with open(os.path.join(self.data, "jobs", "okf_test.json")) as fh:
            self.assertNotIn("private", fh.read())

    def test_failure_shows_for_a_day_after_recovery(self):
        self.job("crash"), self.job("crash"), self.job("ok")
        self.assertIn("okf_test 2 in 24h", self.health())
        later = datetime.datetime.now() + datetime.timedelta(hours=25)
        self.assertEqual(self.health(later), "")

    def test_a_monthly_job_that_failed_stays_until_it_works(self):
        self.job("crash")
        later = datetime.datetime.now() + datetime.timedelta(days=20)
        self.assertIn("okf_test last run", self.health(later))

    def test_killed_job_shows_after_six_hours(self):
        os.makedirs(os.path.join(self.data, "jobs"))
        start = datetime.datetime(2026, 12, 26, 6, 0)
        with open(os.path.join(self.data, "jobs", "okf_test.json"), "w") as fh:
            json.dump({"started": start.isoformat(timespec="seconds"), "state": "running", "failures": []}, fh)
        self.assertEqual(self.health(start + datetime.timedelta(hours=1)), "")
        self.assertIn("didn't finish", self.health(start + datetime.timedelta(hours=7)))

    def test_dry_run_changes_no_record(self):
        self.job("crash")
        self.job("ok", "--dry-run")
        self.assertIn("okf_test 1 in 24h", self.health())
        self.assertIn("last", self.health(datetime.datetime.now() + datetime.timedelta(days=2)))

    def test_bad_record_never_breaks_a_job_or_the_health_line(self):
        os.makedirs(os.path.join(self.data, "jobs"))
        for text in ("not json", "[]", '{"started": 5, "failures": 7}'):
            with open(os.path.join(self.data, "jobs", "okf_test.json"), "w") as fh:
                fh.write(text)
            self.assertIsInstance(self.health(), str)
            self.assertEqual(self.job("ok").returncode, 0)
        self.assertEqual(self.health(), "")

    def test_unwritable_record_never_stops_the_job(self):
        with open(os.path.join(self.data, "jobs"), "w") as fh:
            fh.write("a file where the folder should be")
        r = self.job("ok")
        self.assertEqual((r.returncode, "fine" in r.stdout), (0, True), r.stderr)

    def test_health_line_and_daemon_carry_it(self):
        import okf_memory
        self.assertIn(" · JOBS FAILED: x", okf_memory.health_line([], "ai", jobs="JOBS FAILED: x"))
        self.job("crash")
        r = self.run_script("okf_daemon.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("JOBS FAILED: okf_test 1 in 24h", self.read("AI/System/log.md"))


class VanishingFiles(Sandbox):
    """iCloud may take a conflict copy away while the script handles it."""

    def test_vanished_copy_is_skipped_and_the_rest_moved(self):
        import okf_sync_tidy as s
        for n in (3, 7):
            self.write(".obsidian/workspace %d.json" % n, "{}")
        self.write(".obsidian/workspace.json", "{}")
        real = s.shutil.move

        def move(src, dst):
            if src.endswith("workspace 3.json"):
                os.remove(src)
            return real(src, dst)
        with unittest.mock.patch.object(s.shutil, "move", move):
            status, moved = s.run(self.vault, self.data)
        self.assertEqual([os.path.basename(p) for p in moved], ["workspace 7.json"])
        self.assertEqual(status["conflicts_24h"], 1)
        self.assertTrue(os.path.exists(os.path.join(self.data, "sync_status.json")))

    def test_other_move_errors_still_fail(self):
        import okf_sync_tidy as s
        self.write(".obsidian/workspace.json", "{}")
        self.write(".obsidian/workspace 3.json", "{}")
        with unittest.mock.patch.object(s.shutil, "move", side_effect=FileNotFoundError("destination")):
            with self.assertRaises(FileNotFoundError):
                s.run(self.vault, self.data)

    def test_note_vanishing_during_the_twin_check(self):
        import okf_sync_tidy as s
        self.write("Wiki/A.md", "x")
        self.write("Wiki/A 2.md", "x")
        with unittest.mock.patch.object(s.filecmp, "cmp", side_effect=FileNotFoundError):
            self.assertEqual(s.identical_twins(self.vault), [])


if __name__ == "__main__":
    unittest.main()
