"""
Import a list of known, authorized Bunkr file IDs into the SQLite download queue.

Input: ids.txt, one numeric ID per line (blank lines and # comments are ignored).
This script does not discover or probe IDs on Bunkr.
"""
from pathlib import Path
import sqlite3
import re

ROOT = Path(__file__).resolve().parent
DB = ROOT / "crawler.db"
IDS_FILE = ROOT / "ids.txt"

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    file_id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    next_retry REAL NOT NULL DEFAULT 0,
    filename TEXT,
    saved_path TEXT,
    file_size INTEGER,
    last_error TEXT,
    discovered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_files_queue ON files(status, next_retry);
"""

def main():
    if not IDS_FILE.exists():
        IDS_FILE.write_text(
            "# Put one known, authorized numeric file ID on each line.\\n",
            encoding="utf-8"
        )
        print(f"Created {IDS_FILE}. Add IDs, then run this script again.")
        return

    ids = []
    invalid = []
    for line_no, raw in enumerate(IDS_FILE.read_text(encoding="utf-8-sig").splitlines(), 1):
        value = raw.strip()
        if not value or value.startswith("#"):
            continue
        if not re.fullmatch(r"\d{1,8}", value):
            invalid.append((line_no, value))
            continue
        ids.append(value.zfill(8))

    with sqlite3.connect(DB) as con:
        con.executescript(SCHEMA)
        before = con.total_changes
        con.executemany(
            "INSERT OR IGNORE INTO files(file_id, status) VALUES (?, 'pending')",
            [(file_id,) for file_id in ids]
        )
        added = con.total_changes - before
        total = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        pending = con.execute(
            "SELECT COUNT(*) FROM files WHERE status='pending'"
        ).fetchone()[0]

    print(f"IDs read: {len(ids)}")
    print(f"New queue entries: {added}")
    print(f"Total database entries: {total}")
    print(f"Currently pending: {pending}")
    if invalid:
        print("\\nSkipped invalid lines:")
        for line_no, value in invalid:
            print(f"  Line {line_no}: {value!r}")

if __name__ == "__main__":
    main()
