import requests
import sqlite3
import time
import logging
from pathlib import Path
from datetime import datetime, timezone
from html.parser import HTMLParser

# ==========================================
# CONFIGURATION
# ==========================================

START_ID = 80000000
END_ID = 80000005

REQUEST_DELAY = 0.1

BASE_URL = "https://dl.bunkr.cr/file/{}"

ROOT = Path(__file__).parent
DB_PATH = ROOT / "crawler.db"
LOG_PATH = ROOT / "scanner.log"

# ==========================================
# LOGGING
# ==========================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH, encoding="utf-8"),
        logging.StreamHandler()
    ]
)

log = logging.getLogger("scanner")

# ==========================================
# DATABASE
# ==========================================

def initialize_database():
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS scan_results (
                file_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                http_status INTEGER,
                checked_at TEXT NOT NULL,
                url TEXT,
                error TEXT
            )
        """)

def already_checked(file_id):
    with sqlite3.connect(DB_PATH) as db:
        result = db.execute(
            "SELECT 1 FROM scan_results WHERE file_id = ?",
            (file_id,)
        ).fetchone()
        return result is not None

def save_result(file_id, status, http_status, url, error=None):
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
            INSERT OR REPLACE INTO scan_results
            (file_id, status, http_status, checked_at, url, error)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            file_id,
            status,
            http_status,
            datetime.now(timezone.utc).isoformat(),
            url,
            error
        ))

# ==========================================
# PAGE INSPECTION
# ==========================================

class DownloadLinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_download_link = False
        self.found = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("class"):
            classes = attrs["class"].lower()
            if "download" in classes:
                self.found = True

    def handle_data(self, data):
        if data.strip().lower() == "download":
            self.found = True

def check_file(session, file_id):
    url = BASE_URL.format(file_id)

    try:
        response = session.get(
            url,
            timeout=30,
            allow_redirects=True
        )

        if response.status_code == 404:
            return "NOT_FOUND", response.status_code, None

        if response.status_code != 200:
            return "ERROR", response.status_code, (
                f"HTTP {response.status_code}"
            )

        parser = DownloadLinkParser()
        parser.feed(response.text)

        if parser.found:
            return "FOUND", response.status_code, None

        return "NOT_FOUND", response.status_code, (
            "No download control detected"
        )

    except requests.RequestException as exc:
        return "ERROR", None, str(exc)

# ==========================================
# SCANNER
# ==========================================

def main():
    initialize_database()

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
    })

    found = 0
    missing = 0
    errors = 0
    skipped = 0

    log.info("Scanner started")
    log.info("Range: %08d - %08d", START_ID, END_ID)
    log.info("Request interval: %s seconds", REQUEST_DELAY)

    try:
        for number in range(START_ID, END_ID + 1):
            file_id = f"{number:08d}"

            if already_checked(file_id):
                skipped += 1
                continue

            status, http_status, error = check_file(
                session,
                file_id
            )

            save_result(
                file_id,
                status,
                http_status,
                BASE_URL.format(file_id),
                error
            )

            if status == "FOUND":
                found += 1
                log.info(
                    "FOUND     | ID: %s | HTTP: %s",
                    file_id,
                    http_status
                )

            elif status == "NOT_FOUND":
                missing += 1
                log.info(
                    "NOT FOUND | ID: %s | HTTP: %s",
                    file_id,
                    http_status
                )

            else:
                errors += 1
                log.warning(
                    "ERROR     | ID: %s | HTTP: %s | %s",
                    file_id,
                    http_status,
                    error
                )

            time.sleep(REQUEST_DELAY)

    except KeyboardInterrupt:
        log.info("Scanner stopped manually.")

    finally:
        session.close()

    log.info("=" * 45)
    log.info("SCAN SUMMARY")
    log.info("Found: %s", found)
    log.info("Not found: %s", missing)
    log.info("Errors: %s", errors)
    log.info("Previously checked/skipped: %s", skipped)
    log.info("Database: %s", DB_PATH)
    log.info("=" * 45)

if __name__ == "__main__":
    main()
