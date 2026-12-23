
import sqlite3
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).parent
DB_PATH = ROOT / "crawler.db"

def main():
    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute("PRAGMA busy_timeout = 30000")

    try:
        columns = {
            row[1]
            for row in conn.execute("PRAGMA table_info(scan_results)")
        }

        required = {
            "file_id",
            "status",
            "download_status",
            "download_attempts",
            "download_error",
            "next_download_retry",
            "downloaded_path",
        }

        if not required.issubset(columns):
            print("Database is missing required downloader columns.")
            print("Run downloader.py once first.")
            return

        failed = conn.execute("""
            SELECT COUNT(*)
            FROM scan_results
            WHERE status = 'FOUND'
              AND download_status = 'failed'
        """).fetchone()[0]

        print(f"\nFailed downloads available for retry: {failed}")

        if failed == 0:
            print("Nothing to retry.")
            return

        confirm = input(
            "\nReset these records for another download attempt? (Y/N): "
        ).strip().upper()

        if confirm != "Y":
            print("No changes made.")
            return

        cursor = conn.execute("""
            UPDATE scan_results
            SET download_status = 'pending',
                download_attempts = 0,
                download_error = NULL,
                downloaded_path = NULL,
                next_download_retry = 0
            WHERE status = 'FOUND'
              AND download_status = 'failed'
        """)

        conn.commit()

        print(
            f"\nSuccessfully reset {cursor.rowcount} records."
        )
        print("They are now pending in the download queue.")
        print("\nRun this command to process them:")
        print("py .\\downloader.py")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
