import os
import glob
import json
import hashlib
import datetime
import re
import time
import yaml
import subprocess
import sqlite3

from okf_common import (VAULT_PATH, DATA_DIR, cairn_health, load_env, extract_frontmatter, write_if_unchanged, strip_data_uris,
                        ask_claude, ai_ready, AI_UNAVAILABLE, cfg)
import okf_memory
import okf_scorecard
import okf_vectors

load_env()

if not ai_ready():
    print("Warning: %s. Running in mechanical mode "
          "(coverage/FTS/asset indexing only, no AI descriptions)." % AI_UNAVAILABLE)

# Descriptions come from Claude Haiku on your own subscription (okf_common.ask_claude),
# never a paid API. Without a token the daemon runs mechanically (index only).
# Each call is a CLI run of several seconds and counts against the subscription's
# usage limit, so a run makes at most this many; the rest are retried next run.
MAX_AI_CALLS_PER_RUN = 40
_ai_calls = 0

# VAULT_PATH and DATA_DIR come from okf_common (env-overridable). Derived indexes
# live outside the vault: they are regenerable and per-machine, and cloud sync
# would copy 100MB+ of them to every device.
DB_FILE = os.path.join(DATA_DIR, 'okf_brain.db')
SYSTEM_DIR = os.path.join(VAULT_PATH, *cfg("system_dir").split("/"))  # generated files
LOG_FILE = os.path.join(SYSTEM_DIR, 'log.md')

EXCLUDED_DIRS = set(cfg("index", "exclude_dirs"))
EXCLUDED_FILES = set(cfg("index", "exclude_files"))
ROOT_INSTRUCTIONS = {'AGENTS.md', 'CLAUDE.md', 'GEMINI.md'}

# Non-Markdown files that can't hold YAML frontmatter get sidecar metadata in the
# DB only (searchable by filename via FTS, listed in directory indexes).
ASSET_TYPES = {
    '.png': 'Image', '.jpg': 'Image', '.jpeg': 'Image', '.gif': 'Image',
    '.webp': 'Image', '.svg': 'Image', '.heic': 'Image',
    '.pdf': 'PDF', '.xlsx': 'Spreadsheet', '.xls': 'Spreadsheet', '.numbers': 'Spreadsheet',
    '.csv': 'Data', '.tsv': 'Data', '.json': 'Data',
    '.canvas': 'Canvas', '.base': 'Base',
    '.docx': 'Document', '.pptx': 'Presentation',
    '.mp3': 'Audio', '.m4a': 'Audio', '.wav': 'Audio',
    '.mp4': 'Video', '.mov': 'Video',
}

SYSTEM_PROMPT = """
You are an OKF (Open Knowledge Format) classifier. Your job is to read a Markdown document and output ONLY a YAML block (no code fences).
Do NOT output the document body.

Required YAML fields:
- type: A short string identifying the kind of concept (e.g., Project, Resource, Reference, Area, Meeting Notes, Journal, Playbook).
- description: A single-sentence summary of the document.

You may also include 'tags' if relevant. Do NOT wrap your output in ```yaml code blocks. Just output the raw YAML.
"""

def init_db():
    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    conn = sqlite3.connect(DB_FILE, timeout=30)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS files (
            filepath TEXT PRIMARY KEY,
            content_hash TEXT,
            mtime REAL,
            type TEXT,
            description TEXT,
            tags TEXT,
            last_updated TEXT
        )
    ''')
    # Full-text search index over file bodies (keyword search for AI agents, near-zero token cost)
    c.execute('''
        CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5(
            filepath UNINDEXED, title, body, tokenize='porter unicode61'
        )
    ''')
    conn.commit()
    return conn

def upsert_fts(c, rel_path, body):
    title = os.path.splitext(os.path.basename(rel_path))[0]
    c.execute("DELETE FROM files_fts WHERE filepath = ?", (rel_path,))
    c.execute("INSERT INTO files_fts (filepath, title, body) VALUES (?, ?, ?)",
              (rel_path, title, strip_data_uris(body)))

def get_body_hash(text):
    return hashlib.md5(text.encode('utf-8')).hexdigest()

def _clean_yaml_output(out):
    out = out.strip()
    if out.startswith("```yaml"):
        out = out[7:]
    if out.startswith("```"):
        out = out[3:]
    if out.endswith("```"):
        out = out[:-3]
    out = out.strip()
    if out.startswith("---"):
        out = out[3:].strip()
    if out.endswith("---"):
        out = out[:-3].strip()
    return out


def generate_frontmatter(body):
    """Raw YAML string from Claude, or None (caller stores the RETRY sentinel,
    so the note is tried again next run)."""
    global _ai_calls
    if _ai_calls >= MAX_AI_CALLS_PER_RUN:
        return None
    _ai_calls += 1
    # Truncate huge files: the first 10,000 chars are enough to describe them.
    out = ask_claude(SYSTEM_PROMPT, "Document:\n\n" + strip_data_uris(body)[:10000])
    return _clean_yaml_output(out) if out else None

def is_card_dir(dirpath):
    """Bases kanban card folder: '<Board>/' with '<Board>.base' beside it (moved up
    out of the folder 2026-10-18 so it's easy to open) or inside it (the layout the
    Kanban to Bases plugin creates). Same test as vault_guard.is_card_dir."""
    name = os.path.basename(os.path.normpath(dirpath)) + '.base'
    return (os.path.isfile(os.path.join(os.path.dirname(os.path.normpath(dirpath)), name))
            or os.path.isfile(os.path.join(dirpath, name)))

def in_card_dir(filepath):
    """True for any note inside a board's card folder, including its subfolders
    (the plugin's Archive/ and Repeats/, Repeats/Stopped/). Before 2026-12-08
    only the top folder counted, so archived cards and repeat notes got AI
    frontmatter written into them."""
    d = os.path.dirname(os.path.abspath(filepath))
    root = os.path.abspath(VAULT_PATH)
    while d.startswith(root) and d != root:
        if is_card_dir(d):
            return True
        d = os.path.dirname(d)
    return False

def process_file(filepath, conn):
    mtime = os.path.getmtime(filepath)
    rel_path = os.path.relpath(filepath, VAULT_PATH)
    
    c = conn.cursor()
    c.execute("SELECT mtime, content_hash FROM files WHERE filepath = ?", (rel_path,))
    row = c.fetchone()
    
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
        
    fm_text, body = extract_frontmatter(content)
    current_hash = get_body_hash(body)
    
    if row:
        cached_mtime, cached_hash = row
        # If hash is the same, no need to update
        if cached_hash == current_hash:
            # If mtime differs but hash is same, just update mtime
            if cached_mtime != mtime:
                c.execute("UPDATE files SET mtime = ? WHERE filepath = ?", (mtime, rel_path))
            # Self-heal: ensure the FTS row exists even when metadata is current
            if not c.execute("SELECT 1 FROM files_fts WHERE filepath = ?", (rel_path,)).fetchone():
                upsert_fts(c, rel_path, body)
            conn.commit()
            return False, False
            
    # Protect specialized plugin files from being AI summarized
    try:
        existing_fm = yaml.safe_load(fm_text) if fm_text else {}
        if not isinstance(existing_fm, dict):
            existing_fm = {}
    except yaml.YAMLError:
        existing_fm = {}
        
    if existing_fm and any(isinstance(k, str) and k.endswith('-plugin') for k in existing_fm.keys()):
        # Index plugin files (e.g. Kanban boards) for coverage/FTS, but never AI-summarize them
        now = datetime.datetime.utcnow().isoformat() + "Z"
        tags_val = existing_fm.get('tags', [])
        tags_json = json.dumps(tags_val if isinstance(tags_val, list) else [])
        c.execute('''
            INSERT INTO files (filepath, content_hash, mtime, type, description, tags, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(filepath) DO UPDATE SET
                content_hash=excluded.content_hash, mtime=excluded.mtime,
                type=excluded.type, last_updated=excluded.last_updated
        ''', (rel_path, current_hash, mtime, 'Plugin File', '', tags_json, now))
        upsert_fts(c, rel_path, body)
        conn.commit()
        return False, False

    # Bases kanban cards (2026-10-18): one note per card, in "<Board>/" beside
    # "<Board>.base". Same contract as the old board files — searchable,
    # never AI-summarized, never rewritten (a write-back would hit ~1,200 cards and
    # fight the cron jobs that move them).
    if in_card_dir(filepath):
        now = datetime.datetime.utcnow().isoformat() + "Z"
        tags_val = existing_fm.get('tags') or []
        board = existing_fm.get('board') or existing_fm.get('repeat_board') or ''
        column = existing_fm.get('status') or (
            'repeat ' + str(existing_fm['repeat']) if existing_fm.get('repeat') else '')
        c.execute('''
            INSERT INTO files (filepath, content_hash, mtime, type, description, tags, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(filepath) DO UPDATE SET
                content_hash=excluded.content_hash, mtime=excluded.mtime,
                type=excluded.type, description=excluded.description,
                last_updated=excluded.last_updated
        ''', (rel_path, current_hash, mtime, 'Kanban Card',
              f"{board} / {column}",
              json.dumps(tags_val if isinstance(tags_val, list) else []), now))
        upsert_fts(c, rel_path, os.path.splitext(os.path.basename(filepath))[0] + "\n" + body)
        conn.commit()
        return False, False

    now = datetime.datetime.utcnow().isoformat() + "Z"

    # ADOPT: if the file already carries complete frontmatter (human- or
    # AI-written), it is the canonical metadata. No API call, no rewrite.
    if existing_fm.get('type') and existing_fm.get('description'):
        tags_val = existing_fm.get('tags', [])
        if isinstance(tags_val, str):
            tags_val = [t.strip() for t in tags_val.split(',') if t.strip()]
        c.execute('''
            INSERT INTO files (filepath, content_hash, mtime, type, description, tags, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(filepath) DO UPDATE SET
                content_hash=excluded.content_hash, mtime=excluded.mtime,
                type=excluded.type, description=excluded.description,
                tags=excluded.tags, last_updated=excluded.last_updated
        ''', (rel_path, current_hash, mtime, str(existing_fm['type']),
              str(existing_fm['description']), json.dumps(tags_val), now))
        upsert_fts(c, rel_path, body)
        conn.commit()
        print(f"  [{rel_path}] Adopted existing frontmatter (no API call).")
        return True, False

    print(f"  [{rel_path}] Needs analysis. Generating...")
    new_fm_str = generate_frontmatter(body)

    new_type = "Unknown"
    new_desc = ""
    new_tags = []
    parsed_ok = False

    if new_fm_str:
        try:
            new_fm = yaml.safe_load(new_fm_str)
            if isinstance(new_fm, dict):
                new_type = new_fm.get('type', 'Unknown')
                new_desc = new_fm.get('description', '')
                tags_val = new_fm.get('tags', [])
                if isinstance(tags_val, str):
                    new_tags = [t.strip() for t in tags_val.split(',') if t.strip()]
                elif isinstance(tags_val, list):
                    new_tags = tags_val
                parsed_ok = bool(new_desc)
        except Exception:
            pass

    # WRITE-BACK: frontmatter in the file is the canonical, portable copy of
    # this metadata; the DB is just a derived index. Merge (never drop) any
    # keys the file already had. Body bytes are untouched, so the body hash
    # stays stable and this write does not trigger reprocessing.
    if parsed_ok:
        merged = dict(existing_fm)
        merged['type'] = new_type
        merged['description'] = new_desc
        old_tags = merged.get('tags', [])
        if isinstance(old_tags, str):
            old_tags = [t.strip() for t in old_tags.split(',') if t.strip()]
        merged['tags'] = sorted(set((old_tags or []) + new_tags))
        try:
            fm_yaml = yaml.safe_dump(merged, sort_keys=False, allow_unicode=True,
                                     default_flow_style=False)
            # The AI call takes seconds; you may have edited the note in
            # Obsidian meanwhile. Only write if the file still holds exactly
            # what we read, otherwise your edit would be overwritten.
            if write_if_unchanged(filepath, content, f"---\n{fm_yaml}---\n{body}"):
                mtime = os.path.getmtime(filepath)
            else:
                print("      File changed during analysis; skipped write-back, will retry.")
                parsed_ok = False
        except Exception as e:
            print(f"      Write-back failed (DB still updated): {e}")

    # BUGFIX: if AI generation failed, store a sentinel hash so the file is
    # retried on the next run instead of being cached as 'Unknown' forever.
    stored_hash = current_hash if parsed_ok else "RETRY"

    c.execute('''
        INSERT INTO files (filepath, content_hash, mtime, type, description, tags, last_updated)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(filepath) DO UPDATE SET
            content_hash=excluded.content_hash,
            mtime=excluded.mtime,
            type=excluded.type,
            description=excluded.description,
            tags=excluded.tags,
            last_updated=excluded.last_updated
    ''', (rel_path, stored_hash, mtime, new_type, new_desc, json.dumps(new_tags), now))
    upsert_fts(c, rel_path, body)
    conn.commit()

    time.sleep(4)  # pace subscription use between AI calls
    return True, True

def rebuild_master_index(conn):
    """Single vault-root index.md: every file, grouped by folder, one line each.
    Replaces the old per-folder index.md files (removed 2026-07-15 as duplicative
    with the DB — this file is the human-browsable view, the DB is for queries)."""
    c = conn.cursor()
    rows = c.execute("SELECT filepath, type, description FROM files ORDER BY filepath").fetchall()

    sections = {}
    card_counts = {}
    for rel_path, t_val, d_val in rows:
        folder = os.path.dirname(rel_path) or '(root)'
        if t_val == 'Kanban Card':
            # one line per board, not one per card — the .base row links the board
            card_counts[folder] = card_counts.get(folder, 0) + 1
            continue
        fname = os.path.basename(rel_path)
        link = os.path.splitext(fname)[0] if fname.endswith('.md') else fname
        sections.setdefault(folder, []).append(
            f"| [[{link}]] | {t_val or ''} | {d_val or ''} |")
    for folder, n in card_counts.items():
        sections.setdefault(folder, []).append(
            f"| {n} card notes | Kanban Card | Bases kanban cards; open the .base to browse |")

    # A map first (folder and entry count), so an agent reads one screen and then
    # only the section it needs: the full file is ~18k tokens (2026-12-09).
    parts = ["# Master Index",
             "",
             "> Auto-generated by `AI/Scripts/okf_daemon.py` — do not hand-edit.",
             "> Don't read this whole file: pick a folder from the map, then read that section.",
             "> For search, query `~/Library/Application Support/okf/okf_brain.db` (see AGENTS.md).",
             "",
             "## Map",
             ""]
    parts.extend(f"- {folder} ({len(sections[folder])})" for folder in sorted(sections))
    parts.append("")
    for folder in sorted(sections):
        parts.append(f"## {folder}")
        parts.append("")
        parts.append("| Concept | Type | Description |")
        parts.append("|---|---|---|")
        parts.extend(sorted(sections[folder]))
        parts.append("")

    os.makedirs(SYSTEM_DIR, exist_ok=True)
    index_path = os.path.join(SYSTEM_DIR, 'index.md')
    with open(index_path, 'w', encoding='utf-8') as file:
        file.write("\n".join(parts))

    print(f"  Rebuilt master index ({len(rows)} entries).")

def process_asset(filepath, conn):
    """Index non-Markdown files (images, spreadsheets, PDFs, canvases...) that
    can't hold YAML frontmatter. Metadata lives in the DB only; the FTS row is
    title-only so assets are findable by filename search."""
    rel_path = os.path.relpath(filepath, VAULT_PATH)
    mtime = os.path.getmtime(filepath)
    size = os.path.getsize(filepath)
    sig = f"{mtime}:{size}"

    c = conn.cursor()
    row = c.execute("SELECT content_hash FROM files WHERE filepath = ?", (rel_path,)).fetchone()
    if row and row[0] == sig:
        return False

    kind = ASSET_TYPES[os.path.splitext(filepath)[1].lower()]
    desc = f"{kind} file ({size / 1024:.0f} KB). Binary/asset — open directly if needed."
    now = datetime.datetime.utcnow().isoformat() + "Z"
    c.execute('''
        INSERT INTO files (filepath, content_hash, mtime, type, description, tags, last_updated)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(filepath) DO UPDATE SET
            content_hash=excluded.content_hash, mtime=excluded.mtime,
            type=excluded.type, description=excluded.description,
            last_updated=excluded.last_updated
    ''', (rel_path, sig, mtime, f"Asset: {kind}", desc, json.dumps([]), now))
    upsert_fts(c, rel_path, '')
    conn.commit()
    return True


def cleanup_orphans(conn, valid_files):
    c = conn.cursor()
    c.execute("SELECT filepath FROM files")
    db_files = set(row[0] for row in c.fetchall())
    
    orphans = db_files - valid_files
    for orphan in orphans:
        c.execute("DELETE FROM files WHERE filepath = ?", (orphan,))
        c.execute("DELETE FROM files_fts WHERE filepath = ?", (orphan,))
        print(f"  [Cleanup] Removed orphaned DB record: {orphan}")
        
    if orphans:
        conn.commit()
    return orphans

def update_log(processed_files):
    if not processed_files: return
    os.makedirs(SYSTEM_DIR, exist_ok=True)
    log_content = ""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    if len(processed_files) > 10:
        log_content += f"- [{now}] Batch analyzed {len(processed_files)} files (Zero-Touch).\n"
    else:
        for f in processed_files:
            log_content += f"- [{now}] AI Analyzed (Zero-Touch): [[{os.path.splitext(os.path.basename(f))[0]}]]\n"
            
    existing = ""
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, 'r', encoding='utf-8') as f:
            existing = f.read()
            
    with open(LOG_FILE, 'w', encoding='utf-8') as f:
        f.write("# OKF Global Log\n\n" + log_content + existing.replace("# OKF Global Log\n\n", ""))
        
    # Rotate log if it gets too large
    lines = existing.split('\n')
    if len(lines) > 200:
        archive_path = os.path.join(SYSTEM_DIR, 'log_archive.md')
        active_lines = lines[:100]
        archived_lines = lines[100:]
        
        with open(LOG_FILE, 'w', encoding='utf-8') as f:
            f.write("# OKF Global Log\n\n" + "\n".join(active_lines))
            
        with open(archive_path, 'a', encoding='utf-8') as f:
            f.write("\n".join(archived_lines) + "\n")
            
        print("  Rotated log.md -> log_archive.md")

def stamp_last_run(health=None):
    """Keep '> last_run:' and '> health:' lines at the top of log.md so agents can
    check index and memory freshness in two lines."""
    header = "# OKF Global Log\n\n"
    stamp = f"> last_run: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
    if health:
        stamp += health + "\n"
    stamp += "\n"
    existing = ""
    os.makedirs(SYSTEM_DIR, exist_ok=True)
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, 'r', encoding='utf-8') as f:
            existing = f.read()
    body = existing.replace(header, "")
    body = re.sub(r'^> (last_run|health):.*\n', '', body, flags=re.MULTILINE).lstrip('\n')
    with open(LOG_FILE, 'w', encoding='utf-8') as f:
        f.write(header + stamp + body)


def ai_mode():
    return "claude subscription" if ai_ready() else "mechanical (no token)"


def main():
    print("Starting OKF Zero-Touch Daemon...")
    try:
        import init as cairn_init
    except ImportError:  # installed in a vault: init.py and the templates stay in the checkout
        cairn_init = None
        print("  system file check skipped: installed copy (run init.py from the Cairn checkout)")
    try:
        for rel in (cairn_init.restore_system_files(VAULT_PATH) if cairn_init else []):
            print(f"  restored missing system file from the templates: {rel}")
    except Exception as e:  # a missing template must never stop indexing
        print(f"  system file check failed: {e}")
    conn = init_db()
    
    modified_dirs = set()
    fm_updated_files = []
    valid_files = set()
    
    for root, dirs, files in os.walk(VAULT_PATH):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in EXCLUDED_DIRS
                   and not d.endswith('.app')]

        for file in files:
            if file in EXCLUDED_FILES:
                continue
            filepath = os.path.join(root, file)
            rel_path = os.path.relpath(filepath, VAULT_PATH)
            ext = os.path.splitext(file)[1].lower()

            if file.endswith('.md'):
                if file in ('index.md', 'log.md', 'log_archive.md'):
                    continue
                if root == VAULT_PATH and file in ROOT_INSTRUCTIONS:
                    continue  # agents read these directly; never AI-describe instructions
                valid_files.add(rel_path)
                try:
                    changed, fm_updated = process_file(filepath, conn)
                    if changed:
                        modified_dirs.add(root)
                    if fm_updated:
                        fm_updated_files.append(filepath)
                except Exception as e:
                    print(f"  [{rel_path}] Failed to process: {e}")
            elif ext in ASSET_TYPES:
                valid_files.add(rel_path)
                try:
                    if process_asset(filepath, conn):
                        modified_dirs.add(root)
                except Exception as e:
                    print(f"  [{rel_path}] Failed to index asset: {e}")
                
    # Cleanup orphans
    orphans = cleanup_orphans(conn, valid_files)

    if fm_updated_files:
        update_log(fm_updated_files)

    rebuild_master_index(conn)

    try:
        stale = okf_memory.write_now()
        try:
            vectors = okf_vectors.health(DB_FILE)
        except Exception as e:  # never let the optional part break the health line
            vectors = "vectors check failed (%s)" % type(e).__name__
        try:
            import okf_budget
            budget = okf_budget.health_part(okf_budget.write_current())
        except Exception as e:  # a broken budget note never breaks the health line
            print(f"  context budget failed: {e}")
            budget = "context budget failed"
        health = okf_memory.health_line(stale, ai_mode(), okf_memory.sync_status(), vectors,
                                        cairn_health(), budget)
    except Exception as e:
        print(f"  now.md failed: {e}")
        health = f"> health: now.md failed ({type(e).__name__}) · descriptions {ai_mode()}"
    try:
        # the weekly Review Growth card copies this template's body
        if okf_scorecard.write_card_template():
            print("  Review Growth card template refreshed.")
        if okf_scorecard.write_quests_note():
            print("  Main Quests note refreshed.")
    except Exception as e:
        print(f"  scorecard failed: {e}")
    stamp_last_run(health)
    conn.close()

    print("OKF Zero-Touch Daemon finished.")

if __name__ == '__main__':
    main()
