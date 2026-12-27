"""Shared paths, configuration, environment loading and frontmatter parsing.

Where things live:

  OKF_VAULT_PATH  vault root. Default: the vault this folder sits in (when the scripts
                  are installed at <vault>/AI/Scripts), else the "vault" key in the config.
  OKF_CONFIG      config file. Default: <vault>/AI/okf.config.json if the vault is known
                  (written by `init.py`), else okf.config.json at the repo root.
                  Every key is optional; DEFAULTS below describe the layout Cairn's
                  templates create.
  OKF_MACHINE     this machine's name for config "jobs_machine". Default: the host name
                  without ".local".
  OKF_DATA_DIR    derived indexes, baselines, backups. Default: the config's "data_dir",
                  else a per-user folder outside the vault (see default_data_dir), so cloud
                  sync never copies the regenerable index to every device.

Standard library only (Python 3.10+).
"""
import copy
import datetime
import json
import os
import re
import subprocess
import sys

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_NAME = "okf.config.json"
REPO_CONFIG = os.path.join(os.path.dirname(SCRIPTS_DIR), CONFIG_NAME)

# Paths are vault-relative, with "/" separators. Anything missing from the user's
# config falls back to these. A feature whose file or folder doesn't exist is skipped.
DEFAULTS = {
    "data_dir": "",
    "memory_dir": "AI/Memory",
    "system_dir": "AI/System",              # generated index.md, log.md, log_archive.md
    "budget_note": "AI/System/Context Budget.md",  # token budgets per instruction file; "" = off
    "filing_map": "Wiki/Where Things Go.md",  # one home per kind of knowledge; init.py puts the
                                            # starter map here and AGENTS.md names it
    "jobs_machine": "",                     # the one machine that runs the scheduled jobs; "" = any
    "projects_dir": "~/Code",               # where new_project.py puts software projects
    "work_dir": "~/Projects",               # ...and work projects (animation, plans, writing)
    "projects_notes": "Wiki/1-Projects",    # one pointer note per project: <dir>/<Name>/<Name>.md
    "board": {
        "name": "Tasks",                    # the `board:` property of its cards
        "dir": "Active/Tasks",              # card folder (Bases board: <dir>.base beside it)
        "inbox_column": "Next actions",
        "projects_column": "Projects",
        "routed_labels": ["thought", "proposed", "approve"],  # cards a script moves: not tasks
    },
    "journal": {
        "file": "Active/Journal.md",        # dated "## MM/DD/YYYY" entries
        "archives": "Wiki/2-Areas/Journal/Archives",
    },
    "growth": {
        "goals": "Wiki/2-Areas/Growth/Goals.md",     # "## Targets" lines feed the scorecard
        "traits": "Wiki/2-Areas/Growth/Traits.md",   # ongoing practices and themes
        "lessons": "",                               # a long-running "who I am" note, if any
        "game_dir": "",                              # optional growth game (camps); "" = none
        "camp_link": "",                             # link that opens the game's camp, e.g. obsidian://...
        "game_name": "",                             # the game's name in now.md and the card; "" = "the camp"
    },
    "index": {
        "exclude_dirs": [".git", ".obsidian", ".Trash", "venv", "__pycache__", "node_modules", "logs"],
        "exclude_files": [".env", "credentials.json", "token.json", "cairn.lock.json"],
    },
    "guard": {
        "watched": ["Wiki/", "Active/"],
        "skip_names": [],                   # file names never content-checked (generated notes)
        "own_writing": [],                  # notes you write by hand: no formatting checks
    },
    "scorecard": {
        "template": "",                     # the weekly card's repeat template; "" = board dir/Repeats/Review Growth.md
        "quarterly": "",                    # the quarterly card's template; "" = board dir/Repeats/Quarterly check-in.md
        "repos": [],                        # git repos counted for releases and commit weeks
        "measures": [                       # see okf_scorecard.py for the sources
            {"goal": "Mind", "label": "Journal entries, last 7 days", "source": "journal",
             "target": "journal_entries_per_week"},
        ],
        "applications": "",                 # glob of tables with a Status column; "" = skip
    },
    "search": {
        "archive_parts": ["Wiki/4-Archives/", "/Archive/"],  # left out of search unless --all
        "vectors": "auto",                  # "auto": blend in vectors when set up (docs/vectors.md); "off"
        "vector_model": "",                 # model folder; "" = <data dir>/models/all-MiniLM-L6-v2
    },
    "thoughts": {
        "roots": ["Wiki/1-Projects/", "Wiki/2-Areas/", "Wiki/3-Resources/"],
        "skip_parts": ["/Archives/"],
    },
    "lint": {
        "orphan_roots": ["Wiki/1-Projects/", "Wiki/2-Areas/"],
        "routes_file": "",                  # JSON {"routes": {label: {"file": note}}} of notes a
                                            # card router fills: they may be empty or unlinked
    },
    "sync": {
        "config_dirs": [".obsidian"],       # add ".obsidian-windows" if Windows uses its own
        "not_on_phone": [],                 # plugins that must stay out of the shared config
    },
    "secrets": {                            # secret_scan.py: file names never committed
        "never_commit": [".env", "credentials.json", "token.json"],
    },
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _vault_from_location():
    here = os.path.dirname(SCRIPTS_DIR)               # <vault>/AI when installed there
    if os.path.basename(SCRIPTS_DIR) == "Scripts" and os.path.basename(here) == "AI":
        return os.path.dirname(here)
    return ""


def load_config(vault, path=None):
    """DEFAULTS merged with the user's config file (missing file = defaults)."""
    if not path:
        path = os.environ.get("OKF_CONFIG") or ""
    if not path and vault and os.path.isfile(os.path.join(vault, "AI", CONFIG_NAME)):
        path = os.path.join(vault, "AI", CONFIG_NAME)
    if not path:
        path = REPO_CONFIG
    user = {}
    if path and os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            user = json.load(fh)
    return _merge(DEFAULTS, user)


def default_data_dir():
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/okf")
    if os.name == "nt":
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "okf")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "okf")


VAULT_PATH = os.environ.get("OKF_VAULT_PATH") or _vault_from_location()
CONFIG = load_config(VAULT_PATH)
if not VAULT_PATH and CONFIG.get("vault"):
    VAULT_PATH = os.path.expanduser(CONFIG["vault"])
DATA_DIR = (os.environ.get("OKF_DATA_DIR") or os.path.expanduser(CONFIG.get("data_dir") or "")
            or default_data_dir())
ENV_FILE = os.environ.get("OKF_ENV_FILE") or os.path.join(SCRIPTS_DIR, ".env")  # beside the scripts


def cfg(*keys):
    """A config value by path, e.g. cfg("board", "dir")."""
    v = CONFIG
    for k in keys:
        v = v[k]
    return v


# ---------------------------------------------------------------- scheduled jobs
# specs/one-writer.md. Agents and hand edits are never locked out: these only stop a
# scheduled job from running twice at once, or on a machine that isn't the one named.

_JOB_LOCKS = {}     # job -> open lock file, held until the process ends


def machine_name():
    """This machine's name for "jobs_machine": OKF_MACHINE, else the host name."""
    import platform
    name = os.environ.get("OKF_MACHINE") or platform.node()
    return name[:-6] if name.lower().endswith(".local") else name


def machine_matches(wanted, name):
    """True if `wanted` ("" = any machine) names this machine; case and ".local" ignored."""
    norm = lambda s: s.strip().lower()[:-6] if s.strip().lower().endswith(".local") else s.strip().lower()
    return not wanted.strip() or norm(wanted) == norm(name)


def _try_lock(fh):
    """An exclusive, non-blocking OS lock on an open file; the OS frees it when the
    process ends, even on a crash, so there is never a stale lock to clean up."""
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def job_start(job, data_dir=None):
    """Call first in a scheduled job. False (after printing why) means exit now: this
    isn't the machine named in "jobs_machine", or another copy of the job is running."""
    wanted, here = CONFIG.get("jobs_machine") or "", machine_name()
    if not machine_matches(wanted, here):
        print("%s: scheduled jobs run on %s; this is %s, exiting" % (job, wanted, here), flush=True)
        return False
    folder = os.path.join(data_dir or DATA_DIR, "locks")
    os.makedirs(folder, exist_ok=True)
    fh = open(os.path.join(folder, job + ".lock"), "a+")
    if not _try_lock(fh):
        fh.close()
        print("%s: already running, exiting" % job, flush=True)
        return False
    _JOB_LOCKS[job] = fh
    return True


JOB_STUCK_HOURS = 6         # a run still marked "running" after this long was killed


def _job_record(path):
    """A job's record {started, state, failures: [[time, why]]}; an empty one if unreadable."""
    try:
        with open(path, encoding="utf-8") as fh:
            r = json.load(fh)
        datetime.datetime.fromisoformat(r["started"])
        for when, why in r["failures"]:
            datetime.datetime.fromisoformat(when), str(why)
        return {"started": r["started"], "state": str(r["state"]), "failures": r["failures"]}
    except (OSError, ValueError, TypeError, KeyError):
        return {"started": "", "state": "", "failures": []}


def run_job(job, main):
    """Run a scheduled job's main() under its lock (job_start) and record how it ended in
    <data dir>/jobs/<job>.json, so jobs_health() can name a job that fails: cron hides it.
    Returns the exit code; a crash is recorded and raised again. Only the error's type is
    kept. A --dry-run is not recorded, and a record that can't be written stops nothing."""
    if not job_start(job):
        return 0
    path = os.path.join(DATA_DIR, "jobs", job + ".json")
    record = _job_record(path)
    now = datetime.datetime.now()
    record["started"] = now.isoformat(timespec="seconds")

    def save(state, why=""):
        if "--dry-run" in sys.argv:
            return
        if why:
            record["failures"].append([record["started"], why])
        day_ago = (now - datetime.timedelta(days=1)).isoformat(timespec="seconds")
        record["failures"] = [f for f in record["failures"] if f[0] >= day_ago]
        record["state"] = state
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            atomic_write(path, json.dumps(record))
        except OSError as e:
            print("%s: run record not written (%s)" % (job, type(e).__name__), flush=True)

    save("running")
    try:
        code = main()
    except SystemExit as e:
        code = e.code
    except BaseException as e:
        save("failed", type(e).__name__)
        raise
    if code in (None, 0):
        save("ok")
        return 0
    save("failed", "exit %s" % (code if isinstance(code, int) else 1))
    return code


def jobs_health(data_dir=None, now=None):
    """Health-line text naming scheduled jobs that failed in the last 24 hours, or whose
    last run failed or never finished. "" when all is well."""
    folder, now, out = os.path.join(data_dir or DATA_DIR, "jobs"), now or datetime.datetime.now(), []
    day_ago = (now - datetime.timedelta(days=1)).isoformat(timespec="seconds")
    stuck = (now - datetime.timedelta(hours=JOB_STUCK_HOURS)).isoformat(timespec="seconds")
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if not name.endswith(".json") or name.startswith("."):
            continue
        r = _job_record(os.path.join(folder, name))
        recent = [f for f in r["failures"] if f[0] >= day_ago]
        if recent:
            out.append("%s %d in 24h (%s, last %s)" % (name[:-5], len(recent), recent[-1][1],
                                                       recent[-1][0][:16].replace("T", " ")))
        elif r["state"] == "failed":
            why = r["failures"][-1][1] if r["failures"] else "failed"
            out.append("%s last run %s (%s)" % (name[:-5], r["started"][:16].replace("T", " "), why))
        elif r["state"] == "running" and r["started"] < stuck:
            out.append("%s last run %s (didn't finish)" % (name[:-5], r["started"][:16].replace("T", " ")))
    return "JOBS FAILED: " + "; ".join(out) if out else ""


def utc_stamp(seconds=False):
    """Now in UTC as 'YYYY-MM-DDTHH:MM:SS[.ffffff]Z', the index's timestamp format.

    The same value as the old utcnow, which is deprecated from Python 3.12."""
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    if seconds:
        now = now.replace(microsecond=0)
    return now.isoformat() + "Z"


# Rules files at the vault root: agents read them directly, so the index never holds or
# AI-describes them (the daemon and backfill_fts both skip them).
ROOT_INSTRUCTIONS = frozenset({"AGENTS.md", "CLAUDE.md", "GEMINI.md"})


def cairn_health(scripts_dir=SCRIPTS_DIR):
    """Health-line text for an installed Cairn (cairn.lock.json beside the scripts):
    "cairn <version>", plus "cairn: N edited (names)" when installed files no longer
    match the lock. "" when the scripts run from a checkout (no lock)."""
    import hashlib
    path = os.path.join(scripts_dir, "cairn.lock.json")
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, encoding="utf-8") as fh:
            lock = json.load(fh)
    except (OSError, ValueError):
        return "cairn: lock unreadable"
    edited = []
    for name, want in sorted(lock.get("files", {}).items()):
        try:
            with open(os.path.join(scripts_dir, name), "rb") as fh:
                ok = hashlib.sha256(fh.read()).hexdigest() == want
        except OSError:
            ok = False
        if not ok:
            edited.append(name)
    text = "cairn " + (lock.get("cairn_version") or "?")
    if edited:
        text += " · cairn: %d edited (%s)" % (len(edited), ", ".join(edited))
    return text


def rel(path):
    """A config path ("a/b/c.md") as an OS path relative to the vault ("" stays "")."""
    return os.path.join(*path.split("/")) if path else ""


def load_env(path=ENV_FILE):
    """Load KEY=value lines from the .env file into os.environ.

    Values already set in the environment win. Replaces python-dotenv's
    load_dotenv(), which looks in the current directory: under cron that is
    $HOME, so the daemon never saw its keys (a real incident).
    """
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            if key.startswith("export "):
                key = key[len("export "):].strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            os.environ.setdefault(key, value)


# Opening fence, optional YAML (which must end in a newline), closing fence on
# its own line, then the body. Tolerates a UTF-8 BOM, trailing spaces on the
# fences, an empty block, and a closing fence at end of file. Files are read in
# text mode, so CRLF has already become LF by the time this runs.
_FRONTMATTER = re.compile(r"\A﻿?---[ \t]*\n(?:(.*?)\n)?---[ \t]*(?:\n|\Z)(.*)\Z", re.DOTALL)


def extract_frontmatter(content):
    """Split a note into (frontmatter_text, body). No frontmatter -> ("", content)."""
    m = _FRONTMATTER.match(content)
    if m:
        return m.group(1) or "", m.group(2)
    return "", content


# Images pasted into a note as text (`![](data:image/png;base64,...)`): megabytes of
# characters that mean nothing to search or to an AI description.
_DATA_URI = re.compile(r"data:[\w.+-]+/[\w.+-]+;base64,[A-Za-z0-9+/=]+")


def strip_data_uris(text):
    """Replace each embedded data: URI with a short placeholder; returns the text."""
    return _DATA_URI.sub("data:[embedded]", text)


def has_data_uris(text):
    return bool(_DATA_URI.search(text))


def write_if_unchanged(path, expected, new_content):
    """Write new_content only if the file still holds `expected` (as read
    earlier). Returns False, writing nothing, if someone edited it meanwhile.

    Narrows the window between read and write from the length of an API call
    (up to 90s) to microseconds. It is a check, not a lock: Obsidian has no
    locking to cooperate with.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            if fh.read() != expected:
                return False
    except FileNotFoundError:
        return False
    atomic_write(path, new_content)
    return True


def atomic_write(path, text):
    """Write via a temp file in the same folder, then rename: a failed write leaves
    the original whole and no temp file behind."""
    import tempfile
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", prefix=".tmp_",
                               suffix=os.path.splitext(path)[1])
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# ---------------------------------------------------------------- AI

CLAUDE_BIN = os.environ.get("OKF_CLAUDE_BIN") or os.path.expanduser("~/.local/bin/claude")
CLAUDE_MODEL = "haiku"
AI_UNAVAILABLE = "no CLAUDE_CODE_OAUTH_TOKEN in the .env file (run: claude setup-token)"


def ai_ready():
    """True when the Claude CLI and a subscription token are there."""
    return bool(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")) and os.path.isfile(CLAUDE_BIN)


def ask_claude(system, user, timeout=180):
    """Answer text from Claude on your subscription via `claude -p`, or None.

    This is the only way the scripts call AI: no API keys, so nothing bills per
    call. It authenticates with the
    long-lived token from `claude setup-token`, kept in .env as
    CLAUDE_CODE_OAUTH_TOKEN; the interactive login's keychain session expires
    and cannot refresh under cron. ANTHROPIC_API_KEY is stripped from the
    child's environment, because the CLI would prefer it and bill the API.
    Thinking is off (MAX_THINKING_TOKENS=0). The session is locked down: our system prompt only, no tools, no
    settings/hooks/MCP/skills, nothing saved, run from DATA_DIR so no vault
    CLAUDE.md is loaded.
    """
    if not ai_ready():
        print("  AI skipped: " + AI_UNAVAILABLE)
        return None
    env = {k: v for k, v in os.environ.items()
           if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL")}
    # No extended thinking: these are one-line classification answers. Measured
    # 2026-12-09 on a filer call: 1,946 output tokens and 16 s with thinking on,
    # 58 tokens and 1.3 s with it off, same answer.
    env["MAX_THINKING_TOKENS"] = "0"
    cmd = [CLAUDE_BIN, "-p", "--model", CLAUDE_MODEL, "--system-prompt", system,
           "--tools", "", "--setting-sources", "", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence"]
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        r = subprocess.run(cmd, input=user, cwd=DATA_DIR, env=env, timeout=timeout,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           encoding="utf-8", errors="replace")  # not cron's C locale
    except (OSError, subprocess.TimeoutExpired) as e:
        print("  Claude CLI failed: %s" % e)
        return None
    if r.returncode != 0:
        print("  Claude CLI failed (exit %d): %s"
              % (r.returncode, (r.stderr or r.stdout).strip()[:300]))
        return None
    return r.stdout.strip() or None


# ---------------------------------------------------------------- Kanban cards

def is_card_dir(path):
    """A Bases board's card folder: `<Board>/` with `<Board>.base` beside it or inside it."""
    name = os.path.basename(os.path.normpath(path)) + ".base"
    return (os.path.isfile(os.path.join(os.path.dirname(os.path.normpath(path)), name))
            or os.path.isfile(os.path.join(path, name)))


def in_card_folder(vault, rel):
    """True for a note in a board's card folder or its subfolders (Archive/, Repeats/).
    Boards can also live inside Wiki/, with hundreds of cards."""
    parts = rel.replace(os.sep, "/").split("/")[:-1]
    return any(is_card_dir(os.path.join(vault, *parts[:i])) for i in range(1, len(parts) + 1))
