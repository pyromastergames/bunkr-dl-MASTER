
import sqlite3
import time
import os
from pathlib import Path

DB_PATH = Path(__file__).parent / "crawler.db"
REFRESH_SECONDS = 2
BAR_WIDTH = 24


def format_mb(value):
    return f"{value / (1024 * 1024):.2f}"


def make_bar(percent):
    filled = int(BAR_WIDTH * percent / 100)
    return "[" + "#" * filled + "-" * (BAR_WIDTH - filled) + "]"


def show_status():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 10000")

    try:
        totals = conn.execute("""
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN download_status='pending'
                    THEN 1 ELSE 0 END) AS pending,
                SUM(CASE WHEN download_status='downloading'
                    THEN 1 ELSE 0 END) AS downloading,
                SUM(CASE WHEN download_status='completed'
                    THEN 1 ELSE 0 END) AS completed,
                SUM(CASE WHEN download_status='failed'
                    THEN 1 ELSE 0 END) AS failed
            FROM scan_results
            WHERE status='FOUND'
        """).fetchone()

        active = conn.execute("""
            SELECT
                file_id,
                download_attempts,
                progress_bytes,
                progress_total_bytes
            FROM scan_results
            WHERE status='FOUND'
              AND download_status='downloading'
            ORDER BY file_id
        """).fetchall()

        recent = conn.execute("""
            SELECT file_id, downloaded_path
            FROM scan_results
            WHERE download_status='completed'
            ORDER BY rowid DESC
            LIMIT 5
        """).fetchall()

        os.system("cls")

        print("=" * 65)
        print("                    DOWNLOADER STATUS")
        print("=" * 65)

        print(f"Total found:  {totals['total'] or 0}")
        print(f"Completed:    {totals['completed'] or 0}")
        print(f"Downloading:  {totals['downloading'] or 0}")
        print(f"Pending:      {totals['pending'] or 0}")
        print(f"Failed:       {totals['failed'] or 0}")

        print("\n" + "-" * 65)
        print("ACTIVE DOWNLOADS")
        print("-" * 65)

        if active:
            for item in active:
                received = item["progress_bytes"] or 0
                total = item["progress_total_bytes"] or 0

                if total > 0:
                    percent = min(100, received / total * 100)
                    bar = make_bar(percent)

                    progress = (
                        f"{format_mb(received)} / "
                        f"{format_mb(total)} MB "
                        f"({percent:.1f}%)"
                    )
                else:
                    percent = 0
                    bar = make_bar(0)

                    progress = (
                        f"{format_mb(received)} MB "
                        "(total size unknown)"
                    )

                print(
                    f"\nID: {item['file_id']} "
                    f"| Attempt: {item['download_attempts']}"
                )
                print(f"{bar} {progress}")

        else:
            print("No active downloads.")

        print("\n" + "-" * 65)
        print("RECENTLY COMPLETED")
        print("-" * 65)

        if recent:
            for item in recent:
                print(
                    f"{item['file_id']} | "
                    f"{item['downloaded_path'] or 'Path unavailable'}"
                )
        else:
            print("No completed downloads yet.")

        print("\n" + "=" * 65)
        print(
            f"Refreshing every {REFRESH_SECONDS} seconds. "
            "Press Ctrl+C to exit."
        )

    finally:
        conn.close()


if __name__ == "__main__":
    try:
        while True:
            show_status()
            time.sleep(REFRESH_SECONDS)

    except KeyboardInterrupt:
        print("\nStatus monitor stopped.")
