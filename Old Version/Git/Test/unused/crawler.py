import argparse
import sqlite3
import logging
import signal
import time
import requests
from datetime import datetime, timezone

DATABASE = "crawler_progress.db"
LOG_FILE = "crawler.log"
BASE_URL = "https://dl.bunkr.cr/file/{}"

running = True

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

def stop_handler(signum, frame):
    global running
    running = False
    print("\nStopping safely...")

signal.signal(signal.SIGINT, stop_handler)
signal.signal(signal.SIGTERM, stop_handler)

def database():
    conn = sqlite3.connect(DATABASE)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS progress (
            file_id INTEGER PRIMARY KEY,
            status TEXT NOT NULL,
            checked_at TEXT,
            details TEXT
        )
    """)
    conn.commit()
    return conn

def already_checked(conn, file_id):
    return conn.execute(
        "SELECT 1 FROM progress WHERE file_id = ?",
        (file_id,)
    ).fetchone() is not None

def record(conn, file_id, status, details=""):
    conn.execute("""
        INSERT OR REPLACE INTO progress
        (file_id, status, checked_at, details)
        VALUES (?, ?, ?, ?)
    """, (
        file_id,
        status,
        datetime.now(timezone.utc).isoformat(),
        details
    ))
    conn.commit()
    logging.info("%s | %s | %s", file_id, status, details)

def check_id(session, conn, file_id):
    try:
        response = session.get(
            BASE_URL.format(file_id),
            timeout=20,
            allow_redirects=True,
            stream=True
        )

        code = response.status_code
        response.close()

        if code == 200:
            status = "FOUND"
        elif code == 404:
            status = "NOT_FOUND"
        elif code == 429:
            status = "RATE_LIMITED"
        else:
            status = "HTTP_ERROR"

        record(conn, file_id, status, str(code))
        return status

    except requests.RequestException as error:
        record(conn, file_id, "ERROR", str(error))
        return "ERROR"

def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--delay", type=float, default=2)
    parser.add_argument("--resume", action="store_true")

    args = parser.parse_args()

    if args.start < 0 or args.end < args.start:
        parser.error("Invalid ID range")

    conn = database()
    session = requests.Session()

    found = 0
    checked = 0

    print(f"\nStarting range: {args.start} - {args.end}")
    print("Press CTRL+C to stop safely.\n")

    try:
        for file_id in range(args.start, args.end + 1):

            if not running:
                break

            if args.resume and already_checked(conn, file_id):
                continue

            status = check_id(session, conn, file_id)
            checked += 1

            if status == "FOUND":
                found += 1

            print(f"[{file_id}] {status}")

            if status == "RATE_LIMITED":
                print("Rate limit encountered. Stopping.")
                break

            time.sleep(max(1, args.delay))

    finally:
        conn.close()
        session.close()

    print("\nCrawler stopped.")
    print(f"New IDs checked: {checked}")
    print(f"Found: {found}")
    print(f"Database: {DATABASE}")
    print(f"Log: {LOG_FILE}")

if __name__ == "__main__":
    main()
