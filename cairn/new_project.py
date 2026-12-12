#!/usr/bin/env python3
"""Start a coding project from templates/project and register it in the vault.

  python3 cairn/new_project.py "My Game" "a small roguelike about tides"

1. Copies templates/project to <projects_dir>/<slug> (config "projects_dir",
   default ~/Code) and fills the project name into AGENTS.md and docs/brief.md.
2. Runs `git init` and makes the first commit.
3. Writes one pointer note in the vault, Wiki/1-Projects/<Name>/<Name>.md: the why,
   decisions and a status log. Specs, code and tests stay in the repo, so the vault
   stays lean while the indexer still knows every project.

Inside the repo the brief (docs/brief.md) comes first, then spec (specs/) -> failing tests (tests/) -> code (src/);
experiments/ is the untested scratch zone and src/ never imports from it.
"""
import datetime
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from okf_common import VAULT_PATH, cfg  # noqa: E402

TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates", "project")


def slugify(name):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "", name.lower().replace(" ", "-"))).strip("-")


def new_project(name, desc="", projects_dir=None, vault=VAULT_PATH, today=None, git=True):
    """Returns (repo path, note path or ""). Raises FileExistsError if the repo exists."""
    today = (today or datetime.date.today()).isoformat()
    desc = desc or "<fill in: one-line description>"
    projects_dir = os.path.expanduser(projects_dir or cfg("projects_dir"))
    slug = slugify(name)
    if not slug:
        raise ValueError("the name needs at least one letter or digit")
    dest = os.path.join(projects_dir, slug)
    if os.path.exists(dest):
        raise FileExistsError(dest)
    shutil.copytree(TEMPLATE, dest)
    for named in ("AGENTS.md", os.path.join("docs", "brief.md")):
        path = os.path.join(dest, named)
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text.replace("<PROJECT NAME>", name))
    if git:
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "Scaffold %s from Cairn's project template" % name]):
            subprocess.run(["git", "-C", dest] + args, check=True)
    note = ""
    if vault and os.path.isdir(vault):
        note_dir = os.path.join(vault, "Wiki", "1-Projects", name)
        note = os.path.join(note_dir, name + ".md")
        if not os.path.exists(note):
            os.makedirs(note_dir, exist_ok=True)
            shown = dest.replace(os.path.expanduser("~"), "~", 1)
            with open(note, "w", encoding="utf-8") as fh:
                fh.write("---\ntype: Project\ndescription: %s\ntags: [project, active]\nrepo: %s\nstarted: %s\n---\n\n"
                         "# %s\n\n> **Repo:** `%s`: specs, code and tests live there. This note holds the why, "
                         "decisions and status. The brief is `docs/brief.md` in the repo.\n\n## Goal\n\n%s\n\n## Status log\n\n- %s: scaffolded from the "
                         "project template.\n" % (desc.replace(": ", " - "), shown, today, name, shown, desc, today))
    return dest, note


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    try:
        repo, note = new_project(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "")
    except (FileExistsError, ValueError) as e:
        print("ERROR: %s" % e)
        sys.exit(1)
    print("Created: %s" % repo)
    if note:
        print("Vault note: %s" % os.path.relpath(note, VAULT_PATH))
    print("Next: fill in docs/brief.md (problem, goal, journeys, riskiest assumption, kill criteria),\n"
          "then AGENTS.md (stack and conventions), and pick a CI block in .github/workflows/ci.yml")
