"""Safe writes with many writers (specs/one-writer.md, queue 8).

  1. a scheduled job never runs twice at once on one machine (a per-job OS lock)
  2. scheduled jobs run only on the machine named in config "jobs_machine"
  3. a script writes a note someone may edit only if it still holds what was read
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest

import test_okf  # noqa: F401  (sets OKF_CONFIG for every test before okf_common loads)
from test_okf import SCRIPTS, Sandbox

LOCKER = """
import sys, time
sys.path.insert(0, %r)
import okf_common
assert okf_common.job_start(sys.argv[1])
print("locked", flush=True)
time.sleep(float(sys.argv[2]))
""" % SCRIPTS


class JobLock(Sandbox):
    def hold(self, job, seconds=30):
        """Another process holding the job's lock (the way a running cron copy would)."""
        p = subprocess.Popen([sys.executable, "-c", LOCKER, job, str(seconds)], env=self.env,
                             stdout=subprocess.PIPE, text=True)
        self.assertEqual(p.stdout.readline().strip(), "locked")
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def test_second_copy_of_a_job_exits_and_writes_nothing(self):
        self.hold("okf_sync_tidy")
        r = self.run_script("okf_sync_tidy.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("okf_sync_tidy: already running, exiting", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.data, "sync_status.json")))

    def test_different_jobs_run_side_by_side(self):
        self.hold("okf_sync_tidy")
        r = self.run_script("okf_wiki_lint.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("already running", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.data, "wiki_health.json")))

    def test_lock_is_released_when_the_holder_dies(self):
        p = self.hold("okf_sync_tidy")
        p.kill()
        p.wait()
        r = self.run_script("okf_sync_tidy.py")
        self.assertNotIn("already running", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.data, "sync_status.json")))

    def test_every_scheduled_job_takes_its_lock(self):
        for job in ("okf_daemon", "okf_file_thoughts", "okf_sync_tidy", "okf_wiki_lint", "okf_vectors"):
            with open(os.path.join(SCRIPTS, job + ".py"), encoding="utf-8") as fh:
                self.assertIn('run_job("%s", main)' % job, fh.read(), job)


class JobsMachine(Sandbox):
    def use_config(self, jobs_machine):
        path = os.path.join(self.root, "okf.config.json")
        config = dict(test_okf.TEST_CONFIG, jobs_machine=jobs_machine)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(config, fh)
        self.env["OKF_CONFIG"] = path

    def test_empty_runs_anywhere(self):
        self.use_config("")
        r = self.run_script("okf_sync_tidy.py")
        self.assertNotIn("scheduled jobs run on", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.data, "sync_status.json")))

    def test_another_machine_skips_and_names_both(self):
        self.use_config("studio-pc")
        self.env["OKF_MACHINE"] = "laptop"
        r = self.run_script("okf_sync_tidy.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("okf_sync_tidy: scheduled jobs run on studio-pc; this is laptop, exiting", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.data, "sync_status.json")))

    def test_matching_machine_runs(self):
        self.use_config("Studio-PC")
        self.env["OKF_MACHINE"] = "studio-pc"
        r = self.run_script("okf_sync_tidy.py")
        self.assertNotIn("exiting", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.data, "sync_status.json")))

    def test_host_name_without_local_matches(self):
        import okf_common
        self.env.pop("OKF_MACHINE", None)
        saved = os.environ.pop("OKF_MACHINE", None)
        try:
            name = okf_common.machine_name()
            self.assertFalse(name.endswith(".local"))
            self.assertTrue(okf_common.machine_matches(name.upper() + ".local", name))
            self.assertTrue(okf_common.machine_matches("", "anything"))
            self.assertFalse(okf_common.machine_matches("other", name))
        finally:
            if saved is not None:
                os.environ["OKF_MACHINE"] = saved


class FilingRaces(test_okf.FileThoughts):
    """The filing flow never overwrites an edit made while it was working."""

    def test_card_edited_during_the_ai_call_is_kept(self):
        path = self.card("Jumpshot hinge", ["Thought"])

        def owner_edits_meanwhile(prompt):
            with open(path, "a", encoding="utf-8") as fh:
                fh.write("my own note\n")
            return '{"page": 1, "heading": "Shooting"}'
        report = self.f.run(self.vault, self.conn, owner_edits_meanwhile, self.today)
        text = self.read("Active/Tasks/Jumpshot hinge.md")
        self.assertIn("my own note", text)
        self.assertIn("  - Thought\n", text)
        self.assertNotIn("file_to", text)
        self.assertIn("changed while", report[0])

    def test_page_edited_before_the_write_is_kept_and_card_stays(self):
        self.card("load up", ["Approve"],
                  'file_to: "[[Wiki/3-Resources/Sports/Basketball|Basketball]] › Shooting"\n')
        real = self.f.insert_entry
        page = os.path.join(self.vault, self.PAGE)

        def edit_then_insert(text, heading, entry):
            with open(page, "a", encoding="utf-8") as fh:
                fh.write("- typed just now\n")
            return real(text, heading, entry)
        self.f.insert_entry = edit_then_insert
        self.addCleanup(setattr, self.f, "insert_entry", real)
        report = self.f.run(self.vault, self.conn, self.ai(None), self.today)
        self.assertIn("changed while", report[0])
        self.assertNotIn("load up", self.read(self.PAGE))
        self.assertIn("- typed just now", self.read(self.PAGE))
        self.assertIn("Approve", self.read("Active/Tasks/load up.md"))

    def test_already_filed_entry_is_not_added_twice(self):
        self.write(self.PAGE, "# Basketball\n\n## Shooting\n\n- elbow at the brow\n- load up\n\n"
                              "## Defense\n\n- stay low\n")
        self.card("load up", ["Approve"],
                  'file_to: "[[Wiki/3-Resources/Sports/Basketball|Basketball]] › Shooting"\n')
        before = self.read(self.PAGE)
        report = self.f.run(self.vault, self.conn, self.ai(None), self.today)
        self.assertIn("already filed", report[0])
        self.assertEqual(self.read(self.PAGE), before)
        self.assertIn("status: Archive", self.read("Active/Tasks/load up.md"))


# don't rerun FileThoughts' inherited tests a second time
for _name in [n for n in dir(test_okf.FileThoughts) if n.startswith("test_")]:
    if _name in FilingRaces.__dict__:
        continue
    setattr(FilingRaces, _name, None)


class CheckedWrites(Sandbox):
    BUDGET = ("# Context Budget\n\n| What | Path | Loaded | Budget |\n|---|---|---|---|\n"
              "| Guide | `AGENTS.md` | vault sessions | 10 |\n\n- session start: 30\n\n## Current\n\n"
              "<!-- Generated by okf_budget.py on each daemon run. Don't edit below this line. -->\n")

    def test_budget_note_edited_meanwhile_is_kept(self):
        import okf_budget
        self.write("AI/System/Context Budget.md", self.BUDGET)
        self.write("AGENTS.md", "x" * 80)
        path = os.path.join(self.vault, "AI", "System", "Context Budget.md")
        real = okf_budget.current_section

        def edit_then_build(rep):
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.BUDGET.replace("| 10 |", "| 99 |"))
            return real(rep)
        okf_budget.current_section = edit_then_build
        self.addCleanup(setattr, okf_budget, "current_section", real)
        okf_budget.write_current(self.vault)
        text = self.read("AI/System/Context Budget.md")
        self.assertIn("| 99 |", text)
        self.assertNotIn("| Guide | 20 |", text)

    def test_card_template_edited_meanwhile_is_kept(self):
        import okf_scorecard
        rel = "Active/Tasks/Repeats/Review Growth.md"
        path = self.write(rel, "---\nrepeat: weekly on Mon\n---\nold body\n")
        real = okf_scorecard.build_body

        def edit_then_build(*a, **k):
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("---\nrepeat: weekly on Sun\n---\nold body\n")
            return real(*a, **k)
        okf_scorecard.build_body = edit_then_build
        self.addCleanup(setattr, okf_scorecard, "build_body", real)
        changed = okf_scorecard.write_card_template(self.vault, datetime.date(2026, 12, 14),
                                                    datetime.datetime(2026, 12, 14, 9, 0), self.data, [])
        self.assertFalse(changed)
        self.assertEqual(self.read(rel), "---\nrepeat: weekly on Sun\n---\nold body\n")


class AtomicWrite(unittest.TestCase):
    def test_failed_write_leaves_the_original_whole(self):
        import okf_common
        d = tempfile.mkdtemp(prefix="okf-atomic-")
        path = os.path.join(d, "note.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("original\n")
        with self.assertRaises(TypeError):                      # the write itself fails
            okf_common.write_if_unchanged(path, "original\n", 12345)
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "original\n")
        self.assertEqual(os.listdir(d), ["note.md"])            # no temp file left behind

    def test_still_refuses_when_changed(self):
        import okf_common
        d = tempfile.mkdtemp(prefix="okf-atomic-")
        path = os.path.join(d, "note.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("theirs\n")
        self.assertFalse(okf_common.write_if_unchanged(path, "mine\n", "new\n"))
        self.assertTrue(okf_common.write_if_unchanged(path, "theirs\n", "new\n"))
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "new\n")


if __name__ == "__main__":
    unittest.main()
