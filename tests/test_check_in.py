"""The weekly check-in that comes to the owner (specs/weekly-check-in.md, queue 24)."""
import datetime
import os
import unittest

import test_okf  # noqa: F401  (sets OKF_CONFIG for every test before okf_common loads)
from test_okf import Sandbox

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STARTER = os.path.join(REPO, "templates", "vault")
MONDAY = datetime.date(2026, 12, 28)
RECORD = "AI/Memory/check_ins.md"


class Base(Sandbox):
    def setUp(self):
        super().setUp()
        import okf_check_in
        import okf_memory
        self.c, self.m = okf_check_in, okf_memory

    def card(self, day, repeat="Review Growth", status="Next actions"):
        return self.write("Active/Tasks/%s (%s).md" % (repeat, day),
                          '---\nboard: Tasks\nstatus: %s\nposition: 1\nrepeat_of: "[[Active/Tasks/Repeats/%s]]"\n'
                          "repeat_date: %s\n---\nThe owner's text.\n" % (status, repeat, day))

    def now(self, today=MONDAY):
        return self.m.build_now(self.vault, today)


class NowLine(Base):
    def test_open_card_shows_one_line_with_its_date(self):
        self.card("2026-12-28")
        lines = [l for l in self.now().splitlines() if "Weekly check-in due" in l]
        self.assertEqual(len(lines), 1)
        self.assertIn("2026-12-28", lines[0])
        self.assertIn("weekly_review", lines[0])

    def test_several_open_cards_show_the_newest(self):
        self.card("2026-12-14")
        self.card("2026-12-28")
        lines = [l for l in self.now().splitlines() if "Weekly check-in due" in l]
        self.assertEqual(len(lines), 1)
        self.assertIn("2026-12-28", lines[0])

    def test_nothing_open_shows_no_line(self):
        self.assertNotIn("check-in due", self.now())             # no board at all
        self.card("2026-12-28", status="Archive")
        self.card("2026-12-21", status='"Won’t do"')
        self.card("2026-12-27", repeat="Mobility work")
        self.assertNotIn("check-in due", self.now())

    def test_an_open_quarterly_card_covers_the_week(self):
        self.card("2026-12-28")
        self.card("2026-12-28", repeat="Quarterly check-in")
        self.assertNotIn("check-in due", self.now())

    def test_offered_today_hides_it_until_tomorrow(self):
        self.card("2026-12-28")
        self.c.record(self.vault, MONDAY, "offered")
        self.assertNotIn("check-in due", self.now())
        self.assertIn("check-in due", self.now(MONDAY + datetime.timedelta(days=1)))


    def test_unreadable_files_never_stop_now_md(self):
        self.card("2026-12-28")
        for rel in ("Active/Tasks/Broken.md", RECORD):
            path = self.write(rel, "")
            with open(path, "wb") as fh:
                fh.write(b"\xff\xfe\x00bad")
        os.symlink("/nowhere/at/all", os.path.join(self.vault, "Active", "Tasks", "Dangling.md"))
        self.assertIn("Weekly check-in due (card 2026-12-28)", self.now())

    def test_link_with_extension_and_alias_counts(self):
        path = self.card("2026-12-28")
        text = self.read("Active/Tasks/Review Growth (2026-12-28).md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text.replace("Review Growth]]", "Review Growth.md|weekly]]"))
        self.assertIn("check-in due", self.now())


class Answer(Base):
    def test_answer_is_recorded_and_every_open_copy_archived_with_text_kept(self):
        self.card("2026-12-14")
        self.card("2026-12-28")
        self.card("2026-12-28", repeat="Mobility work")
        done = self.c.answer(self.vault, MONDAY, "Career", "act", "two applications\nby Friday")
        self.assertEqual(len(done), 2)
        self.assertIn("- 2026-12-28: Career: act: two applications by Friday\n", self.read(RECORD))
        for day in ("2026-12-14", "2026-12-28"):
            text = self.read("Active/Tasks/Review Growth (%s).md" % day)
            self.assertIn("status: Archive\n", text)
            self.assertIn("archived_from: Next actions\n", text)
            self.assertRegex(text, r"(?m)^archived_on: \"?2026-12-28\"?$")
            self.assertTrue(text.endswith("---\nThe owner's text.\n"))
        self.assertIn("status: Next actions", self.read("Active/Tasks/Mobility work (2026-12-28).md"))

    def test_record_note_is_created_once_and_appended_to(self):
        self.c.record(self.vault, MONDAY, "offered")
        self.c.record(self.vault, MONDAY, "Mind: let go: busy week")
        text = self.read(RECORD)
        self.assertEqual(text.count("# Check-ins"), 1)
        self.assertLess(text.index("offered"), text.index("let go"))

    def test_command_line(self):
        self.card("2026-12-28")
        r = self.run_script("okf_check_in.py", "--offered")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_script("okf_check_in.py", "--goal", "Career", "--answer", "letgo", "--note", "holidays")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Career: let go: holidays", self.read(RECORD))
        self.assertIn("status: Archive", self.read("Active/Tasks/Review Growth (2026-12-28).md"))

    def test_recording_clears_the_line_from_now_md_at_once(self):
        self.card("2026-12-28")
        path = self.write("AI/Memory/now.md", self.now())
        self.assertIn("## Check-in", self.read("AI/Memory/now.md"))
        before = self.read("AI/Memory/now.md")
        self.c.record(self.vault, MONDAY, "offered")
        after = self.read("AI/Memory/now.md")
        self.assertNotIn("heck-in", after)
        self.assertIn("## Next actions", after)
        self.assertTrue(before.startswith(after[:after.index("# Now")]))
        os.remove(path)
        self.c.record(self.vault, MONDAY, "offered")             # no now.md: nothing to clear
        self.assertFalse(os.path.exists(path))

    def test_second_offer_the_same_day_is_refused(self):
        self.card("2026-12-28")
        self.assertEqual(self.run_script("okf_check_in.py", "--offered").returncode, 0)
        r = self.run_script("okf_check_in.py", "--offered")
        self.assertEqual(r.returncode, 1)
        self.assertIn("already", r.stdout)
        self.assertEqual(self.read(RECORD).count(": offered"), 1)

    def test_retry_after_an_interrupted_answer_adds_no_second_line(self):
        self.card("2026-12-28")
        self.c.record(self.vault, MONDAY, "Mind: act: walk")
        self.assertEqual(len(self.c.answer(self.vault, MONDAY, "Mind", "act", "walk")), 1)
        self.assertEqual(self.read(RECORD).count("Mind: act: walk"), 1)

    def test_bad_or_missing_answer_writes_nothing(self):
        self.card("2026-12-28")
        for args in ((), ("--goal", "Career"), ("--goal", "Career", "--answer", "maybe"),
                     ("--goal", "  ", "--answer", "act")):
            self.assertNotEqual(self.run_script("okf_check_in.py", *args).returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.vault, RECORD)))
        self.assertIn("status: Next actions", self.read("Active/Tasks/Review Growth (2026-12-28).md"))


class Starter(unittest.TestCase):
    def read(self, rel):
        with open(os.path.join(STARTER, rel), encoding="utf-8") as fh:
            return fh.read()

    def test_only_two_repeat_cards_ship(self):
        self.assertEqual(sorted(f for f in os.listdir(os.path.join(STARTER, "Active", "Tasks", "Repeats"))
                                if f.endswith(".md")), ["Quarterly check-in.md", "Review Growth.md"])

    def test_skill_says_how_to_behave(self):
        s = self.read("AI/Skills/weekly_review.md")
        for part in ("went well", "80 words", "okf_check_in.py", "--offered", "traits", "journal", "once"):
            self.assertIn(part, s)


if __name__ == "__main__":
    unittest.main()
