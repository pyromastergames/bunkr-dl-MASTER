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

#Ranges larger than 100000 (One Hundred
#Thousand) may result in significant database
#size and will take time to resolve. It may
#look like it is not doing anything while it
#is initializing the database. To work around
#this simply use smaller ranges.
#RANGE START - Insert number
START_ID = 
#RANGE END - Insert number
END_ID = 

#Adjust worker count here. Setting this value
#too high may result in significant system
#resource usage. Recommended max is 5.
MAX_WORKERS = 1

#Change delay to avoid network flagging and bottlenecks
#WARNING: Setting this value too high could
#result in a adverse consequences. If you do not own
#the domain you are probing, continue at your own risk.
REQUEST_DELAY = 1

#This was designed for "https://dl.bunkr.cr/file/{}".
#If this is the site you intend to scrape, copy/paste
#the url into the quotes below. This action is meant
#to be an intentional filter to avoid incidental
#scraping of a domain you do not own. Do so at your
#own risk.
BASE_URL = ""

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

def get_checked_ids():
    with sqlite3.connect(DB_PATH) as db:
        return {
            row[0]
            for row in db.execute(
                "SELECT file_id FROM scan_results"
            )
        }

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
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

thread_local = threading.local()


def get_session():
    if not hasattr(thread_local, "session"):
        thread_local.session = requests.Session()
        thread_local.session.headers.update({
            "User-Agent": "Mozilla/5.0"
        })
    return thread_local.session


def check_file(file_id):
    url = BASE_URL.format(file_id)

    try:
        response = get_session().get(
            url,
            timeout=30,
            allow_redirects=True
        )

        if response.status_code == 404:
            return file_id, "NOT_FOUND", 404, None

        if response.status_code != 200:
            return file_id, "ERROR", response.status_code, (
                f"HTTP {response.status_code}"
            )

        parser = DownloadLinkParser()
        parser.feed(response.text)

        if parser.found:
            return file_id, "FOUND", 200, None

        return file_id, "NOT_FOUND", 200, (
            "No download control detected"
        )

    except requests.RequestException as exc:
        return file_id, "ERROR", None, str(exc)


def main():
    initialize_database()

    found = 0
    missing = 0
    errors = 0
    skipped = 0

    checked_ids = get_checked_ids()

    log.info("Scanner started")
    log.info("Range: %08d - %08d", START_ID, END_ID)
    log.info("Workers: %s", MAX_WORKERS)

    try:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:

            futures = {}

            for number in range(START_ID, END_ID + 1):
                file_id = f"{number:08d}"

                if file_id in checked_ids:
                    skipped += 1
                    continue

                future = executor.submit(check_file, file_id)
                futures[future] = file_id

            for future in as_completed(futures):
                file_id, status, http_status, error = future.result()

                save_result(
                    file_id,
                    status,
                    http_status,
                    BASE_URL.format(file_id),
                    error
                )

                if status == "FOUND":
                    found += 1
                elif status == "NOT_FOUND":
                    missing += 1
                else:
                    errors += 1

                log.info(
                    "%-10s | ID: %s | HTTP: %s",
                    status,
                    file_id,
                    http_status
                )

    except KeyboardInterrupt:
        log.info("Scanner stopped manually.")

    log.info("=" * 45)
    log.info("SCAN SUMMARY")
    log.info("Found: %s", found)
    log.info("Not found: %s", missing)
    log.info("Errors: %s", errors)
    log.info("Previously checked/skipped: %s", skipped)
    log.info("=" * 45)

if __name__ == "__main__":
    main()