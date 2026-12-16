"""One-shot / rerunnable backfill for okf_brain.db.

1. Ensures every .md file in the vault has a row in `files` (missing rows get
   content_hash='RETRY' so okf_daemon.py AI-analyzes them on its next run).
2. Builds/refreshes the `files_fts` FTS5 full-text index from file bodies.
3. Resets rows stuck as type='Unknown' or empty description to be retried.
4. Skips cloud-evicted (unreadable) files gracefully and reports them.

Safe to run repeatedly, and safe to run while okf_daemon.py is running
(short per-file transactions, 30s busy timeout). No API calls, no tokens.
"""
import os
import re
import sys
import json
import hashlib
import datetime
import sqlite3

from okf_common import VAULT_PATH, DATA_DIR, extract_frontmatter, cfg, strip_data_uris, ROOT_INSTRUCTIONS

# Derived indexes live outside the vault (see okf_common.py).
DB_FILE = os.path.join(DATA_DIR, 'okf_brain.db')

EXCLUDED_DIRS = set(cfg("index", "exclude_dirs")) | {'site-packages'}
EXCLUDED_FILES = set(cfg("index", "exclude_files"))


def extract_body(content):
    # Same parser as the daemon, so both compute identical body hashes.
    return extract_frontmatter(content)[1]


def main():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    c = conn.cursor()
    c.execute('''
        CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5(
            filepath UNINDEXED, title, body, tokenize='porter unicode61'
        )
    ''')
    conn.commit()

    stats = {'seen': 0, 'fts_indexed': 0, 'rows_added': 0, 'unreadable': []}

    for root, dirs, files in os.walk(VAULT_PATH):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in EXCLUDED_DIRS]
        for fname in files:
            if not fname.endswith('.md') or fname in EXCLUDED_FILES:
                continue
            if fname in ('index.md', 'log.md', 'log_archive.md'):
                continue
            if root == VAULT_PATH and fname in ROOT_INSTRUCTIONS:
                continue  # rules files: agents read them directly, never indexed
            fpath = os.path.join(root, fname)
            rel_path = os.path.relpath(fpath, VAULT_PATH)
            stats['seen'] += 1
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    content = f.read()
            except OSError as e:
                stats['unreadable'].append(rel_path)
                continue

            body = extract_body(content)
            body_hash = hashlib.md5(body.encode('utf-8')).hexdigest()
            title = os.path.splitext(fname)[0]

            # Ensure metadata row exists; RETRY hash => daemon analyzes it next run
            if not c.execute("SELECT 1 FROM files WHERE filepath = ?", (rel_path,)).fetchone():
                now = datetime.datetime.utcnow().isoformat() + "Z"
                c.execute(
                    "INSERT INTO files VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (rel_path, 'RETRY', os.path.getmtime(fpath), 'Unknown', '', json.dumps([]), now)
                )
                stats['rows_added'] += 1

            # Refresh FTS row
            c.execute("DELETE FROM files_fts WHERE filepath = ?", (rel_path,))
            c.execute("INSERT INTO files_fts (filepath, title, body) VALUES (?, ?, ?)",
                      (rel_path, title, strip_data_uris(body)))
            stats['fts_indexed'] += 1
            conn.commit()

    # Reset rows stuck as Unknown/empty so the daemon retries them
    c.execute("""UPDATE files SET content_hash = 'RETRY'
                 WHERE (type = 'Unknown' OR description = '')
                 AND type != 'Plugin File' AND content_hash != 'RETRY'""")
    reset = c.rowcount
    conn.commit()
    conn.close()

    print(f"Vault .md files seen:    {stats['seen']}")
    print(f"FTS rows indexed:        {stats['fts_indexed']}")
    print(f"Metadata rows added:     {stats['rows_added']}")
    print(f"Stale rows reset:        {reset}")
    if stats['unreadable']:
        print(f"Unreadable (iCloud-evicted, run again after 'Keep Downloaded'): {len(stats['unreadable'])}")
        for p in stats['unreadable'][:20]:
            print(f"  - {p}")


if __name__ == '__main__':
    main()
