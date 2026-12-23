
import sqlite3
import time
import os
from pathlib import Path

DB_PATH = Path(__file__).parent / "crawler.db"
REFRESH_SECONDS = 3

def show_status():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("PRAGMA busy_timeout = 10000")

    try:
        counts = conn.execute("""
            SELECT
                download_status,
                COUNT(*)
            FROM scan_results
            WHERE status = 'FOUND'
            GROUP BY download_status
        """).fetchall()

        totals = dict(counts)

        active = conn.execute("""
            SELECT file_id, download_attempts
            FROM scan_results
            WHERE download_status = 'downloading'
            ORDER BY file_id
        """).fetchall()

        recent = conn.execute("""
            SELECT file_id, downloaded_path
            FROM scan_results
            WHERE download_status = 'completed'
            ORDER BY rowid DESC
            LIMIT 5
        """).fetchall()

        os.system("cls")

        print("=" * 55)
        print("             DOWNLOADER STATUS")
        print("=" * 55)

        print(f"Completed:   {totals.get('completed', 0)}")
        print(f"Downloading: {totals.get('downloading', 0)}")
        print(f"Pending:     {totals.get('pending', 0)}")
        print(f"Failed:      {totals.get('failed', 0)}")

        print("\nCurrently downloading:")
        if active:
            for file_id, attempts in active:
                print(f"  ID {file_id} | Attempt {attempts}")
        else:
            print("  No active downloads")

        print("\nMost recently completed:")
        if recent:
            for file_id, path in recent:
                print(f"  {file_id} | {path or 'Path unavailable'}")
        else:
            print("  No completed downloads yet")

        print("\nRefreshing every 3 seconds. Press Ctrl+C to exit.")

    finally:
        conn.close()

if __name__ == "__main__":
    try:
        while True:
            show_status()
            time.sleep(REFRESH_SECONDS)
    except KeyboardInterrupt:
        print("\nStatus monitor stopped.")
