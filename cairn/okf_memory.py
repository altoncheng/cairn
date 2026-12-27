"""Memory tiers for agents: the generated "now" snapshot and stale-fact checks.

Design: docs/design.md (memory tiers).

- AI/Memory/now.md is rebuilt on every daemon run from the vault itself (no AI):
  the task board's projects and inbox columns, the latest growth-game camp (optional),
  the last journal date, and notes edited this week. Capped at ~400 tokens.
  It also lists working memory's "## Coming up" bullets ("- YYYY-MM-DD: what")
  dated within the next UPCOMING_DAYS, and flags past ones for removal. Added
  2026-12-09 after the first evaluation: "what's on my plate" missed two
  interviews that only working memory knew about.
- It also lists the "### " items under "## Active" in the Traits note
  (ongoing practices and themes that never finish, with each item's "**What:**"
  line), so every agent knows what you're working on.
- AI/Memory/working_memory.md is written by agents. Each "## " section carries a
  line like
      > verified 2026-12-07 · review every 30 days · sources: [[Job Search]], [[X]]
  A section is stale when a source note changed after the verified date, when a
  source can't be found, or when the review period has passed. The daemon lists
  stale sections in now.md and in log.md's health line; agents refresh them.
- Thoughts: cards labeled Thought/Proposed/Approve belong to the filing flow
  (okf_file_thoughts.py); now.md counts them apart from tasks.

Standard library only (Python 3.10+).
"""
import datetime
import json
import os
import re
import subprocess

import okf_check_in
from okf_common import VAULT_PATH, DATA_DIR, extract_frontmatter, cfg, rel

MEMORY_DIR = rel(cfg("memory_dir"))
NOW_FILE = os.path.join(MEMORY_DIR, "now.md")
WORKING_FILE = os.path.join(MEMORY_DIR, "working_memory.md")

BOARD_DIR = rel(cfg("board", "dir"))
INBOX = cfg("board", "inbox_column")
PROJECTS = cfg("board", "projects_column")
JOURNAL_FILE = rel(cfg("journal", "file"))
GAME_DIR = rel(cfg("growth", "game_dir"))        # optional growth game; "" = none
GAME = cfg("growth", "game_name")                # its name in the text, e.g. "My Game"; "" = none
CAMPS_DIR = os.path.join(GAME_DIR, "Camps") if GAME_DIR else ""

PROJECT_NOTES = rel(cfg("projects_notes"))
PROJECT_STALE_DAYS = 14
_LOG_DATE = re.compile(r"^\s*[-*]\s+(\d{4}-\d{2}-\d{2})\b", re.MULTILINE)
NOW_CHAR_CAP = 1600          # ~400 tokens
UPCOMING_DAYS = 14
PRACTICES_FILE = rel(cfg("growth", "traits"))
_WHAT_LINE = re.compile(r"^\s*[-*]\s+\*\*What:\*\*\s*(.+)$")
UPCOMING_TITLE = "Coming up"
_UPCOMING_ITEM = re.compile(r"^\s*[-*]\s+(\d{4}-\d{2}-\d{2})\s*[:\-–—]?\s*(.+)$")
SKIP_DIRS = {".git", ".obsidian", ".obsidian-windows", ".Trash", "venv", "__pycache__"}

_VERIFY_LINE = re.compile(
    r"^>?\s*verified\s+(\d{4}-\d{2}-\d{2})"
    r"(?:\s*·\s*review every\s+(\d+)\s+days?)?"
    r"(?:\s*·\s*sources?:\s*(.*))?\s*$",
    re.IGNORECASE)
_WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]")
_JOURNAL_DATE = re.compile(r"^#{1,3}\s+(\d{1,2})/(\d{1,2})/(\d{4})\s*$", re.MULTILINE)


# ---------------------------------------------------------------- parsing

def simple_fields(fm_text):
    """Top-level `key: value` scalars from a frontmatter block (no YAML library).
    Quotes are stripped; list items and nested keys are ignored."""
    fields = {}
    for line in fm_text.splitlines():
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*?)\s*$", line)
        if not m:
            continue
        value = m.group(2)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        fields[m.group(1)] = value
    return fields


def card_labels(fm_text):
    """A card's `labels` as a list, from a block list or an inline [A, B]."""
    lines = fm_text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^labels:\s*(.*?)\s*$", line)
        if not m:
            continue
        raw = m.group(1)
        if raw.startswith("[") and raw.endswith("]"):
            items = raw[1:-1].split(",")
        elif raw:
            items = [raw]
        else:
            items = []
            for nxt in lines[i + 1:]:
                item = re.match(r"^\s*-\s+(.*?)\s*$", nxt)
                if not item:
                    break
                items.append(item.group(1))
        return [x.strip().strip("'\"") for x in items if x.strip()]
    return []


def parse_sections(text):
    """Split working memory into sections with their freshness lines.

    Returns a list of dicts: title, verified (date or None), review_days (int or
    None), sources (list of link targets). A section without a verified line has
    verified=None, which counts as stale."""
    sections = []
    current = None
    for line in extract_frontmatter(text)[1].splitlines():
        if line.startswith("## "):
            current = {"title": line[3:].strip(), "verified": None,
                       "review_days": None, "sources": []}
            sections.append(current)
            continue
        if current is None or current["verified"] is not None:
            continue
        m = _VERIFY_LINE.match(line.strip())
        if m:
            current["verified"] = datetime.datetime.strptime(m.group(1), "%Y-%m-%d").date()
            current["review_days"] = int(m.group(2)) if m.group(2) else None
            current["sources"] = [s.strip() for s in _WIKILINK.findall(m.group(3) or "")]
    return sections


# ---------------------------------------------------------------- vault scan

def note_mtimes(vault):
    """Map every note's name and vault-relative path (both without .md) to its
    modification date. A name shared by several notes keeps the newest date."""
    found = {}
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for name in files:
            if not name.endswith(".md"):
                continue
            path = os.path.join(root, name)
            day = datetime.date.fromtimestamp(os.path.getmtime(path))
            rel = os.path.relpath(path, vault)[:-3]
            for key in (rel, os.path.basename(rel)):
                if key not in found or day > found[key]:
                    found[key] = day
    return found


def stale_sections(sections, mtimes, today):
    """Return [(title, [reasons])] for every section that needs a refresh."""
    stale = []
    for s in sections:
        reasons = []
        if s["verified"] is None:
            reasons.append("no verified line")
        else:
            if s["review_days"] is not None and \
                    today > s["verified"] + datetime.timedelta(days=s["review_days"]):
                reasons.append("review due")
            for src in s["sources"]:
                changed = mtimes.get(src)
                if changed is None:
                    reasons.append("missing source [[%s]]" % src)
                elif changed > s["verified"]:
                    reasons.append("[[%s]] changed %s" % (src, changed.isoformat()))
        if reasons:
            stale.append((s["title"], reasons))
    return stale


def check_working_memory(vault=VAULT_PATH, today=None, mtimes=None):
    path = os.path.join(vault, WORKING_FILE)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        sections = parse_sections(f.read())
    return stale_sections(sections, mtimes if mtimes is not None else note_mtimes(vault),
                          today or datetime.date.today())


# ---------------------------------------------------------------- now.md parts

def _short(text, limit=70):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def read_cards(vault):
    """Task board cards as dicts: title, status, position, repo, mtime."""
    board = os.path.join(vault, BOARD_DIR)
    cards = []
    if not os.path.isdir(board):
        return cards
    for name in os.listdir(board):
        if not name.endswith(".md"):
            continue
        path = os.path.join(board, name)
        try:
            with open(path, encoding="utf-8") as f:
                fm_text = extract_frontmatter(f.read())[0]
                fields = simple_fields(fm_text)
        except (OSError, UnicodeDecodeError):
            continue
        try:
            position = float(fields.get("position", ""))
        except ValueError:
            position = float("inf")
        cards.append({"title": name[:-3], "status": fields.get("status", ""),
                      "position": position, "repo": fields.get("repo", ""),
                      "labels": card_labels(fm_text),
                      "mtime": os.path.getmtime(path)})
    return cards


def last_commit(repo):
    """'2026-12-06 Fix x' for a local git repo path, or '' if unavailable."""
    path = os.path.expanduser(repo)
    if not os.path.isdir(path):
        return ""
    try:
        out = subprocess.run(["git", "-C", path, "log", "-1", "--date=short", "--format=%cd %s"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             universal_newlines=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return _short(out.stdout.strip(), 60)


def pointer_projects(vault):
    """Projects from their pointer notes (<projects_notes>/<Name>/<Name>.md) that carry a `status`.
    Dicts: name, kind, status, next, repo, repo_missing, last_commit (date or None), last_log (date or None)."""
    root = os.path.join(vault, PROJECT_NOTES)
    out = []
    if not PROJECT_NOTES or not os.path.isdir(root):
        return out
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name, name + ".md")
        try:
            with open(path, encoding="utf-8") as f:
                fm_text, body = extract_frontmatter(f.read())
        except (OSError, UnicodeDecodeError):
            continue
        fields = simple_fields(fm_text)
        if not fields.get("status"):
            continue
        repo = fields.get("repo", "")
        missing = bool(repo) and not os.path.isdir(os.path.expanduser(repo))
        commit = last_commit(repo)[:10] if repo and not missing else ""
        logs = sorted(_LOG_DATE.findall(body.split("## Status log", 1)[1])) if "## Status log" in body else []
        out.append({"name": name, "kind": fields.get("kind", ""), "status": fields["status"],
                    "next": fields.get("next", ""), "repo": repo, "repo_missing": missing,
                    "last_commit": _date(commit), "last_log": _date(logs[-1]) if logs else None})
    return out


def _date(text):
    try:
        return datetime.date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def stale_projects(vault, today, days=PROJECT_STALE_DAYS, projects=None):
    """Active projects with no commit and no status-log entry in `days`, each with `idle` (days)."""
    out = []
    for p in projects if projects is not None else pointer_projects(vault):
        if p["status"] != "active":
            continue
        seen = [d for d in (p["last_commit"], p["last_log"]) if d]
        if seen and (today - max(seen)).days < days:
            continue
        out.append(dict(p, idle=(today - max(seen)).days if seen else None))
    return out


def latest_camp(vault):
    """(week, bottleneck, refill) from the newest growth-game camp, or None.
    Only the camp's own summary fields; its private notes never leave it."""
    if not CAMPS_DIR:
        return None
    camps = os.path.join(vault, CAMPS_DIR)
    if not os.path.isdir(camps):
        return None
    names = sorted(n for n in os.listdir(camps) if n.endswith(".md"))
    if not names:
        return None
    with open(os.path.join(camps, names[-1]), encoding="utf-8") as f:
        fields = simple_fields(extract_frontmatter(f.read())[0])
    return (fields.get("week") or names[-1][:-3], fields.get("bottleneck", ""),
            fields.get("refill", ""))


def last_journal_date(vault):
    path = os.path.join(vault, JOURNAL_FILE)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        dates = _JOURNAL_DATE.findall(f.read())
    days = []
    for month, day, year in dates:
        try:
            days.append(datetime.date(int(year), int(month), int(day)))
        except ValueError:
            continue
    return max(days) if days else None


def recent_notes(vault, today, days=7, limit=10):
    """Names of Wiki notes edited in the last `days` days, newest first."""
    cutoff = today - datetime.timedelta(days=days)
    hits = []
    for root, dirs, files in os.walk(os.path.join(vault, "Wiki")):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if name.endswith(".md"):
                mtime = os.path.getmtime(os.path.join(root, name))
                if datetime.date.fromtimestamp(mtime) >= cutoff:
                    hits.append((mtime, name[:-3]))
    return [n for _, n in sorted(hits, reverse=True)[:limit]]


# ---------------------------------------------------------------- now.md

def sync_status(data_dir=DATA_DIR):
    """okf_sync_tidy's last result (warnings, identical note twins), or {}."""
    try:
        with open(os.path.join(data_dir, "sync_status.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def wiki_health(data_dir=DATA_DIR):
    """okf_wiki_lint's last monthly counts, or {}."""
    try:
        with open(os.path.join(data_dir, "wiki_health.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def upcoming(vault, today, days=UPCOMING_DAYS):
    """Dated bullets from working memory's "## Coming up" section.

    Returns (soon, past): soon is [(date, text)] from today through today+days,
    sorted; past is the count of bullets dated before today (stale, to remove).
    Undated or malformed bullets are ignored."""
    path = os.path.join(vault, WORKING_FILE)
    if not os.path.isfile(path):
        return [], 0
    with open(path, encoding="utf-8") as f:
        body = extract_frontmatter(f.read())[1]
    soon, past, inside = [], 0, False
    for line in body.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip().lower().startswith(UPCOMING_TITLE.lower())
            continue
        if not inside:
            continue
        m = _UPCOMING_ITEM.match(line)
        if not m:
            continue
        try:
            day = datetime.datetime.strptime(m.group(1), "%Y-%m-%d").date()
        except ValueError:
            continue
        if day < today:
            past += 1
        elif (day - today).days <= days:
            soon.append((day, m.group(2).strip()))
    return sorted(soon), past


def practices(vault):
    """[(name, what)] for each "### " item under "## Active" in the Traits note.
    what is the item's "- **What:** ..." line, or "" if it has none."""
    path = os.path.join(vault, PRACTICES_FILE)
    if not PRACTICES_FILE or not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        body = extract_frontmatter(f.read())[1]
    out, active = [], False
    for line in body.splitlines():
        if line.startswith("## "):
            active = line[3:].strip().lower() == "active"
            continue
        if not active:
            continue
        if line.startswith("### "):
            out.append([line[4:].strip(), ""])
            continue
        m = _WHAT_LINE.match(line)
        if m and out and not out[-1][1]:
            out[-1][1] = m.group(1).strip()
    return [tuple(x) for x in out if x[0]]


def build_now(vault=VAULT_PATH, today=None, stale=None, now=None, sync=None, health=None):
    today = today or datetime.date.today()
    now = now or datetime.datetime.now()
    cards = read_cards(vault)
    projects = [c for c in cards if c["status"] == PROJECTS]
    # cards in the filing flow show under their own heading
    nexts = sorted((c for c in cards if c["status"] == INBOX
                    and not any(l.lower() in ROUTED_LABELS for l in c["labels"])),
                   key=lambda c: c["position"])
    filing = [c for c in cards if c["status"] == INBOX
              and any(l.lower() in ("thought", "proposed", "approve") for l in c["labels"])]

    head = ["---", "type: Memory",
            "description: Generated snapshot of what is active right now. Rebuilt by okf_daemon.py on every run; do not edit.",
            "tags:", "- AI", "- memory", "---",
            "# Now", "", "*Generated %s by okf_daemon.py. Don't edit; it's rebuilt every run.*"
            % now.strftime("%Y-%m-%d %H:%M"), ""]

    def project_lines(n_recent):
        lines = ["## %s column (%d cards)" % (PROJECTS, len(projects))]
        with_repo = [c for c in projects if c["repo"]]
        for c in with_repo:
            commit = last_commit(c["repo"])
            lines.append("- %s · repo `%s`%s" % (_short(c["title"], 50), c["repo"],
                                                 " · last commit " + commit if commit else ""))
        others = sorted((c for c in projects if not c["repo"]), key=lambda c: -c["mtime"])
        for c in others[:n_recent]:
            lines.append("- " + _short(c["title"]))
        if len(others) > n_recent:
            lines.append("- …and %d more" % (len(others) - n_recent))
        return lines

    def next_lines(n):
        lines = ["## %s (%d tasks, the inbox)" % (INBOX, len(nexts))]
        lines += ["- " + _short(c["title"]) for c in nexts[:n]]
        if filing:
            lines.append("- Plus %d thought cards in the filing flow (Thought/Proposed/Approve)"
                         % len(filing))
        return lines

    def life_lines(n_recent):
        lines = ["## Life"]
        if health:
            lines.append("- Wiki health (%s): %d broken links, %d empty notes, %d orphans; "
                         "tick-list in AI/Memory/wiki_health.md"
                         % (health.get("date"), health.get("broken", 0), health.get("empty", 0),
                            health.get("orphans", 0)))
        journal = last_journal_date(vault)
        if journal:
            lines.append("- Last journal entry: %s (%d days ago)"
                         % (journal.isoformat(), (today - journal).days))
        camp = latest_camp(vault)
        if camp:
            week, bottleneck, refill = camp
            extra = "".join(["; bottleneck " + bottleneck if bottleneck else "",
                             "; refill: " + _short(refill, 60) if refill else ""])
            lines.append("- Latest %scamp: week of %s%s" % (GAME + " " if GAME else "", week, extra))
        recent = recent_notes(vault, today, limit=n_recent)
        if recent:
            lines.append("- Wiki notes edited this week: " + ", ".join(_short(n, 40) for n in recent))
        return lines

    soon, past = upcoming(vault, today)

    def upcoming_lines():
        if not soon and not past:
            return []
        lines = ["## Coming up (next %d days, from working memory)" % UPCOMING_DAYS]
        lines += ["- %s %s: %s" % (d.isoformat(), d.strftime("%a"), _short(t, 80)) for d, t in soon]
        if past:
            lines.append("- %d past item(s) in working memory § Coming up: remove them" % past)
        return lines

    active_practices = practices(vault)
    active_projects = [p for p in pointer_projects(vault) if p["status"] == "active"]

    def pointer_lines():
        if not active_projects:
            return []
        lines = ["## Projects (%d active, from %s; status and next live in each note)"
                 % (len(active_projects), PROJECT_NOTES)]
        for p in active_projects[:8]:
            parts = ["%s (%s)" % (p["name"], p["kind"] or "?")]
            if p["repo_missing"]:
                parts.append("repo missing: " + p["repo"])
            elif p["last_commit"]:
                parts.append("last commit " + p["last_commit"].isoformat())
            if p["next"]:
                parts.append("next: " + _short(p["next"], 60))
            lines.append("- " + " · ".join(parts))
        if len(active_projects) > 8:
            lines.append("- …and %d more" % (len(active_projects) - 8))
        return lines

    def practice_lines():
        if not active_practices:
            return []
        lines = ["## Traits (ongoing, not tasks%s)" % ("; %s tracks them" % GAME if GAME else "")]
        lines += ["- %s: %s" % (n, _short(w, 70)) if w else "- " + n for n, w in active_practices]
        return lines

    def memory_lines():
        if stale is None:
            return []
        if not stale:
            return ["## Memory health", "- working_memory.md: all sections fresh"]
        lines = ["## Memory health (refresh when your task touches these)"]
        for title, reasons in stale:
            lines.append("- STALE %s: %s" % (title, "; ".join(reasons[:2])))
        return lines

    def sync_lines():
        warnings = (sync or {}).get("warnings") or []
        twins = (sync or {}).get("identical_twins") or []
        if not warnings and not twins:
            return []
        lines = ["## Sync problems (tell the owner)"]
        lines += ["- " + w for w in warnings]
        if twins:
            lines.append("- Identical duplicate notes, likely iCloud copies (ask before removing): "
                         + ", ".join(_short(t, 60) for t in twins[:5])
                         + (" …and %d more" % (len(twins) - 5) if len(twins) > 5 else ""))
        return lines

    def check_in_lines():
        line = okf_check_in.due_line(vault, today)
        return [okf_check_in.NOW_HEADING, line] if line else []

    # Shrink the lists until the body fits the cap. Sync, check-in, memory health, Coming up, Traits and
    # Projects (at most 9 lines) are never cut.
    for n_proj, n_next, n_recent in ((5, 10, 10), (3, 6, 6), (2, 4, 3), (0, 2, 0)):
        body = []
        for part in (sync_lines(), check_in_lines(), memory_lines(), upcoming_lines(), practice_lines(), pointer_lines(), project_lines(n_proj), next_lines(n_next), life_lines(n_recent)):
            if part:
                body += part + [""]
        text = "\n".join(body)
        if len(text) <= NOW_CHAR_CAP:
            break
    return "\n".join(head) + "\n" + text.rstrip() + "\n"


ROUTED_LABELS = tuple(l.lower() for l in cfg("board", "routed_labels"))


def write_now(vault=VAULT_PATH, today=None):
    """Rebuild now.md and return the stale-section list for the health line."""
    stale = check_working_memory(vault, today)
    content = build_now(vault, today, stale, sync=sync_status(), health=wiki_health())
    path = os.path.join(vault, NOW_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return stale


def health_line(stale, ai_mode, sync=None, vectors="", cairn="", budget="", jobs=""):
    """One line for the top of log.md, read by agents at boot. budget: okf_budget.health_part()
    ("context 6.6k/7.5k"); vectors: okf_vectors.health(); cairn: okf_common.cairn_health()
    (installed version and hand edits); jobs: okf_common.jobs_health() (scheduled jobs that
    failed)."""
    if stale:
        memory = "%d stale (%s)" % (len(stale), "; ".join(t for t, _ in stale))
    else:
        memory = "fresh"
    line = "> health: memory %s · descriptions %s" % (memory, ai_mode)
    if sync is not None:
        problems = len(sync.get("warnings") or []) + bool(sync.get("identical_twins"))
        line += " · sync " + ("PROBLEM, see now.md" if problems else "ok")
    if jobs:
        line += " · " + jobs
    if budget:
        line += " · " + budget
    if vectors:
        line += " · " + vectors
    if cairn:
        line += " · " + cairn
    return line + " · snapshot AI/Memory/now.md"


if __name__ == "__main__":
    for title, reasons in check_working_memory():
        print("STALE %s: %s" % (title, "; ".join(reasons)))
    print(build_now(stale=check_working_memory()))
