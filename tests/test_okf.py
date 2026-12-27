"""Tests for the OKF scripts. Standard library only.

Run:  python3 -m unittest discover -s tests -v

Every test that runs a script points OKF_VAULT_PATH and OKF_DATA_DIR at a
throwaway sandbox and blanks the Claude token (and points the CLI at a path that
does not exist), so nothing touches the real vault, the real index, or Claude.
"""
import datetime
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cairn")
sys.path.insert(0, SCRIPTS)

# One config for every test, in-process and in subprocesses: the Cairn default layout
# plus the optional pieces switched on (a growth game, an applications table, measures).
TEST_CONFIG = {
    "board": {"name": "Tasks", "dir": "Active/Tasks"},
    "journal": {"file": "Active/Journal.md", "archives": "Wiki/2-Areas/Journal/Archives"},
    "growth": {"goals": "Wiki/2-Areas/Growth/Goals.md", "traits": "Wiki/2-Areas/Growth/Traits.md",
               "lessons": "Wiki/2-Areas/Self/Lessons.md", "game_dir": "Wiki/2-Areas/Growth/Game",
               "camp_link": "obsidian://game?screen=camp"},
    "guard": {"skip_names": ["Main Quests.md"], "own_writing": ["Active/Inbox.md"]},
    "scorecard": {
        "applications": "Wiki/2-Areas/Career/Applications/*.md",
        "measures": [
            {"goal": "Career", "label": "Applications, last 7 days", "source": "applications_week",
             "target": "applications_per_week"},
            {"goal": "Career", "label": "Sent so far", "source": "applications_total"},
            {"goal": "Career", "label": "In process", "source": "applications_active"},
            {"goal": "Build", "label": "Releases this quarter", "source": "releases",
             "target": "releases_per_quarter"},
            {"goal": "Build", "label": "Weeks with a commit", "source": "commit_weeks",
             "target": "commit_weeks_per_quarter"},
            {"goal": "Mind", "label": "Meditate days, last 7", "source": "habit", "template": "Meditate",
             "target": "meditate_days_per_week"},
            {"goal": "Mind", "label": "Journal entries, last 7 days", "source": "journal",
             "target": "journal_entries_per_week"},
            {"goal": "People", "label": "Connection", "source": "camp", "meter": "connection"},
        ],
    },
    "sync": {"config_dirs": [".obsidian", ".obsidian-windows"], "not_on_phone": ["obsidian-git"]},
    "lint": {"routes_file": "Active/Tools/routes.json"},
}
_CONFIG_DIR = tempfile.mkdtemp(prefix="okf-test-config-")
os.environ["OKF_CONFIG"] = os.path.join(_CONFIG_DIR, "okf.config.json")
with open(os.environ["OKF_CONFIG"], "w", encoding="utf-8") as _fh:
    json.dump(TEST_CONFIG, _fh)

from okf_common import extract_frontmatter, load_env, write_if_unchanged  # noqa: E402


class Sandbox(unittest.TestCase):
    """A fake vault plus a fake data dir, and an env that points the scripts at them."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="okf-test-")
        self.vault = os.path.join(self.root, "vault")
        self.data = os.path.join(self.root, "data")
        os.makedirs(os.path.join(self.vault, "Wiki"))
        os.makedirs(os.path.join(self.vault, "Active"))
        os.makedirs(self.data)
        self.env = dict(os.environ, OKF_VAULT_PATH=self.vault, OKF_DATA_DIR=self.data,
                        CLAUDE_CODE_OAUTH_TOKEN="", OKF_CLAUDE_BIN=os.path.join(self.root, "no-claude"))

    def tearDown(self):
        shutil.rmtree(self.root)

    def write(self, rel, text):
        path = os.path.join(self.vault, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def read(self, rel):
        with open(os.path.join(self.vault, rel), encoding="utf-8") as fh:
            return fh.read()

    def run_script(self, name, *args, stdin=None):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, name), *args],
                              env=self.env, input=stdin, capture_output=True, text=True, timeout=60)


class Config(unittest.TestCase):
    """okf_common.load_config: defaults, merged with whatever the user's file sets."""

    def test_missing_file_gives_defaults(self):
        import okf_common
        c = okf_common.load_config("", os.path.join(_CONFIG_DIR, "nope.json"))
        self.assertEqual(c, okf_common.DEFAULTS)
        self.assertEqual(c["growth"]["game_dir"], "")      # the game is optional, off by default

    def test_nested_keys_merge(self):
        import okf_common
        path = os.path.join(_CONFIG_DIR, "partial.json")
        with open(path, "w") as fh:
            json.dump({"board": {"name": "Todo"}, "sync": {"not_on_phone": ["x"]}}, fh)
        c = okf_common.load_config("", path)
        self.assertEqual(c["board"]["name"], "Todo")
        self.assertEqual(c["board"]["inbox_column"], okf_common.DEFAULTS["board"]["inbox_column"])
        self.assertEqual(c["sync"]["not_on_phone"], ["x"])
        self.assertEqual(c["sync"]["config_dirs"], [".obsidian"])

    def test_default_data_dir_is_outside_any_vault(self):
        import okf_common
        self.assertTrue(okf_common.default_data_dir().endswith("okf"))


class Init(unittest.TestCase):
    """init.py: copies the starter vault in without touching anything that exists."""

    def setUp(self):
        import init
        self.init = init
        self.root = tempfile.mkdtemp(prefix="okf-init-")
        self.vault = os.path.join(self.root, "vault")
        self.config = init.config_path(self.vault)

    def tearDown(self):
        shutil.rmtree(self.root)

    def run_init(self, dry_run=False):
        lines = []
        code = self.init.init(self.vault, dry_run=dry_run, out=lines.append)
        return code, "\n".join(lines)

    def test_dry_run_writes_nothing(self):
        code, text = self.run_init(dry_run=True)
        self.assertEqual(code, 0)
        self.assertIn("would create AGENTS.md", text)
        self.assertFalse(os.path.exists(self.vault))
        self.assertFalse(os.path.exists(self.config))

    def test_new_vault_gets_the_starter_notes_config_and_hooks(self):
        self.assertEqual(self.run_init()[0], 0)
        for rel in ("AGENTS.md", "AI/Memory/working_memory.md", "Active/Tasks.base",
                    "Active/Tasks/Repeats/Review Growth.md", "Wiki/2-Areas/Growth/Goals.md",
                    "Wiki/4-Archives"):
            self.assertTrue(os.path.exists(os.path.join(self.vault, rel)), rel)
        self.assertFalse(os.path.exists(os.path.join(self.vault, "Wiki", "4-Archives", ".gitkeep")))
        with open(os.path.join(self.vault, "AI", "okf.config.json")) as fh:
            config = json.load(fh)
        self.assertNotIn("vault", config)  # found from where the scripts are installed
        self.assertNotIn("_readme", config)
        with open(os.path.join(self.vault, ".claude", "settings.json")) as fh:
            hooks = json.load(fh)["hooks"]
        self.assertIn("--hook", hooks["PostToolUse"][0]["hooks"][0]["command"])

    def test_next_steps_use_the_python_that_ran_init(self):
        # Cron's own python3 may be too old or lack PyYAML, so the printed commands name this one.
        text = self.run_init()[1]
        steps = [line for line in text.splitlines() if ".py\"" in line]
        self.assertEqual(len(steps), 8)
        for line in steps:
            self.assertIn('"%s" "' % sys.executable, line)

    def test_dates_are_filled_in(self):
        code = self.init.init(self.vault, out=lambda *_: None, today=datetime.date(2027, 11, 17))
        with open(os.path.join(self.vault, "AI", "Memory", "working_memory.md")) as fh:
            self.assertIn("> verified 2027-11-17", fh.read())
        with open(os.path.join(self.vault, "Active", "Journal.md")) as fh:
            self.assertIn("## 11/17/2027", fh.read())
        reps = os.path.join(self.vault, "Active", "Tasks", "Repeats")
        for name, start in (("Review Growth", "2027-11-22"), ("Quarterly check-in", "2028-01-01")):
            with open(os.path.join(reps, name + ".md")) as fh:
                self.assertIn("repeat_start: " + start, fh.read(), name)
        for dp, dn, fn in os.walk(self.vault):
            for f in fn:
                with open(os.path.join(dp, f), encoding="utf-8") as fh:
                    self.assertNotIn("{{", fh.read(), f)

    def test_existing_files_are_never_overwritten(self):
        os.makedirs(os.path.join(self.vault, "Active"))
        with open(os.path.join(self.vault, "Active", "Journal.md"), "w") as fh:
            fh.write("mine")
        self.run_init()
        with open(os.path.join(self.vault, "Active", "Journal.md")) as fh:
            self.assertEqual(fh.read(), "mine")
        code, text = self.run_init()          # a second run adds nothing
        self.assertNotIn("created", text)

    def read_vault(self, rel):
        with open(os.path.join(self.vault, *rel.split("/")), encoding="utf-8") as fh:
            return fh.read()

    def test_filing_map_defaults_to_the_wiki_and_agents_md_names_it(self):
        self.run_init()
        self.assertIn("# Where Things Go", self.read_vault("Wiki/Where Things Go.md"))
        self.assertIn("`Wiki/Where Things Go.md`", self.read_vault("AGENTS.md"))

    def test_filing_map_goes_where_the_vault_config_says(self):
        os.makedirs(os.path.dirname(self.config))
        with open(self.config, "w", encoding="utf-8") as fh:
            json.dump({"filing_map": "AI/System/Where Things Go.md"}, fh)
        code, text = self.run_init()
        self.assertIn("created AI/System/Where Things Go.md", text)
        self.assertFalse(os.path.exists(os.path.join(self.vault, "Wiki", "Where Things Go.md")))
        agents = self.read_vault("AGENTS.md")
        self.assertIn("`AI/System/Where Things Go.md`", agents)
        self.assertNotIn("Wiki/Where Things Go.md", agents)
        os.remove(os.path.join(self.vault, "AGENTS.md"))      # the daemon's restore agrees
        self.init.restore_system_files(self.vault)
        self.assertIn("`AI/System/Where Things Go.md`", self.read_vault("AGENTS.md"))

    def test_starter_vault_matches_the_default_config(self):
        import okf_common
        d = okf_common.DEFAULTS
        for rel in (d["board"]["dir"] + ".base", d["journal"]["file"], d["growth"]["goals"],
                    d["growth"]["traits"], d["memory_dir"] + "/working_memory.md", d["filing_map"]):
            self.assertTrue(os.path.exists(os.path.join(self.init.TEMPLATE, rel)), rel)

    def test_every_starter_skill_is_registered_and_every_registered_skill_exists(self):
        skills = os.path.join(self.init.TEMPLATE, "AI", "Skills")
        files = {f[:-3] for f in os.listdir(skills)
                 if f.endswith(".md") and not f.startswith("_") and f != "skill_registry.md"}
        with open(os.path.join(skills, "skill_registry.md"), encoding="utf-8") as fh:
            registered = set(re.findall(r"^\| `([a-z_]+)` \|", fh.read(), re.M))
        self.assertEqual(files, registered)
        with open(os.path.join(self.init.TEMPLATE, "AGENTS.md"), encoding="utf-8") as fh:
            named = set(re.findall(r"skill `([a-z_]+)`", fh.read()))
        self.assertTrue(named and named <= files, named - files)

    def test_was_lines_name_the_note_they_replaced(self):
        # queue 17: a replaced fact says where the newer one came from, so the next agent
        # can check it instead of trusting whichever line it reads first
        with open(os.path.join(self.init.TEMPLATE, "AGENTS.md"), encoding="utf-8") as fh:
            self.assertIn("`was: <old> (until YYYY-MM-DD; replaced per [[<newer note>]])`", fh.read())

    def test_project_template_has_brief_and_sized_spec(self):
        project = os.path.join(os.path.dirname(self.init.TEMPLATE), "project")
        with open(os.path.join(project, "common", "docs", "brief.md"), encoding="utf-8") as fh:
            brief = fh.read()
        for heading in ("## Problem", "## Goal", "## Journeys", "## Riskiest assumption", "## Kill criteria"):
            self.assertIn(heading, brief)
        with open(os.path.join(project, "software", "specs", "_TEMPLATE.md"), encoding="utf-8") as fh:
            spec = fh.read()
        for part in ("**Serves:**", "**Door:**", "WHEN <", "THE SYSTEM SHALL"):
            self.assertIn(part, spec)


class SystemFiles(Sandbox):
    def test_daemon_restores_missing_system_files_and_keeps_existing_ones(self):
        self.write("AGENTS.md", "mine\n")
        self.run_script("okf_daemon.py")
        self.assertEqual(self.read("AGENTS.md"), "mine\n")
        self.assertIn("# Working Memory", self.read("AI/Memory/working_memory.md"))
        self.assertNotIn("{{", self.read("AI/Memory/working_memory.md"))
        self.assertFalse(os.path.exists(os.path.join(self.vault, "Active", "Journal.md")))  # user data: never


class ExtractFrontmatter(unittest.TestCase):
    def test_normal(self):
        self.assertEqual(extract_frontmatter("---\ntype: A\n---\nbody\n"), ("type: A", "body\n"))

    def test_no_frontmatter(self):
        self.assertEqual(extract_frontmatter("just text\n---\nmore"), ("", "just text\n---\nmore"))

    def test_closing_fence_at_end_of_file(self):
        # The 2026-12-07 bug: the old regex needed a newline after the closing
        # fence, so this note looked like it had no frontmatter at all.
        self.assertEqual(extract_frontmatter("---\ntype: A\ndescription: d\n---"),
                         ("type: A\ndescription: d", ""))

    def test_empty_block(self):
        self.assertEqual(extract_frontmatter("---\n---\nbody"), ("", "body"))

    def test_bom_and_trailing_spaces(self):
        self.assertEqual(extract_frontmatter("﻿---  \ntype: A\n--- \nbody"), ("type: A", "body"))

    def test_horizontal_rule_in_body_is_not_a_fence(self):
        fm, body = extract_frontmatter("---\ntype: A\n---\nintro\n---\nmore\n")
        self.assertEqual((fm, body), ("type: A", "intro\n---\nmore\n"))

    def test_dashes_inside_a_yaml_line_do_not_close(self):
        fm, body = extract_frontmatter("---\ntitle: a---b\n---\nbody")
        self.assertEqual((fm, body), ("title: a---b", "body"))

    def test_unclosed_fence_is_not_frontmatter(self):
        text = "---\ntype: A\nno closing fence\n"
        self.assertEqual(extract_frontmatter(text), ("", text))


class LoadEnv(unittest.TestCase):
    KEYS = ("OKF_T_PLAIN", "OKF_T_QUOTED", "OKF_T_EXPORT", "OKF_T_SET")

    def setUp(self):
        for k in self.KEYS:
            os.environ.pop(k, None)
        fd, self.path = tempfile.mkstemp()
        with os.fdopen(fd, "w") as fh:
            fh.write("# comment\n\nOKF_T_PLAIN=a=b\nOKF_T_QUOTED=\"q v\"\n"
                     "export OKF_T_EXPORT='e'\nOKF_T_SET=from-file\nnot a pair\n")

    def tearDown(self):
        os.remove(self.path)
        for k in self.KEYS:
            os.environ.pop(k, None)

    def test_parses_and_never_overrides(self):
        os.environ["OKF_T_SET"] = "from-env"
        load_env(self.path)
        self.assertEqual(os.environ["OKF_T_PLAIN"], "a=b")
        self.assertEqual(os.environ["OKF_T_QUOTED"], "q v")
        self.assertEqual(os.environ["OKF_T_EXPORT"], "e")
        self.assertEqual(os.environ["OKF_T_SET"], "from-env")

    def test_missing_file_is_fine(self):
        load_env(self.path + ".nope")


class AskClaude(Sandbox):
    """okf_common.ask_claude against a fake `claude` that records how it was run."""

    def setUp(self):
        super().setUp()
        import okf_common
        self.c = okf_common
        self.saved = (okf_common.CLAUDE_BIN, okf_common.DATA_DIR,
                      os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"), os.environ.get("ANTHROPIC_API_KEY"))
        self.record = os.path.join(self.root, "record.txt")
        self.fake = os.path.join(self.root, "claude")
        self.make_fake(0, "{\"page\": 1}")
        okf_common.CLAUDE_BIN, okf_common.DATA_DIR = self.fake, self.data
        os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = "test-token"
        os.environ["ANTHROPIC_API_KEY"] = "would-bill"

    def tearDown(self):
        self.c.CLAUDE_BIN, self.c.DATA_DIR = self.saved[0], self.saved[1]
        for k, v in zip(("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"), self.saved[2:]):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        super().tearDown()

    def make_fake(self, code, reply):
        with open(self.fake, "w") as fh:
            fh.write('#!/bin/sh\n{ pwd; printf "%%s\\n" "$@"; echo "KEY=$ANTHROPIC_API_KEY";'
                     ' echo "THINK=$MAX_THINKING_TOKENS";'
                     ' echo "TOKEN=$CLAUDE_CODE_OAUTH_TOKEN"; cat; } > "%s"\n'
                     'echo \'%s\'\nexit %d\n' % (self.record, reply, code))
        os.chmod(self.fake, 0o755)

    def recorded(self):
        with open(self.record, encoding="utf-8") as fh:
            return fh.read()

    def test_answer_comes_back_and_never_via_the_api_key(self):
        self.assertEqual(self.c.ask_claude("SYS", "note text é"), '{"page": 1}')
        rec = self.recorded()
        self.assertIn("KEY=\n", rec)                  # API key stripped: no per-call billing
        self.assertIn("TOKEN=test-token", rec)         # subscription token passed through
        self.assertIn("THINK=0", rec)                  # no extended thinking for one-line answers
        self.assertTrue(rec.startswith(os.path.realpath(self.data)) or rec.startswith(self.data))
        for flag in ("-p", "--system-prompt\nSYS", "--tools\n\n", "--no-session-persistence",
                     "--strict-mcp-config", "--model\nhaiku"):
            self.assertIn(flag, rec)
        self.assertIn("note text é", rec)            # note goes on stdin, UTF-8

    def test_no_token_means_no_call(self):
        os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = ""
        self.assertIsNone(self.c.ask_claude("SYS", "x"))
        self.assertFalse(os.path.exists(self.record))

    def test_cli_failure_is_none(self):
        self.make_fake(1, "Failed to authenticate")
        self.assertIsNone(self.c.ask_claude("SYS", "x"))


class WriteIfUnchanged(Sandbox):
    def test_writes_when_untouched(self):
        p = self.write("Wiki/n.md", "old")
        self.assertTrue(write_if_unchanged(p, "old", "new"))
        self.assertEqual(self.read("Wiki/n.md"), "new")

    def test_skips_when_edited_meanwhile(self):
        p = self.write("Wiki/n.md", "old")
        self.write("Wiki/n.md", "old plus the owner's edit")
        self.assertFalse(write_if_unchanged(p, "old", "new"))
        self.assertEqual(self.read("Wiki/n.md"), "old plus the owner's edit")

    def test_skips_when_deleted(self):
        p = os.path.join(self.vault, "Wiki", "gone.md")
        self.assertFalse(write_if_unchanged(p, "old", "new"))
        self.assertFalse(os.path.exists(p))


class UtcStamp(unittest.TestCase):
    def test_format_and_no_deprecated_utcnow(self):
        import okf_common
        self.assertRegex(okf_common.utc_stamp(), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z$")
        self.assertRegex(okf_common.utc_stamp(seconds=True), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        for name in os.listdir(SCRIPTS):
            if name.endswith(".py"):
                with open(os.path.join(SCRIPTS, name), encoding="utf-8") as fh:
                    self.assertNotIn("utcnow()", fh.read(), name)


class SecretScan(Sandbox):
    """secret_scan.py: blocks credential-looking text and never-commit files, never prints values."""

    def setUp(self):
        super().setUp()
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
            subprocess.run(["git", "-C", self.vault] + args, check=True, capture_output=True)

    def stage(self, rel, text):
        self.write(rel, text)
        subprocess.run(["git", "-C", self.vault, "add", "-f", rel], check=True, capture_output=True)

    def test_clean_note_passes(self):
        self.stage("Wiki/Note.md", "# Note\nnothing secret here\n")
        r = self.run_script("secret_scan.py", "--staged")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("clean", r.stdout)

    def test_key_blocked_without_printing_it(self):
        key = "AKIA" + "Q" * 16
        self.stage("Wiki/Note.md", "line one\naws = " + key + "\n")
        r = self.run_script("secret_scan.py", "--staged")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Wiki/Note.md:2: AWS key", r.stderr)
        self.assertNotIn(key, r.stdout + r.stderr)

    def test_never_commit_names_and_databases_blocked(self):
        self.stage("AI/Scripts/token.json", "{}")
        self.stage("cache/brain.db", "x")
        r = self.run_script("secret_scan.py", "--staged")
        self.assertEqual(r.returncode, 1)
        self.assertIn("AI/Scripts/token.json: must never be committed", r.stderr)
        self.assertIn("cache/brain.db: must never be committed", r.stderr)

    def test_never_commit_list_comes_from_config(self):
        cfg_path = os.path.join(self.root, "okf.config.json")
        with open(cfg_path, "w") as fh:
            json.dump({"secrets": {"never_commit": ["private.md"]}}, fh)
        self.env["OKF_CONFIG"] = cfg_path
        self.stage("AI/Memory/private.md", "hello")
        r = self.run_script("secret_scan.py", "--staged")
        self.assertEqual(r.returncode, 1)
        self.assertIn("private.md: must never be committed", r.stderr)

    def test_history_finds_a_committed_secret(self):
        self.stage("Wiki/Note.md", "client_secret = 'abcdefghijk'\n")
        subprocess.run(["git", "-C", self.vault, "commit", "-q", "-m", "x"], check=True, capture_output=True)
        r = self.run_script("secret_scan.py", "--history")
        self.assertEqual(r.returncode, 1)
        self.assertIn("password or secret assignment", r.stderr)

    def test_default_never_commit_matches_okf_common(self):
        import secret_scan
        from okf_common import DEFAULTS
        self.assertEqual(tuple(DEFAULTS["secrets"]["never_commit"]), secret_scan.NEVER_COMMIT)

    def test_install_hook_writes_once_and_keeps_an_existing_hook(self):
        r = self.run_script("secret_scan.py", "--install-hook")
        self.assertEqual(r.returncode, 0, r.stderr)
        hook = os.path.join(self.vault, ".git", "hooks", "pre-commit")
        with open(hook) as fh:
            body = fh.read()
        self.assertIn("secret_scan.py --staged", body)
        self.assertIn(os.path.join(self.data, "venv"), body)
        self.assertTrue(os.access(hook, os.X_OK))
        self.assertEqual(self.run_script("secret_scan.py", "--install-hook").returncode, 0)
        with open(hook, "w") as fh:
            fh.write("#!/bin/sh\necho mine\n")
        r = self.run_script("secret_scan.py", "--install-hook")
        self.assertNotEqual(r.returncode, 0)
        with open(hook) as fh:
            self.assertEqual(fh.read(), "#!/bin/sh\necho mine\n")


class Daemon(Sandbox):
    def db(self, sql):
        conn = sqlite3.connect(os.path.join(self.data, "okf_brain.db"))
        try:
            return conn.execute(sql).fetchall()
        finally:
            conn.close()

    def test_adopts_frontmatter_closed_at_end_of_file(self):
        text = "---\ntype: Reference\ndescription: Fence closes at EOF.\n---"
        self.write("Wiki/edge.md", text)
        r = self.run_script("okf_daemon.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.read("Wiki/edge.md"), text, "note must not be rewritten")
        self.assertEqual(self.db("SELECT type FROM files WHERE filepath='Wiki/edge.md'"),
                         [("Reference",)])

    def test_mechanical_mode_leaves_notes_alone_and_indexes_them(self):
        self.write("Wiki/plain.md", "no metadata here, findable word zebra\n")
        r = self.run_script("okf_daemon.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("mechanical mode", r.stdout)
        self.assertEqual(self.read("Wiki/plain.md"), "no metadata here, findable word zebra\n")
        self.assertEqual(self.db("SELECT filepath FROM files_fts WHERE files_fts MATCH 'zebra'"),
                         [("Wiki/plain.md",)])
        self.assertTrue(os.path.exists(os.path.join(self.vault, "AI", "System", "index.md")))
        self.assertFalse(os.path.exists(os.path.join(self.vault, "index.md")))


    def test_data_uri_stripped(self):
        blob = "iVBORw0KGgo" + "A" * 5000 + "=="
        self.write("Wiki/pic.md", "# Garden\n\nTomatoes ![](data:image/png;base64,%s) zebra\n" % blob)
        r = self.run_script("okf_daemon.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        body = self.db("SELECT body FROM files_fts WHERE filepath='Wiki/pic.md'")[0][0]
        self.assertNotIn("AAAA", body)
        self.assertIn("Tomatoes", body)
        self.assertIn("zebra", body)
        self.assertIn(blob, self.read("Wiki/pic.md"), "the note itself is never changed")

    def test_root_rules_files_never_indexed_by_daemon_or_backfill(self):
        self.write("AGENTS.md", "# Rules\nzebra rules\n")
        self.write("Wiki/AGENTS.md", "a note that happens to share the name, zebra\n")
        for script in ("okf_daemon.py", "backfill_fts.py"):
            r = self.run_script(script)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            paths = [p for (p,) in self.db("SELECT filepath FROM files")]
            self.assertNotIn("AGENTS.md", paths, script)
            self.assertIn("Wiki/AGENTS.md", paths, script)

    def test_pasted_images_left_out_of_search_index(self):
        self.write("Wiki/pics.md", "deck notes zebra ![x](data:image/png;base64,iVBORw0KGgoeaTAAAA==) end\n")
        r = self.run_script("okf_daemon.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        body = self.db("SELECT body FROM files_fts WHERE filepath='Wiki/pics.md'")[0][0]
        self.assertIn("data:[embedded]", body)
        self.assertNotIn("iVBORw0KGgo", body)
        self.assertEqual(self.db("SELECT filepath FROM files_fts WHERE files_fts MATCH 'zebra'"), [("Wiki/pics.md",)])
        self.assertIn("base64,iVBORw0KGgo", self.read("Wiki/pics.md"), "the note itself is untouched")

    def test_archived_and_repeat_cards_are_cards(self):
        self.write("Active/Tasks.base", "filters: {}\n")
        self.write("Active/Tasks/Archive/Old.md",
                   "---\nboard: Tasks\nstatus: Archive\n---\n")
        self.write("Active/Tasks/Repeats/Stopped/Pay bill.md",
                   "---\nrepeat_board: Tasks\nrepeat: monthly\n---\n")
        r = self.run_script("okf_daemon.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rows = dict(self.db("SELECT filepath, description FROM files WHERE type='Kanban Card'"))
        self.assertEqual(rows.get("Active/Tasks/Archive/Old.md"), "Tasks / Archive")
        self.assertEqual(rows.get("Active/Tasks/Repeats/Stopped/Pay bill.md"),
                         "Tasks / repeat monthly")

    def test_run_writes_now_and_health_line(self):
        self.write("Active/Tasks/Ship it.md",
                   "---\nboard: Tasks\nstatus: Projects\nposition: 1\n---\n")
        r = self.run_script("okf_daemon.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("## Projects column (1 cards)", self.read("AI/Memory/now.md"))
        log = self.read("AI/System/log.md").splitlines()
        self.assertTrue(log[2].startswith("> last_run:"), log[:4])
        self.assertTrue(log[3].startswith("> health: memory fresh · descriptions mechanical"), log[:4])
        self.run_script("okf_daemon.py")  # a second run replaces the lines, never stacks them
        self.assertEqual(sum(l.startswith("> health:") for l in self.read("AI/System/log.md").splitlines()), 1)


class MemoryTiers(Sandbox):
    """okf_memory: stale-section detection and the now.md snapshot (in-process)."""

    def setUp(self):
        super().setUp()
        import okf_memory
        self.m = okf_memory
        self.today = datetime.date(2026, 12, 7)

    def age(self, rel, day):
        """Set a note's modification time to noon on `day`."""
        ts = time.mktime(datetime.datetime.combine(day, datetime.time(12)).timetuple())
        os.utime(os.path.join(self.vault, rel), (ts, ts))

    def memory(self, text):
        self.write("AI/Memory/working_memory.md", text)
        return self.m.check_working_memory(self.vault, self.today)

    def test_parses_freshness_line(self):
        s = self.m.parse_sections("## Jobs\n> verified 2026-12-01 · review every 30 days · "
                                  "sources: [[Job Plan]], [[Career/Notes|alias]]\nbody\n")
        self.assertEqual(s, [{"title": "Jobs", "verified": datetime.date(2026, 12, 1),
                              "review_days": 30, "sources": ["Job Plan", "Career/Notes"]}])

    def test_fresh_section_is_not_flagged(self):
        self.write("Wiki/Job Plan.md", "x")
        self.age("Wiki/Job Plan.md", datetime.date(2026, 11, 30))
        self.assertEqual(self.memory("## Jobs\n> verified 2026-12-01 · review every 30 days"
                                     " · sources: [[Job Plan]]\n"), [])

    def test_source_edited_after_verify_is_stale(self):
        self.write("Wiki/Job Plan.md", "x")
        self.age("Wiki/Job Plan.md", datetime.date(2026, 12, 5))
        stale = self.memory("## Jobs\n> verified 2026-12-01 · sources: [[Job Plan]]\n")
        self.assertEqual(stale, [("Jobs", ["[[Job Plan]] changed 2026-12-05"])])

    def test_review_due_missing_source_and_no_line(self):
        stale = dict(self.memory("## Old\n> verified 2026-10-01 · review every 30 days\n"
                                 "## Gone\n> verified 2026-12-06 · sources: [[Nope]]\n"
                                 "## Bare\nno line here\n"))
        self.assertEqual(stale, {"Old": ["review due"], "Gone": ["missing source [[Nope]]"],
                                 "Bare": ["no verified line"]})

    def test_source_by_vault_path(self):
        self.write("Wiki/A/Plan.md", "x")
        self.age("Wiki/A/Plan.md", datetime.date(2026, 12, 2))
        self.assertEqual(self.memory("## P\n> verified 2026-12-03 · sources: [[Wiki/A/Plan]]\n"), [])

    def card(self, name, status, position, extra=""):
        self.write("Active/Tasks/%s.md" % name,
                   "---\nboard: Tasks\nstatus: %s\nposition: %s\n%s---\n"
                   % (status, position, extra))

    def test_now_lists_columns_camp_and_journal(self):
        self.card("Build game", "Projects", 1, "repo: ~/Code/none\n")
        self.card("Second", "Next actions", 2)
        self.card("First", "Next actions", 1)
        self.card("Old", '"Won’t do"', 1)
        self.write("Active/Journal.md", "## 12/03/2026\nx\n## 12/05/2026\ny\n")
        self.write("Wiki/2-Areas/Growth/Game/Camps/2026-11-30.md",
                   "---\nweek: 2026-11-30\nsafety: 2\nbottleneck: safety\nrefill: Rest\n"
                   "red:\n  - safety:private note\n---\n")
        now = self.m.build_now(self.vault, self.today, stale=[])
        self.assertIn("- Build game · repo `~/Code/none`", now)
        self.assertLess(now.index("- First"), now.index("- Second"))
        self.assertIn("## Next actions (2 tasks", now)
        self.assertNotIn("Old", now)
        self.assertIn("Last journal entry: 2026-12-05 (2 days ago)", now)
        self.assertIn("week of 2026-11-30; bottleneck safety; refill: Rest", now)
        self.assertNotIn("private note", now)

    def test_card_labels_both_yaml_forms(self):
        self.assertEqual(self.m.card_labels("labels:\n  - Thought\n  - Work\nx: 1"), ["Thought", "Work"])
        self.assertEqual(self.m.card_labels("labels: [Thought, 'Growth: win']"), ["Thought", "Growth: win"])
        self.assertEqual(self.m.card_labels("status: x"), [])

    def test_thought_cards_counted_not_listed_as_tasks(self):
        self.card("Do taxes", "Next actions", 1)
        self.card("Hip hinge not squat", "Next actions", 2, "labels:\n  - Proposed\n")
        now = self.m.build_now(self.vault, self.today, stale=[])
        self.assertIn("## Next actions (1 tasks", now)
        self.assertNotIn("- Hip hinge", now)
        self.assertIn("Plus 1 thought cards in the filing flow", now)

    def test_now_stays_under_cap_and_keeps_memory_health(self):
        for i in range(60):
            self.card("Project idea number %d with a long descriptive title that rambles on" % i,
                      "Projects", i)
            self.card("Next thing %d with another long and wordy title for the card" % i,
                      "Next actions", i)
        stale = [("Jobs", ["review due"])]
        now = self.m.build_now(self.vault, self.today, stale=stale)
        body = now.split("# Now", 1)[1]
        self.assertLessEqual(len(body), self.m.NOW_CHAR_CAP + 120)
        self.assertIn("STALE Jobs: review due", now)

    def test_coming_up_lists_soon_items_and_flags_past(self):
        self.write("AI/Memory/working_memory.md",
                   "## Coming up\n> verified 2026-12-07 · review every 7 days\n"
                   "- 2026-12-10: Recruiter call\n- 2026-12-08 Design interview\n"
                   "- 2026-12-01: old thing\n- 2027-03-01: far off\n- someday: undated\n"
                   "## Other\n- 2026-12-09: not in the section\n")
        soon, past = self.m.upcoming(self.vault, self.today)
        self.assertEqual(soon, [(datetime.date(2026, 12, 8), "Design interview"),
                                (datetime.date(2026, 12, 10), "Recruiter call")])
        self.assertEqual(past, 1)
        now = self.m.build_now(self.vault, self.today, stale=[])
        self.assertIn("- 2026-12-08 Tue: Design interview", now)
        self.assertLess(now.index("Design interview"), now.index("Recruiter call"))
        self.assertIn("1 past item(s)", now)
        self.assertNotIn("far off", now)
        self.assertNotIn("not in the section", now)

    def test_no_coming_up_section_adds_nothing(self):
        self.write("AI/Memory/working_memory.md", "## Jobs\n> verified 2026-12-07\n- 2026-12-08: x\n")
        self.assertNotIn("## Coming up", self.m.build_now(self.vault, self.today, stale=[]))

    def test_practices_lists_only_active_items(self):
        self.write("Wiki/2-Areas/Growth/Traits.md",
                   "---\ntype: Reference\n---\n# Practices\n### Not in a section\n"
                   "## Active\n### Meditate\n- **What:** practice; daily card\n- **Why:** calm\n"
                   "### No what line\n- **Why:** x\n"
                   "## Growing\n### Fairness\n- **What:** theme\n")
        self.assertEqual(self.m.practices(self.vault),
                         [("Meditate", "practice; daily card"), ("No what line", "")])
        now = self.m.build_now(self.vault, self.today, stale=[])
        self.assertIn("## Traits", now)
        self.assertIn("- Meditate: practice; daily card", now)
        self.assertIn("- No what line\n", now)
        self.assertNotIn("Fairness", now)

    def test_no_practices_note_adds_nothing(self):
        self.assertEqual(self.m.practices(self.vault), [])
        self.assertNotIn("## Traits", self.m.build_now(self.vault, self.today, stale=[]))

    def test_health_line(self):
        self.assertEqual(self.m.health_line([("Jobs", ["x"])], "claude subscription"),
                         "> health: memory 1 stale (Jobs) · descriptions claude subscription"
                         " · snapshot AI/Memory/now.md")


class NowProjects(MemoryTiers):
    """Pointer notes in Wiki/1-Projects feed now.md's Projects section (specs/project-factory.md)."""

    def project(self, name, status="active", kind="software", nxt="fill in the strategy", repo="", log=""):
        self.write("Wiki/1-Projects/%s/%s.md" % (name, name),
                   "---\ntype: Project\nkind: %s\nstatus: %s\nnext: %s\nrepo: %s\n---\n# %s\n\n"
                   "## Status log\n\n%s" % (kind, status, nxt, repo, name, log))

    def repo_with_commit(self, day):
        repo = os.path.join(self.root, "r-" + day)
        os.makedirs(repo, exist_ok=True)
        env = dict(os.environ, GIT_AUTHOR_DATE=day + "T12:00:00", GIT_COMMITTER_DATE=day + "T12:00:00",
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e")
        for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"]):
            subprocess.run(["git", "-C", repo] + args, check=True, env=env, capture_output=True)
        return repo

    def test_active_projects_listed_others_left_out(self):
        repo = self.repo_with_commit("2026-12-05")
        self.project("Tide Game", repo=repo, nxt="playable demo of one wave")
        self.project("Pitch", kind="work", nxt="draft the market section")
        self.project("Old", status="paused")
        self.project("Shipped", status="done")
        now = self.m.build_now(self.vault, self.today, stale=[])
        section = now.split("## Projects", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Tide Game (software) · last commit 2026-12-05 · next: playable demo of one wave", section)
        self.assertIn("Pitch (work) · next: draft the market section", section)
        self.assertNotIn("Old", section)
        self.assertNotIn("Shipped", section)

    def test_missing_repo_said_not_fatal(self):
        self.project("Lost", repo=os.path.join(self.root, "gone"))
        now = self.m.build_now(self.vault, self.today, stale=[])
        self.assertIn("Lost (software) · repo missing", now)

    def test_no_pointer_projects_no_section(self):
        self.assertNotIn("## Projects (", self.m.build_now(self.vault, self.today, stale=[]))

    def test_stale_after_14_days_without_commit_or_log(self):
        old = self.repo_with_commit("2026-11-01")
        self.project("Quiet", repo=old)
        self.project("Logged", repo=old, log="- 2026-12-01: decided to pivot\n")
        self.project("Fresh", repo=self.repo_with_commit("2026-12-06"))
        stale = {p["name"] for p in self.m.stale_projects(self.vault, self.today)}
        self.assertEqual(stale, {"Quiet"})


class ProjectStale(Sandbox):
    def test_weekly_scorecard_asks_keep_change_or_kill(self):
        import okf_scorecard
        self.write("Wiki/1-Projects/Quiet/Quiet.md",
                   "---\ntype: Project\nkind: work\nstatus: active\nnext: x\n---\n## Status log\n\n"
                   "- 2026-11-01: started\n")
        body = okf_scorecard.build_body(self.vault, datetime.date(2026, 12, 7), repo_list=[], measures=[])
        self.assertIn("**Projects**", body)
        self.assertIn("Quiet: no commit or status-log entry for 36 days. Keep, change or kill?", body)
        self.write("Wiki/1-Projects/Quiet/Quiet.md",
                   "---\ntype: Project\nkind: work\nstatus: active\nnext: x\n---\n## Status log\n\n"
                   "- 2026-12-01: drafted\n")
        self.assertNotIn("**Projects**", okf_scorecard.build_body(self.vault, datetime.date(2026, 12, 7),
                                                                  repo_list=[], measures=[]))


class Scorecard(Sandbox):
    """okf_scorecard: the Review Growth card's weekly numbers (in-process)."""

    GOALS = "Wiki/2-Areas/Growth/Goals.md"
    TEMPLATE = "Active/Tasks/Repeats/Review Growth.md"

    def setUp(self):
        super().setUp()
        import okf_scorecard
        self.s = okf_scorecard
        self.today = datetime.date(2026, 12, 13)
        self.write(self.GOALS, "# 2027 Goals\n## Targets\n- applications_per_week: 5\n"
                   "- meditate_days_per_week: 4\n- not a target\n## Other\n- releases_per_quarter: 9\n")
        self.write("Wiki/2-Areas/Career/Applications/Applications 2026.md",
                   "| Company | Role | Batch | Status | Notes |\n|---|---|---|---|---|\n"
                   "| A | x | 1 | Applied 2026-12-01 | |\n| B | x | 1 | **Interviewing:** call | |\n"
                   "| C | x | 1 | To apply | |\n| D | x | 1 | Optional | |\n| E | x | 1 | Rejected 12-02 | |\n\n"
                   "| Company | Role | Status | Cover letter |\n|---|---|---|---|\n"
                   "| F | y | Applied | [[Applied Letter]] |\n| G | y | Skipped | [[Rejected Letter]] |\n")

    def card(self, name, status, archived_on, link="[[Active/Tasks/Repeats/Meditate]]"):
        self.write("Active/Tasks/Archive/%s.md" % name,
                   "---\nboard: Tasks\nstatus: %s\nrepeat_of: \"%s\"\narchived_on: %s\n---\n"
                   % (status, link, archived_on))

    def test_main_quests_note_for_a_growth_game(self):
        quests = "Wiki/2-Areas/Growth/Game/Main Quests.md"
        # no game folder yet: a vault without the game gets no note
        self.assertFalse(self.s.write_quests_note(self.vault, self.today, data_dir=self.data, repo_list=[]))
        self.write("Wiki/2-Areas/Growth/Game/Camps/2026-12-07.md", "---\nweek: 2026-12-07\n---\n")
        with open(os.path.join(self.vault, self.GOALS), "a") as f:
            f.write("## Goals\n### 1. Career: a job that fits\n### 2. Mind: steadier\n### Not a goal\n")
        self.assertEqual(self.s.goals(self.vault), [("Career", "a job that fits"), ("Mind", "steadier")])
        now = datetime.datetime(2026, 12, 13, 9, 0)
        self.assertTrue(self.s.write_quests_note(self.vault, self.today, now, self.data, []))
        from okf_common import extract_frontmatter
        with open(os.path.join(self.vault, quests)) as f:
            text = f.read()
        self.assertIn('label: "Applications, last 7 days"', text)
        self.assertIn("value: null", text)            # no week-old snapshot yet: no data, not zero
        self.assertIn('label: "Sent so far"\n    value: 4', text)
        self.assertIn('label: "Meditate days, last 7"\n    value: 0\n    target: 4\n    status: "behind"', text)
        self.assertTrue(extract_frontmatter(text)[0])
        # a rerun with only a new time stamp leaves the note alone
        later = datetime.datetime(2026, 12, 13, 15, 0)
        self.assertFalse(self.s.write_quests_note(self.vault, self.today, later, self.data, []))

    def test_targets_come_only_from_the_targets_section(self):
        self.assertEqual(self.s.targets(self.vault),
                         {"applications_per_week": 5.0, "meditate_days_per_week": 4.0})

    def test_applications_use_each_tables_status_column(self):
        self.assertEqual(self.s.applications(self.vault), (4, 1))

    def test_applications_last_week_needs_a_week_old_snapshot(self):
        self.assertIsNone(self.s.applications_last_week(10, self.today - datetime.timedelta(days=8), self.data))
        self.assertIsNone(self.s.applications_last_week(12, self.today - datetime.timedelta(days=3), self.data))
        self.assertEqual(self.s.applications_last_week(15, self.today, self.data), 5)

    def test_meditate_counts_archived_copies_in_the_last_7_days(self):
        self.card("Meditate (2026-12-13)", "Archive", "2026-12-13")
        self.card("Meditate (2026-12-12)", "Archive", "2026-12-12")
        self.card("Meditate (2026-12-12) dup", "Archive", "2026-12-12")
        self.card("Meditate (2026-12-01)", "Archive", "2026-12-01")
        self.card("Meditate open", "Next actions", "")
        self.card("Other repeat", "Archive", "2026-12-13", link="[[Active/Tasks/Repeats/Mobility work]]")
        self.assertEqual(self.s.habit_days(self.vault, self.today, "Meditate"), 2)

    def test_journal_entries_in_the_last_7_days(self):
        self.write("Active/Journal.md", "## 12/13/2026\nx\n## 12/07/2026\ny\n## 12/06/2026\nz\n")
        self.assertEqual(self.s.journal_entries(self.vault, self.today), 2)

    def test_builds_count_tags_and_commit_weeks_this_quarter(self):
        repo = os.path.join(self.root, "repo")
        os.makedirs(repo)
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")
        def git(*args, date=None):
            e = dict(env, GIT_AUTHOR_DATE=date or "", GIT_COMMITTER_DATE=date or "") if date else env
            subprocess.run(["git", "-C", repo] + list(args), env=e, check=True, capture_output=True)
        git("init", "-q")
        git("commit", "-q", "--allow-empty", "-m", "old", date="2026-09-01T12:00:00")
        git("commit", "-q", "--allow-empty", "-m", "a", date="2026-12-01T12:00:00")
        git("commit", "-q", "--allow-empty", "-m", "b", date="2026-12-02T12:00:00")
        git("tag", "-a", "1.0", "-m", "1.0", date="2026-12-02T12:00:00")
        git("commit", "-q", "--allow-empty", "-m", "c", date="2026-12-10T12:00:00")
        self.assertEqual(self.s.builds(self.today, [repo]), (1, 2))
        # git before 2.25 (macOS's own, which cron finds first) prints "%cs" unexpanded
        old = os.path.join(self.root, "oldgit")
        os.makedirs(old)
        with open(os.path.join(old, "git"), "w") as fh:
            fh.write('#!/bin/sh\ncase "$*" in *%%cs*) echo "%%cs"; exit 0;; esac\nexec "%s" "$@"\n' % shutil.which("git"))
        os.chmod(os.path.join(old, "git"), 0o755)
        import okf_memory
        real_log = okf_memory.last_commit(repo)
        with unittest.mock.patch.dict(os.environ, {"PATH": old + os.pathsep + os.environ["PATH"]}):
            self.assertEqual(self.s.builds(self.today, [repo]), (1, 2))
            self.assertEqual(okf_memory.last_commit(repo), real_log)
            self.assertRegex(real_log, r"^\d{4}-\d\d-\d\d ")

    def test_card_template_body_is_rewritten_and_frontmatter_kept(self):
        fm = "---\nrepeat_board: Tasks\nrepeat: weekly on Mon\n---\n"
        self.write(self.TEMPLATE, fm + "old body\n")
        self.write("Wiki/2-Areas/Growth/Traits.md",
                   "## Active\n### Meditate\n- **What:** practice\n")
        now = datetime.datetime(2026, 12, 13, 18, 0)
        self.assertTrue(self.s.write_card_template(self.vault, self.today, now, self.data, []))
        text = self.read(self.TEMPLATE)
        self.assertTrue(text.startswith(fm))
        self.assertIn("Sent so far 4 · In process 1", text)
        self.assertIn("Meditate days, last 7 0 of 4 (behind)", text)
        self.assertIn("Connection: no data yet", text)
        self.assertIn("- Meditate: practice", text)
        self.assertIn("[open the camp](obsidian://game?screen=camp)", text)
        later = datetime.datetime(2026, 12, 13, 23, 0)
        self.assertFalse(self.s.write_card_template(self.vault, self.today, later, self.data, []))

    def test_game_name_appears_in_the_card_and_quests(self):
        import okf_memory
        saved = okf_memory.GAME
        okf_memory.GAME = "Quest Log"
        try:
            body = self.s.build_body(self.vault, self.today, None, self.data, [])
            quests = self.s.quests_text(self.vault, self.today, None, self.data, [])
        finally:
            okf_memory.GAME = saved
        self.assertIn("Make this week's Quest Log camp", body)
        self.assertIn("type: Quest Log Main Quests", quests)

    def test_card_without_a_game_asks_for_a_journal_line(self):
        saved = self.s.GAME_DIR
        self.s.GAME_DIR = ""
        try:
            body = self.s.build_body(self.vault, self.today, None, self.data, [])
        finally:
            self.s.GAME_DIR = saved
        self.assertNotIn("open the camp", body)
        self.assertIn("Write a line about it in the journal", body)

    def test_configured_measures_drive_the_card(self):
        only = [{"goal": "Mind", "label": "Journal", "source": "journal", "target": "journal_per_week"}]
        self.write("Active/Journal.md", "## 12/13/2026\nx\n")
        body = self.s.build_body(self.vault, self.today, None, self.data, [], measures=only)
        self.assertIn("- **Mind:** Journal 1", body)
        self.assertNotIn("Sent so far", body)

    def test_missing_template_is_left_missing(self):
        self.assertFalse(self.s.write_card_template(self.vault, self.today, None, self.data, []))
        self.assertFalse(os.path.exists(os.path.join(self.vault, self.TEMPLATE)))


class Guard(Sandbox):
    """vault_guard.py compares notes to a baseline copy in OKF_DATA_DIR."""

    def setUp(self):
        super().setUp()
        self.write("Wiki/a.md", "- one\n- two\n")
        self.write("Wiki/b.md", "- three\n- four\n")
        base = os.path.join(self.data, "vault-guard", "baseline", "Wiki")
        os.makedirs(base)
        for n in ("a.md", "b.md"):
            shutil.copy2(os.path.join(self.vault, "Wiki", n), base)

    def test_clean_vault_passes(self):
        r = self.run_script("vault_guard.py")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("ALL CHECKS PASSED", r.stdout)

    def test_multiple_targets_are_all_checked(self):
        # Before 2026-12-07 --target took one file. A Bash command that broke
        # two notes would have had the second absorbed as the owner's edit.
        self.write("Wiki/a.md", "- one\n- CHANGED\n")
        self.write("Wiki/b.md", "- three\n- CHANGED\n")
        r = self.run_script("vault_guard.py", "--target", "Wiki/a.md", "Wiki/b.md")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("CONTENT CHANGED: Wiki/a.md", r.stdout)
        self.assertIn("CONTENT CHANGED: Wiki/b.md", r.stdout)

    def test_non_target_drift_is_absorbed(self):
        self.write("Wiki/b.md", "- three\n- edited in Obsidian\n")
        r = self.run_script("vault_guard.py", "--target", "Wiki/a.md")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("edited outside Claude", r.stdout)


class GuardAcceptScope(Guard):
    """--accept ignores files the scan never visits (vault root, AI/)."""

    def test_root_and_ai_files_are_not_baselined(self):
        self.write("AGENTS.md", "x")
        self.write("AI/Memory/now.md", "x")
        for rel in ("AGENTS.md", "AI/Memory/now.md"):
            out = self.run_script("vault_guard.py", "--accept", rel).stdout
            self.assertIn("not watched", out)
        self.assertFalse(os.path.exists(os.path.join(self.data, "vault-guard", "baseline", "AGENTS.md")))

    def test_card_folder_subfolders_are_skipped(self):
        """Repeat templates and archived cards change on their own (daemon, plugin)."""
        self.write("Active/Board.base", "views: []\n")
        self.write("Active/Board/card.md", "x")
        self.write("Active/Board/Repeats/Review.md", "a new template\n")
        self.write("Active/Board/Archive/old.md", "x")
        r = self.run_script("vault_guard.py")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_accepting_a_deleted_note_drops_its_baseline(self):
        """A note moved on purpose (one folder to another, 2026-12-11) used to crash --accept."""
        base = os.path.join(self.data, "vault-guard", "baseline", "Wiki", "b.md")
        self.assertTrue(os.path.exists(base))
        os.remove(os.path.join(self.vault, "Wiki", "b.md"))
        r = self.run_script("vault_guard.py", "--accept", "Wiki/b.md")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("baseline dropped", r.stdout)
        self.assertFalse(os.path.exists(base))
        self.assertEqual(self.run_script("vault_guard.py").returncode, 0)


class GuardInit(Sandbox):
    def test_init_takes_the_first_baseline(self):
        self.write("Wiki/a.md", "- one\n")
        self.assertIn("No baseline yet", self.run_script("vault_guard.py").stdout)
        r = self.run_script("vault_guard.py", "--init")
        self.assertIn("1 note(s) added", r.stdout)
        self.assertEqual(self.run_script("vault_guard.py").returncode, 0)
        self.write("Wiki/a.md", "- changed\n")
        self.assertNotEqual(self.run_script("vault_guard.py").returncode, 0)


class Hook(Guard):
    def hook(self, payload):
        return self.run_script("vault_guard.py", "--hook", stdin=json.dumps(payload))

    def bash_call(self, mutate, use_id="toolu_test1"):
        pre = self.hook({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_use_id": use_id})
        self.assertEqual(pre.returncode, 0, pre.stderr)
        mutate()
        return self.hook({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_use_id": use_id})

    def test_bash_edit_that_damages_a_note_is_caught(self):
        post = self.bash_call(lambda: self.write("Wiki/b.md", "- three\n"))
        self.assertEqual(post.returncode, 2, post.stdout + post.stderr)
        self.assertIn("CONTENT CHANGED: Wiki/b.md", json.loads(post.stdout)["systemMessage"])

    def test_bash_that_touches_no_notes_is_silent(self):
        post = self.bash_call(lambda: None)
        self.assertEqual((post.returncode, post.stdout), (0, ""))

    def test_edit_tool_on_a_note_is_checked(self):
        self.write("Wiki/a.md", "- one\n")
        r = self.hook({"hook_event_name": "PostToolUse", "tool_name": "Edit",
                       "tool_input": {"file_path": os.path.join(self.vault, "Wiki", "a.md")}})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_edit_outside_the_vault_is_ignored(self):
        r = self.hook({"hook_event_name": "PostToolUse", "tool_name": "Write",
                       "tool_input": {"file_path": "/tmp/elsewhere.md"}})
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_stamp_is_removed_after_the_command(self):
        self.bash_call(lambda: None, use_id="toolu_cleanup")
        stamps = os.path.join(self.data, "vault-guard", "bash-stamps")
        self.assertEqual(os.listdir(stamps), [])



class FileThoughts(Sandbox):
    """okf_file_thoughts: Thought -> Proposed (AI picks a page), Approve -> filed."""

    PAGE = "Wiki/3-Resources/Sports/Basketball.md"

    def setUp(self):
        super().setUp()
        import okf_file_thoughts
        self.f = okf_file_thoughts
        self.today = datetime.date(2026, 12, 8)
        self.write(self.PAGE, "---\ntype: Reference\n---\n# Basketball\n\n## Shooting\n\n"
                              "- elbow at the brow\n\n## Defense\n\n- stay low\n")
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("CREATE VIRTUAL TABLE files_fts USING fts5(filepath UNINDEXED, title, body)")
        self.conn.execute("CREATE TABLE files (filepath TEXT PRIMARY KEY, description TEXT)")
        self.conn.execute("INSERT INTO files_fts VALUES (?, 'Basketball', 'shooting jumpshot hinge')",
                          (self.PAGE,))
        self.conn.execute("INSERT INTO files VALUES (?, 'Basketball practice notes')", (self.PAGE,))
        self.calls = []

    def card(self, name, labels, extra=""):
        block = "".join("  - %s\n" % l for l in labels)
        return self.write("Active/Tasks/%s.md" % name,
                          "---\nboard: Tasks\nstatus: Next actions\nlabels:\n%s%s---\n"
                          % (block, extra))

    def ai(self, answer):
        def fake(prompt):
            self.calls.append(prompt)
            return answer
        return fake

    def test_thought_gets_proposal_and_label_swap(self):
        self.card("Jumpshot hinge at the hips", ["Thought", "Work"])
        self.f.run(self.vault, self.conn, self.ai('{"page": 1, "heading": "Shooting", "why": "x"}'),
                   self.today)
        text = self.read("Active/Tasks/Jumpshot hinge at the hips.md")
        self.assertIn('file_to: "[[Wiki/3-Resources/Sports/Basketball|Basketball]] › Shooting"', text)
        self.assertIn("labels:\n  - Work\n  - Proposed\n", text)
        self.assertIn("1. Wiki/3-Resources/Sports/Basketball.md", self.calls[0])

    def test_ai_down_leaves_card_for_next_run(self):
        self.card("Jumpshot hinge", ["Thought"])
        report = self.f.run(self.vault, self.conn, self.ai(None), self.today)
        self.assertIn("AI unavailable", report[0])
        self.assertIn("  - Thought\n", self.read("Active/Tasks/Jumpshot hinge.md"))

    def test_invented_heading_becomes_no_match(self):
        self.card("Jumpshot hinge", ["Thought"])
        self.f.run(self.vault, self.conn, self.ai('{"page": 1, "heading": "Made up"}'), self.today)
        self.assertIn("no good match", self.read("Active/Tasks/Jumpshot hinge.md"))

    def test_approve_files_verbatim_and_archives(self):
        self.card("load up instead of standing straight up", ["Approve"],
                  'file_to: "[[Wiki/3-Resources/Sports/Basketball|Basketball]] › Shooting"\n')
        report = self.f.run(self.vault, self.conn, self.ai(None), self.today)
        self.assertTrue(report[0].startswith("filed"), report)
        self.assertEqual(self.read(self.PAGE),
                         "---\ntype: Reference\n---\n# Basketball\n\n## Shooting\n\n"
                         "- elbow at the brow\n- load up instead of standing straight up\n\n"
                         "## Defense\n\n- stay low\n")
        card = self.read("Active/Tasks/load up instead of standing straight up.md")
        self.assertIn("status: Archive", card)
        self.assertNotIn("Approve", card)
        self.assertEqual(self.calls, [])

    def test_approve_with_missing_heading_changes_nothing(self):
        self.card("x thought", ["Approve"], 'file_to: "[[Wiki/3-Resources/Sports/Basketball]] › Nope"\n')
        before = self.read(self.PAGE)
        report = self.f.run(self.vault, self.conn, self.ai(None), self.today)
        self.assertIn("skip", report[0])
        self.assertEqual(self.read(self.PAGE), before)
        self.assertIn("status: Next actions", self.read("Active/Tasks/x thought.md"))

    def test_page_outside_wiki_is_refused(self):
        self.write("AI/Memory/profile_light.md", "## A\n")
        self.card("y thought", ["Approve"], 'file_to: "[[AI/Memory/profile_light]] › A"\n')
        report = self.f.run(self.vault, self.conn, self.ai(None), self.today)
        self.assertIn("page not found", report[0])
        self.assertEqual(self.read("AI/Memory/profile_light.md"), "## A\n")

    def test_wiki_kanban_cards_are_never_targets(self):
        card = "Wiki/2-Areas/Stories Kanban/Space Jam.md"
        self.write("Wiki/2-Areas/Stories Kanban.base", "views: []\n")
        self.write(card, "---\nboard: Stories Kanban\nstatus: Seen\n---\n## Notes\n")
        self.conn.execute("INSERT INTO files_fts VALUES (?, 'Space Jam', 'shooting jumpshot hinge')", (card,))
        paths = [c["path"] for c in self.f.candidates(self.vault, self.conn, "jumpshot hinge shooting")]
        self.assertEqual(paths, [self.PAGE])
        self.card("z thought", ["Approve"], 'file_to: "[[%s]] › Notes"\n' % card[:-3])
        report = self.f.run(self.vault, self.conn, self.ai(None), self.today)
        self.assertIn("REFUSED (target is a Kanban card", report[0])
        self.assertEqual(self.read(card), "---\nboard: Stories Kanban\nstatus: Seen\n---\n## Notes\n")

    def test_insert_into_empty_section_and_end_of_page(self):
        self.assertEqual(self.f.insert_entry("## A\n## B\n- b", "A", ["- new"]),
                         "## A\n\n- new\n## B\n- b")
        self.assertEqual(self.f.insert_entry("# T\n- a\n\n", "", ["- new"]), "# T\n- a\n- new\n\n")


class SyncTidy(Sandbox):
    """okf_sync_tidy: settings conflict copies moved aside, notes only reported."""

    def setUp(self):
        super().setUp()
        import okf_sync_tidy
        self.s = okf_sync_tidy
        self.now = datetime.datetime(2026, 12, 8, 23, 0)
        self.write(".obsidian/workspace.json", "{}")
        self.write(".obsidian/workspace 7.json", "{}")
        self.write(".obsidian/plugins/kanban-card-actions/data.json", "{}")
        self.write(".obsidian/plugins/kanban-card-actions/data 2.json", "{}")
        self.write(".obsidian-windows/app.json", "{}")
        self.write(".obsidian-windows/app 3.json", "{}")
        self.write(".obsidian/hotkeys 2.json", "{}")          # no twin: left alone
        self.write("Wiki/Halo.md", "first game")
        self.write("Wiki/Halo 2.md", "second game")          # real title: different bytes
        self.write("Wiki/Notes.md", "same text")
        self.write("Wiki/Notes 2.md", "same text")           # identical: reported, not moved

    def exists(self, rel):
        return os.path.exists(os.path.join(self.vault, rel))

    def test_moves_settings_copies_and_only_reports_notes(self):
        status, found = self.s.run(self.vault, self.data, self.now)
        self.assertEqual(len(found), 3)
        for rel in (".obsidian/workspace 7.json", ".obsidian/plugins/kanban-card-actions/data 2.json",
                    ".obsidian-windows/app 3.json"):
            self.assertFalse(self.exists(rel), rel)
            self.assertTrue(os.path.exists(os.path.join(
                self.data, "obsidian-conflicts", "2026-12-08", rel)), rel)
        for rel in (".obsidian/workspace.json", ".obsidian/hotkeys 2.json", "Wiki/Halo 2.md",
                    "Wiki/Notes 2.md"):
            self.assertTrue(self.exists(rel), rel)
        self.assertEqual(status["identical_twins"], ["Wiki/Notes 2.md"])
        self.assertEqual(status["warnings"], [])
        with open(os.path.join(self.data, "sync_status.json")) as fh:
            self.assertEqual(json.load(fh)["conflicts_24h"], 3)

    def test_never_overwrites_an_earlier_copy(self):
        self.s.run(self.vault, self.data, self.now)
        self.write(".obsidian/workspace 7.json", "{\"again\": 1}")
        self.s.run(self.vault, self.data, self.now)
        kept = os.path.join(self.data, "obsidian-conflicts", "2026-12-08", ".obsidian")
        self.assertEqual(sorted(n for n in os.listdir(kept) if n.startswith("workspace")),
                         ["workspace 7.1.json", "workspace 7.json"])

    def test_windows_only_plugin_in_shared_list_warns(self):
        self.write(".obsidian/community-plugins.json", '["obsidian-git", "my-game"]')
        status, _ = self.s.run(self.vault, self.data, self.now)
        self.assertTrue(any("obsidian-git" in w for w in status["warnings"]))
        self.write(".obsidian/community-plugins.json", '["my-game"]')
        status, _ = self.s.run(self.vault, self.data, self.now)
        self.assertEqual(status["warnings"], [])

    def test_name_too_long_for_windows_warns_and_is_left_alone(self):
        name = "Active/Tasks/" + "Basketball · balance " * 8 + ".md"   # ~190 chars
        self.write(name, "---\nstatus: Next actions\n---\n")
        self.write("Active/Tasks/Short card.md", "x")
        status, _ = self.s.run(self.vault, self.data, self.now)
        self.assertEqual(status["long_paths"], [name])
        self.assertTrue(any("too long for iCloud on Windows" in w for w in status["warnings"]))
        self.assertTrue(self.exists(name))

    def test_dry_run_moves_nothing(self):
        status, found = self.s.run(self.vault, self.data, self.now, dry_run=True)
        self.assertEqual(len(found), 3)
        self.assertTrue(self.exists(".obsidian/workspace 7.json"))
        self.assertFalse(os.path.exists(os.path.join(self.data, "sync_status.json")))

    def test_many_conflicts_in_a_day_warn(self):
        for i in range(10, 10 + self.s.WARN_PER_DAY):
            self.write(".obsidian/workspace %d.json" % i, "{}")
        status, _ = self.s.run(self.vault, self.data, self.now)
        self.assertEqual(len(status["warnings"]), 1)
        self.assertIn("`.obsidian/workspace.json` (%d)" % (self.s.WARN_PER_DAY + 1), status["warnings"][0])
        self.assertIn("Override config folder", status["warnings"][0])   # the shared folder: advise it
        # a day later the burst no longer counts
        status, _ = self.s.run(self.vault, self.data, self.now + datetime.timedelta(hours=25))
        self.assertEqual(status["warnings"], [])

    def test_layout_copies_in_a_one_device_folder_are_routine(self):
        # only Windows writes .obsidian-windows/, so copies of its window layout are
        # iCloud tripping over quick saves, not two devices fighting: moved, not a problem
        self.write(".obsidian-windows/workspace.json", "{}")
        for i in range(2, 2 + self.s.WARN_PER_DAY + 5):
            self.write(".obsidian-windows/workspace %d.json" % i, "{}")
        status, found = self.s.run(self.vault, self.data, self.now)
        self.assertFalse(self.exists(".obsidian-windows/workspace 2.json"))   # still moved aside
        self.assertEqual(status["warnings"], [])
        self.assertEqual(status["routine_24h"], self.s.WARN_PER_DAY + 5)
        self.assertEqual(status["conflicts_24h"], len(found))

    def test_other_files_in_a_one_device_folder_warn_without_override_advice(self):
        for i in range(10, 10 + self.s.WARN_PER_DAY):
            self.write(".obsidian-windows/app %d.json" % i, "{}")
        status, _ = self.s.run(self.vault, self.data, self.now)
        self.assertEqual(len(status["warnings"]), 1)
        w = status["warnings"][0]
        self.assertIn("`.obsidian-windows/app.json` (%d)" % (self.s.WARN_PER_DAY + 1), w)
        self.assertNotIn("Override config folder to .obsidian-windows", w)
        self.assertIn("more than one device", w)

    def test_old_status_entries_still_count(self):
        os.makedirs(self.data, exist_ok=True)
        with open(os.path.join(self.data, "sync_status.json"), "w") as fh:
            json.dump({"moves": [["2026-12-08T20:00", self.s.WARN_PER_DAY]]}, fh)
        status, _ = self.s.run(self.vault, self.data, self.now)
        self.assertEqual(status["conflicts_24h"], self.s.WARN_PER_DAY + 3)
        self.assertEqual(len(status["warnings"]), 1)
        self.assertIn("earlier copies", status["warnings"][0])

    def test_now_md_and_health_line_show_problems(self):
        import okf_memory
        sync = {"warnings": ["40 Obsidian settings conflicts in 24h"], "identical_twins": ["Wiki/Notes 2.md"]}
        text = okf_memory.build_now(self.vault, datetime.date(2026, 12, 8), [], sync=sync)
        self.assertIn("## Sync problems", text)
        self.assertIn("Wiki/Notes 2.md", text)
        self.assertNotIn("## Sync", okf_memory.build_now(self.vault, datetime.date(2026, 12, 8), [],
                                                        sync={"warnings": [], "identical_twins": []}))
        self.assertIn("sync PROBLEM", okf_memory.health_line([], "x", sync))
        self.assertIn("sync ok", okf_memory.health_line([], "x", {"warnings": [], "identical_twins": []}))



class ContextBudget(Sandbox):
    """okf_budget: measures instruction files against the budget note."""

    NOTE = ("# Context Budget\n\n## Budgets\n\n| What | Path | Loaded | Budget |\n|---|---|---|---|\n"
            "| Guide | `AGENTS.md` | vault sessions | 10 |\n"
            "| Now | `AI/Memory/now.md` | every session | 100 |\n"
            "| Memory | `AI/Memory/working_memory.md` | one section at a time | 100 |\n"
            "| Gone | `AI/missing.md` | every session | 100 |\n"
            "| Skills | `SKILLS/skills/*/SKILL.md` | every session | 100 |\n\n"
            "- session start: 30\n\n## Current\n\n"
            "<!-- Generated by okf_budget.py on each daemon run. Don't edit below this line. -->\n")

    def setUp(self):
        super().setUp()
        import okf_budget
        self.b = okf_budget
        self.write("AI/System/Context Budget.md", self.NOTE)
        self.write("AGENTS.md", "x" * 80)                      # 20 tokens, over its 10
        self.write("AI/Memory/now.md", "y" * 40)               # 10 tokens
        self.write("AI/Memory/working_memory.md", "z" * 4000)  # 1000 tokens, but not at session start... and over
        self.write("SKILLS/skills/demo/SKILL.md", "---\nname: demo\ndescription: abcdefg\n---\n" + "body " * 500)

    def test_report_counts_session_start_and_flags_overruns(self):
        rep = self.b.report(self.vault)
        by = {r["what"]: r for r in rep["rows"]}
        self.assertEqual(by["Guide"]["tokens"], 20)
        self.assertTrue(by["Guide"]["over"])
        self.assertIsNone(by["Gone"]["tokens"])               # missing file: skipped, not an error
        self.assertEqual(by["Skills"]["tokens"], self.b.tokens("demo abcdefg"))   # description only, not the body
        self.assertEqual(rep["start"], 20 + 10 + by["Skills"]["tokens"])         # working memory isn't at start
        self.assertEqual(rep["over"], ["AGENTS.md", "AI/Memory/working_memory.md", "session start"])  # 33 > 30

    def test_health_part_and_current_section(self):
        rep = self.b.write_current(self.vault)
        self.assertIn("OVER: AGENTS.md", self.b.health_part(rep))
        self.assertTrue(self.b.health_part(rep).startswith("context 0.0k/0.0k"))
        text = self.read("AI/System/Context Budget.md")
        self.assertIn("| Guide | 20 | 10 | **over** |", text)
        self.assertIn("| Gone | missing | 100 |", text)
        before = text
        self.b.write_current(self.vault)                     # unchanged numbers: file untouched
        self.assertEqual(self.read("AI/System/Context Budget.md"), before)
        self.assertEqual(before.count("<!-- Generated"), 1)

    def test_no_note_means_skipped(self):
        os.remove(os.path.join(self.vault, "AI/System/Context Budget.md"))
        self.assertIsNone(self.b.report(self.vault))
        self.assertEqual(self.b.health_part(None), "")

    def test_health_line_carries_budget(self):
        import okf_memory
        line = okf_memory.health_line([], "x", None, budget="context 6.6k/7.5k")
        self.assertIn("· context 6.6k/7.5k · snapshot", line)



class WikiLint(Sandbox):
    """okf_wiki_lint: broken links, unwritten concept links, empty notes, orphans."""

    def setUp(self):
        super().setUp()
        import okf_wiki_lint
        self.l = okf_wiki_lint
        self.write("Wiki/2-Areas/Hub.md", "# Hub\n\n- [[Child]] and [[Old/Moved Note]] and "
                                          "[[Concept]] `[[Not A Link]]`\n- [[#Section]]\n")
        self.write("Wiki/2-Areas/Child.md", "Real text, links back to [[Wiki/2-Areas/Hub|Hub]].\n")
        self.write("Wiki/3-Resources/Lonely.md", "Nothing links here.\n")      # resource: not an orphan
        self.write("Wiki/2-Areas/Lost.md", "Nothing links here either.\n")  # area: orphan
        self.write("Wiki/3-Resources/Empty.md", "---\ntype: Reference\n---\n# Empty\n\n## Later\n- \n")
        self.write("Wiki/3-Resources/index.md", "[[Lonely]] [[Empty]]\n")   # generated: doesn't count
        self.write("AI/System/index.md", "[[Lonely]]\n")
        self.write("Wiki/2-Areas/Growth Log.md", "---\ntype: Log\n---\n# Growth Log\n")
        self.write("Active/Tools/routes.json",
                   '{"routes": {"growth": {"format": "log", "file": "Wiki/2-Areas/Growth Log.md"}}}')
        self.write("Active/Tasks.base", "views: []\n")
        self.write("Active/Tasks/Card.md", "[[Missing card link/x]]\n")  # cards skipped

    def test_findings(self):
        r = self.l.lint(self.vault, datetime.date(2026, 12, 9))
        self.assertEqual(r["broken"], [("Wiki/2-Areas/Hub.md", "Old/Moved Note")])
        self.assertEqual(r["unwritten"], [("Wiki/2-Areas/Hub.md", 1)])
        self.assertEqual(r["empty"], ["Wiki/3-Resources/Empty.md"])
        self.assertEqual(r["orphans"], ["Wiki/2-Areas/Lost.md"])

    def test_pasted_images_listed(self):
        self.write("Wiki/3-Resources/Pics.md", "# Pics\n\n![](data:image/png;base64,iVBORw0KGgoAAAA==)\n")
        r = self.l.lint(self.vault, datetime.date(2026, 12, 9))
        self.assertEqual(r["embedded"], ["Wiki/3-Resources/Pics.md"])
        self.assertIn("## Images pasted as text (1)", self.l.render(r))

    def test_report_is_a_tick_list_and_now_md_shows_counts(self):
        r = self.l.lint(self.vault, datetime.date(2026, 12, 9))
        text = self.l.render(r)
        self.assertIn("- [ ] [[Wiki/2-Areas/Hub|Hub]] links to `Old/Moved Note`", text)
        self.assertIn("## Unlinked notes: 1", text)
        self.assertNotIn("[[Wiki/2-Areas/Lost|Lost]]", text)
        import okf_memory
        now = okf_memory.build_now(self.vault, datetime.date(2026, 12, 9), [],
                                   health={"date": "2026-12-01", "broken": 1, "empty": 1, "orphans": 2})
        self.assertIn("Wiki health (2026-12-01): 1 broken links, 1 empty notes, 2 orphans", now)


class MindReview(Sandbox):
    """okf_mind_review: only journal entries after the bookmark, plus the Life Lessons diff."""

    def setUp(self):
        super().setUp()
        import okf_mind_review
        self.m = okf_mind_review
        arch = "Wiki/2-Areas/Journal/Archives/"
        self.write(arch + "2026_Q3.md", "# Journal Archive\n\n## 07/01/2026\n- old\n\n## 09/29/2026\n- archived but new\n")
        self.write("Active/Journal.md", "# Active\n\n* ## 10/02/2026\n- fresh\n## 13/40/2026\n- bad date ignored\n")
        self.write(self.m.LESSONS, "line one\nline two\n")

    def test_reads_only_after_bookmark_and_across_archives(self):
        new = self.m.new_entries(self.vault, datetime.date(2026, 9, 1))
        self.assertEqual([d.isoformat() for d, _ in new], ["2026-09-29", "2026-10-02"])
        self.assertIn("fresh", new[1][1])

    def test_done_moves_bookmark_and_diff_shows_only_changes(self):
        text, _ = self.m.report(self.vault, self.data)
        self.assertIn("no snapshot yet", text)
        self.m.mark_done(self.vault, self.data, datetime.date(2026, 12, 9))
        self.write(self.m.LESSONS, "line one\nline two changed\nline three\n")
        self.write("Active/Journal.md", "## 12/10/2026\n- after review\n")
        text, state = self.m.report(self.vault, self.data)
        self.assertEqual(state["journal_through"], "2026-12-09")
        self.assertIn("after review", text)
        self.assertNotIn("archived but new", text)
        self.assertIn("+line three", text)
        self.assertNotIn("+line one", text)



class Search(unittest.TestCase):
    """okf_search: ranked, dated, archives left out unless asked."""

    def setUp(self):
        import okf_search
        self.s = okf_search
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("CREATE VIRTUAL TABLE files_fts USING fts5(filepath UNINDEXED, title, body, "
                          "tokenize='porter unicode61')")
        self.conn.execute("CREATE TABLE files (filepath TEXT PRIMARY KEY, mtime REAL, type TEXT, "
                          "description TEXT, last_updated TEXT)")
        rows = [  # inserted body-only notes first, so rowid order would put them on top
            ("Wiki/2-Areas/Trading.md", "Trading", "risk risk risk vendor mentioned once", "2026-01-02"),
            ("Wiki/2-Areas/Manufacturing.md", "Manufacturing", "a vendor and some risk", None),
            ("Wiki/3-Resources/Vendor Risk.md", "Vendor Risk", "how to assess a vendor", "2026-11-30"),
            ("Wiki/4-Archives/Old Vendor Risk.md", "Old Vendor Risk", "vendor risk, the old way", "2025-03-01"),
            ("Active/Tasks/Archive/Vendor card.md", "Vendor card", "vendor risk card", None),
        ]
        for path, title, body, lu in rows:
            self.conn.execute("INSERT INTO files_fts VALUES (?, ?, ?)", (path, title, body))
            self.conn.execute("INSERT INTO files VALUES (?, ?, 'Reference', ?, ?)",
                              (path, 1765000000.0, title + " notes", lu))
        self.parts = ["Wiki/4-Archives/", "/Archive/"]

    def paths(self, query, **kw):
        hits, how = self.s.search(self.conn, query, parts=self.parts, **kw)
        return [h["path"] for h in hits], how, hits

    def test_title_match_ranks_first(self):
        paths, how, _ = self.paths("vendor risk")
        self.assertEqual(paths[0], "Wiki/3-Resources/Vendor Risk.md")
        self.assertEqual(how, "all words")
        paths, how, _ = self.paths("vendor OR zebra")
        self.assertEqual(how, "as given")
        self.assertTrue(paths)

    def test_plain_query_drops_filler_and_caps(self):
        self.assertEqual(self.s._plain_words("Where do I find the vendor risk notes, the vendor ones?"),
                         ["find", "vendor", "risk", "notes", "ones"])
        long_q = " ".join("word%02d" % i for i in range(20)) + " extraordinarily"
        words = self.s._plain_words(long_q)
        self.assertEqual(len(words), self.s.MAX_WORDS)
        self.assertIn("extraordinarily", words)
        paths, how, _ = self.paths("How do I assess a vendor?")
        self.assertEqual(paths[0], "Wiki/3-Resources/Vendor Risk.md")

    def test_archives_left_out_unless_asked(self):
        paths, _, _ = self.paths("vendor risk")
        self.assertFalse(any("Archive" in p for p in paths))
        paths, _, _ = self.paths("vendor risk", include_archives=True)
        self.assertIn("Wiki/4-Archives/Old Vendor Risk.md", paths)
        self.assertIn("Active/Tasks/Archive/Vendor card.md", paths)

    def test_dates_from_frontmatter_then_mtime(self):
        _, _, hits = self.paths("vendor risk")
        by = {h["path"]: h["date"] for h in hits}
        self.assertEqual(by["Wiki/3-Resources/Vendor Risk.md"], "2026-11-30")
        self.assertEqual(by["Wiki/2-Areas/Manufacturing.md"],
                         datetime.date.fromtimestamp(1765000000.0).isoformat())

    def test_bad_syntax_and_or_fallback(self):
        paths, how, _ = self.paths('vendor "risk')  # unbalanced quote is an FTS5 error
        self.assertTrue(paths)
        self.assertEqual(how, "all words")
        paths, how, _ = self.paths("assess zebra")
        self.assertEqual(how, "any word")
        self.assertEqual(paths, ["Wiki/3-Resources/Vendor Risk.md"])
        text = self.s.format_hits(*self.s.search(self.conn, "assess zebra", parts=self.parts))
        self.assertIn("no note has every word", text)
        self.assertIn("(2026-11-30, Reference)", text)

    def test_limit_and_no_matches(self):
        paths, _, _ = self.paths("vendor", limit=2)
        self.assertEqual(len(paths), 2)
        self.assertEqual(self.s.format_hits([], "as given"), "no matches")

    def test_cli_reads_only(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        db = os.path.join(tmp, "with space", "okf_brain.db")
        os.makedirs(os.path.dirname(db))
        self.conn.commit()  # backup() never finishes while a write transaction is open
        disk = sqlite3.connect(db)
        self.conn.backup(disk)
        disk.close()
        out = subprocess.run([sys.executable, os.path.join(SCRIPTS, "okf_search.py"), "vendor risk",
                              "--db", db, "--json"], capture_output=True, text=True, check=True).stdout
        data = json.loads(out)
        self.assertEqual(data["hits"][0]["path"], "Wiki/3-Resources/Vendor Risk.md")

if __name__ == "__main__":
    unittest.main()
