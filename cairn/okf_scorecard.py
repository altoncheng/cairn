"""Weekly scorecard: puts this week's numbers for your goals on a task card.

People look at their task board, not at goal documents, so the goals come to the
board. A repeat template (the weekly "Review Growth" card, copied onto the board by
the kanban-card-actions plugin) gets its body rewritten on every daemon run (never
its frontmatter, never a card) with counts from data you already make.

Goals are the "### N. Name: why" headings of the goals note; targets are its
"## Targets" lines ("- key: number"). What gets measured is set in config
(scorecard.measures), each measure tied to a goal by name:

  {"goal": "Mind", "label": "Journal entries, last 7 days", "source": "journal",
   "target": "journal_entries_per_week"}

Sources:
  journal               dated entries in the journal in the last 7 days
  habit                 days in the last 7 whose copy of a repeat card was archived
                        (archiving = done); needs "template": the repeat's name
  releases              git tags this quarter across scorecard.repos (target paced
                        against the quarter so far)
  commit_weeks          weeks this quarter with a commit (paced likewise)
  applications_week     rows added to your applications tables in the last 7 days
  applications_total    rows with a sent status (Applied, Rejected, Screen, ...)
  applications_active   rows in Screen, Interviewing or Offer
  camp                  a meter from the latest growth-game camp; needs "meter"

Your traits (the Traits note's Active items) are listed under the numbers. With a
growth game configured (growth.game_dir), the card links to its camp and a Main
Quests note is written for the game to show. Missing data shows as "no data",
never as zero. Python 3.10+, standard library only.
"""

import datetime
import glob
import json
import os
import re
import subprocess

from okf_common import VAULT_PATH, DATA_DIR, extract_frontmatter, cfg, rel, write_if_unchanged
import okf_memory as mem

GOALS_FILE = rel(cfg("growth", "goals"))
INVENTORY_GLOB = rel(cfg("scorecard", "applications"))
TEMPLATE_FILE = rel(cfg("scorecard", "template")) or os.path.join(mem.BOARD_DIR, "Repeats", "Review Growth.md")
GAME_DIR = mem.GAME_DIR
QUESTS_FILE = os.path.join(GAME_DIR, "Main Quests.md") if GAME_DIR else ""
CAMP_LINK = cfg("growth", "camp_link")
MEASURES = cfg("scorecard", "measures")
_GOAL = re.compile(r"^###\s+\d+\.\s+([^:]+?)\s*:\s*(.+?)\s*$")
APPLIED = ("applied", "rejected", "screen", "interviewing", "offer", "withdrew")
IN_PROCESS = ("screen", "interviewing", "offer")
_TARGET = re.compile(r"^\s*[-*]\s+([a-z_]+)\s*:\s*([0-9.]+)\s*$")


# ------------------------------------------------------------------ inputs

def targets(vault):
    """{key: number} from the goals note's "## Targets" section."""
    path = os.path.join(vault, GOALS_FILE)
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        body = extract_frontmatter(f.read())[1]
    out, inside = {}, False
    for line in body.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip().lower() == "targets"
            continue
        m = _TARGET.match(line) if inside else None
        if m:
            out[m.group(1)] = float(m.group(2))
    return out


def applications(vault):
    """(total applied, in process now) from the inventory tables, or (None, None).
    Each table's Status column is found from its header row. A row counts once it
    was sent: Applied, Rejected, Screen, Interviewing, Offer or Withdrew."""
    paths = sorted(glob.glob(os.path.join(vault, INVENTORY_GLOB))) if INVENTORY_GLOB else []
    if not paths:
        return None, None
    total = active = 0
    for path in paths:
        col = None
        with open(path, encoding="utf-8") as f:
            for line in f:
                if not line.lstrip().startswith("|"):
                    col = None
                    continue
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                lowered = [c.lower() for c in cells]
                if "status" in lowered:
                    col = lowered.index("status")
                    continue
                if col is None or col >= len(cells):
                    continue
                status = cells[col].replace("*", "").strip().lower()
                if status.startswith(APPLIED):
                    total += 1
                    if status.startswith(IN_PROCESS):
                        active += 1
    return total, active


def applications_last_week(total, today, data_dir=DATA_DIR):
    """Applications added in the last 7 days, from a daily snapshot of the total.
    None until a snapshot at least 7 days old exists."""
    if total is None:
        return None
    path = os.path.join(data_dir, "scorecard", "applications.json")
    try:
        with open(path, encoding="utf-8") as f:
            history = json.load(f)
    except (OSError, ValueError):
        history = {}
    history[today.isoformat()] = total
    cutoff = (today - datetime.timedelta(days=400)).isoformat()
    history = {d: n for d, n in history.items() if d >= cutoff}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=0, sort_keys=True)
    week_ago = (today - datetime.timedelta(days=7)).isoformat()
    older = [d for d in history if d <= week_ago]
    if not older:
        return None
    return max(0, total - history[max(older)])


def quarter_start(today):
    return datetime.date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)


def repos():
    """Git repos to count: config scorecard.repos (globs allowed, e.g. "~/Code/*"),
    or OKF_SCORECARD_REPOS (os.pathsep-separated)."""
    env = os.environ.get("OKF_SCORECARD_REPOS")
    patterns = [p for p in env.split(os.pathsep) if p] if env is not None else cfg("scorecard", "repos")
    found = []
    for pat in patterns:
        for p in sorted(glob.glob(os.path.expanduser(pat))):
            if os.path.isdir(os.path.join(p, ".git")) and p not in found:
                found.append(p)
    return found


def _git(repo, *args):
    try:
        out = subprocess.run(["git", "-C", repo] + list(args), stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, universal_newlines=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return []
    return [l.strip() for l in out.stdout.splitlines() if l.strip()]


def builds(today, repo_list=None):
    """(releases this quarter, weeks this quarter with a commit) across repos."""
    start = quarter_start(today)
    releases, weeks = 0, set()
    for repo in repos() if repo_list is None else repo_list:
        for day in _git(repo, "for-each-ref", "refs/tags", "--format=%(creatordate:short)"):
            if start.isoformat() <= day <= today.isoformat():
                releases += 1
        for day in _git(repo, "log", "--all", "--since=%s" % start.isoformat(),
                        "--date=short", "--format=%cd"):
            try:
                d = datetime.datetime.strptime(day, "%Y-%m-%d").date()
            except ValueError:
                continue
            if start <= d <= today:
                weeks.add(d.isocalendar()[:2])
    return releases, len(weeks)


def habit_days(vault, today, template):
    """Distinct days in the last 7 on which a copy of the repeat `template` was archived (= done)."""
    link = "Repeats/%s]]" % template
    board = os.path.join(vault, mem.BOARD_DIR)
    since = today - datetime.timedelta(days=6)
    days = set()
    for path in glob.glob(os.path.join(board, "*.md")) + glob.glob(os.path.join(board, "Archive", "*.md")):
        try:
            with open(path, encoding="utf-8") as f:
                fm = extract_frontmatter(f.read())[0]
        except (OSError, UnicodeDecodeError):
            continue
        if link not in fm:
            continue
        fields = mem.simple_fields(fm)
        if fields.get("status") != "Archive":
            continue
        day = (fields.get("archived_on") or "")[:10]
        try:
            d = datetime.datetime.strptime(day, "%Y-%m-%d").date()
        except ValueError:
            continue
        if since <= d <= today:
            days.add(d)
    return len(days)


def journal_entries(vault, today):
    """Dated journal entries in the last 7 days."""
    path = os.path.join(vault, mem.JOURNAL_FILE)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        found = mem._JOURNAL_DATE.findall(f.read())
    since = today - datetime.timedelta(days=6)
    days = set()
    for month, day, year in found:
        try:
            d = datetime.date(int(year), int(month), int(day))
        except ValueError:
            continue
        if since <= d <= today:
            days.add(d)
    return len(days)


def camp_meters(vault):
    """(week, {field: int}) from the newest growth-game camp; numbers only, nothing private."""
    camps = os.path.join(vault, mem.CAMPS_DIR) if mem.CAMPS_DIR else ""
    names = sorted(n for n in os.listdir(camps) if n.endswith(".md")) if camps and os.path.isdir(camps) else []
    if not names:
        return None, {}
    with open(os.path.join(camps, names[-1]), encoding="utf-8") as f:
        fields = mem.simple_fields(extract_frontmatter(f.read())[0])
    meters = {}
    for k, v in fields.items():
        try:
            meters[k] = int(v)
        except (TypeError, ValueError):
            pass
    return fields.get("week") or names[-1][:-3], meters


def goals(vault):
    """[(name, why)] from the "### N. Name: why" headings of the goals note."""
    path = os.path.join(vault, GOALS_FILE)
    if not GOALS_FILE or not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        body = extract_frontmatter(f.read())[1]
    return [(m.group(1), m.group(2)) for m in map(_GOAL.match, body.splitlines()) if m]


# ------------------------------------------------------------------ measures

def verdict(value, target):
    if value is None or not target:
        return ""
    ratio = value / target
    return "on track" if ratio >= 1 else ("close" if ratio >= 0.6 else "behind")


def _n(x):
    return "%g" % x


def measure(vault, today, data_dir=DATA_DIR, repo_list=None, measures=None):
    """[{goal, label, value, target, status, source}] for the configured measures."""
    t = targets(vault)
    cache = {}

    def once(key, fn):
        if key not in cache:
            cache[key] = fn()
        return cache[key]

    q_start = quarter_start(today)
    pace = min(1.0, (((today - q_start).days // 7) + 1) / 13.0)
    out = []
    for m in (MEASURES if measures is None else measures):
        src, paced, value = m.get("source"), False, None
        if src == "journal":
            value = journal_entries(vault, today)
        elif src == "habit":
            value = habit_days(vault, today, m.get("template", ""))
        elif src in ("releases", "commit_weeks"):
            rel_, weeks = once("builds", lambda: builds(today, repo_list))
            value, paced = (rel_ if src == "releases" else weeks), True
        elif src in ("applications_week", "applications_total", "applications_active"):
            total, active = once("apps", lambda: applications(vault))
            if src == "applications_week":
                value = once("apps_week", lambda: applications_last_week(total, today, data_dir))
            elif total is not None:
                value = total if src == "applications_total" else active
        elif src == "camp":
            week, meters = once("camp", lambda: camp_meters(vault))
            value = meters.get(m.get("meter", ""))
        else:
            continue
        target = t.get(m.get("target")) if m.get("target") else (5 if src == "camp" else None)
        judge = target * pace if (target and paced) else target
        out.append({"goal": m.get("goal", ""), "label": m.get("label", src), "value": value,
                    "target": target, "status": verdict(value, judge), "source": src})
    return out


def _fmt(m):
    if m["value"] is None:
        return "%s: no data yet" % m["label"]
    v = _n(m["value"])
    if m["target"]:
        v += ("/%s" if m["source"] == "camp" else " of %s") % _n(m["target"])
    return "%s %s%s" % (m["label"], v, " (%s)" % m["status"] if m["status"] else "")


# ------------------------------------------------------------------ outputs

def build_body(vault, today, now=None, data_dir=DATA_DIR, repo_list=None, measures=None):
    now = now or datetime.datetime.now()
    ms = measure(vault, today, data_dir, repo_list, measures)
    names = [g for g, _ in goals(vault)]
    names += [m["goal"] for m in ms if m["goal"] not in names]
    goals_link = os.path.splitext(os.path.basename(GOALS_FILE))[0] if GOALS_FILE else "Goals"
    lines = ["Weekly growth check. Numbers as of %s, from [[%s]] (change targets there)."
             % (now.strftime("%a %Y-%m-%d %H:%M"), goals_link), "", "**Scorecard**"]
    for g in names:
        mine = [_fmt(m) for m in ms if m["goal"] == g]
        lines.append("- **%s:** %s" % (g, " · ".join(mine) if mine else "no measure yet"))
    lines.append("")
    traits = mem.practices(vault)
    game = bool(GAME_DIR and CAMP_LINK)
    if traits:
        lines.append("**Traits**" + ((" (in %s; mark them in the camp)" % mem.GAME if mem.GAME else " (mark them in the camp)") if game else ""))
        lines += ["- %s: %s" % (n, w) if w else "- " + n for n, w in traits]
        lines.append("")
    stale = mem.stale_projects(vault, today)
    if stale:
        lines.append("**Projects**")
        for p in stale:
            lines.append("- %s: %s. Keep, change or kill?" % (p["name"], "no commit or status-log entry for %d days"
                                                             % p["idle"] if p["idle"] is not None
                                                             else "no commit or status-log entry yet"))
        lines.append("")
    lines += ["**Steps**",
              "1. Read the scorecard. Which one needs attention this week? If it needs an action, add a card."]
    if game:
        lines.append("2. Make this week's %scamp, and mark which traits came up: [open the camp](%s)."
                     % (mem.GAME + " " if mem.GAME else "", CAMP_LINK))
    else:
        lines.append("2. Did a trait come up this week? Write a line about it in the journal.")
    return "\n".join(lines) + "\n"


def _yaml(v):
    if v is None:
        return "null"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return _n(v)
    return json.dumps(str(v), ensure_ascii=False)


def quests_text(vault, today, now=None, data_dir=DATA_DIR, repo_list=None, measures=None):
    """The Main Quests note a growth game shows: goals plus every non-camp measure
    (the game reads its own camps)."""
    now = now or datetime.datetime.now()
    name = mem.GAME or "the growth game"
    lines = ["---", "type: " + (mem.GAME + " " if mem.GAME else "") + "Main Quests",
             "description: Generated by okf_scorecard.py for %s. Goals and targets come from the goals note; don't edit here." % name,
             "updated: " + _yaml(now.strftime("%Y-%m-%d %H:%M")), "goals:"]
    for name, sub in goals(vault):
        lines += ["  - name: " + _yaml(name), "    subtitle: " + _yaml(sub)]
    lines.append("measures:")
    for m in measure(vault, today, data_dir, repo_list, measures):
        if m["source"] == "camp":
            continue
        lines += ["  - goal: " + _yaml(m["goal"]), "    label: " + _yaml(m["label"]),
                  "    value: " + _yaml(m["value"]), "    target: " + _yaml(m["target"]),
                  "    status: " + _yaml(m["status"])]
    lines += ["---", "# Main Quests", "",
              "*Written by okf_scorecard.py on every daemon run. Change goals and targets in the goals note.*", ""]
    return "\n".join(lines)


def write_quests_note(vault=VAULT_PATH, today=None, now=None, data_dir=DATA_DIR, repo_list=None, measures=None):
    """Write the Main Quests note. Returns True if it changed. Skipped without a game
    folder or without goals."""
    if not QUESTS_FILE or not os.path.isdir(os.path.join(vault, GAME_DIR)) or not goals(vault):
        return False
    today = today or datetime.date.today()
    path = os.path.join(vault, QUESTS_FILE)
    text = quests_text(vault, today, now, data_dir, repo_list, measures)
    strip = lambda s: re.sub(r"(?m)^updated: .*$", "", s)
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            if strip(f.read()) == strip(text):
                return False
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return True


def write_card_template(vault=VAULT_PATH, today=None, now=None, data_dir=DATA_DIR, repo_list=None, measures=None):
    """Rewrite the weekly card template's body. Returns True if the file changed.
    The frontmatter is kept byte for byte; a missing template is left missing."""
    path = os.path.join(vault, TEMPLATE_FILE)
    if not os.path.isfile(path):
        return False
    today = today or datetime.date.today()
    with open(path, encoding="utf-8") as f:
        text = f.read()
    m = re.match(r"(---\r?\n.*?\r?\n---\r?\n)", text, re.DOTALL)
    if not m:
        return False
    body = build_body(vault, today, now, data_dir, repo_list, measures)
    # the time stamp changes every run; rewrite only when a number changed
    strip = lambda s: re.sub(r"Numbers as of [^,]*,", "", s)
    if strip(text[m.end():]) == strip(body):
        return False
    # an edit made meanwhile wins; the next run rewrites the body from fresh text
    return write_if_unchanged(path, text, m.group(1) + body)


if __name__ == "__main__":
    print("card: " + ("changed" if write_card_template() else "unchanged"))
    print("quests: " + ("changed" if write_quests_note() else "unchanged"))
