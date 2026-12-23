import asyncio
import sqlite3
import logging
import time
import re
from pathlib import Path
from playwright.async_api import async_playwright

# ==========================================
# CONFIGURATION
# ==========================================

ROOT = Path(__file__).parent
DB_PATH = ROOT / "crawler.db"
DOWNLOAD_DIR = ROOT / "Downloads"
LOG_DIR = ROOT / "Logs"

BASE_URL = "https://dl.bunkr.cr/file/{}"

MAX_WORKERS = 5
POLL_INTERVAL = 5
MAX_ATTEMPTS = 3
DOWNLOAD_TIMEOUT = 60000

DOWNLOAD_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# ==========================================
# LOGGING
# ==========================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(
            LOG_DIR / "downloader.log",
            encoding="utf-8"
        ),
        logging.StreamHandler()
    ]
)

log = logging.getLogger("downloader")

# ==========================================
# DATABASE
# ==========================================

def connect():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("PRAGMA journal_mode=WAL")
    return con


def initialize_database():
    if not DB_PATH.exists():
        raise FileNotFoundError(
            "crawler.db not found. Run scanner.py first."
        )

    with connect() as db:
        columns = {
            row["name"]
            for row in db.execute(
                "PRAGMA table_info(scan_results)"
            )
        }

        if not columns:
            raise RuntimeError(
                "scan_results table not found in crawler.db."
            )

        additions = {
            "download_status": "TEXT",
            "download_attempts": "INTEGER NOT NULL DEFAULT 0",
            "downloaded_path": "TEXT",
            "download_error": "TEXT",
            "next_download_retry": "REAL NOT NULL DEFAULT 0"
        }

        for name, definition in additions.items():
            if name not in columns:
                db.execute(
                    f"ALTER TABLE scan_results ADD COLUMN "
                    f"{name} {definition}"
                )

        db.execute("""
            UPDATE scan_results
            SET download_status = 'pending'
            WHERE status = 'FOUND'
              AND download_status IS NULL
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_download_queue
            ON scan_results(status, download_status)
        """)


def get_counts():
    with connect() as db:
        return db.execute("""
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


def claim_item():
    con = connect()

    try:
        con.execute("BEGIN IMMEDIATE")

        item = con.execute("""
            SELECT file_id, download_attempts
            FROM scan_results
            WHERE status='FOUND'
              AND download_status='pending'
              AND next_download_retry <= ?
            ORDER BY checked_at ASC
            LIMIT 1
        """, (time.time(),)).fetchone()

        if item is None:
            con.commit()
            return None

        con.execute("""
            UPDATE scan_results
            SET download_status='downloading',
                download_attempts=download_attempts+1,
                download_error=NULL
            WHERE file_id=?
        """, (item["file_id"],))

        con.commit()

        return {
            "file_id": item["file_id"],
            "attempt": item["download_attempts"] + 1
        }

    except Exception:
        con.rollback()
        raise

    finally:
        con.close()


def mark_completed(file_id, path, size):
    with connect() as db:
        db.execute("""
            UPDATE scan_results
            SET download_status='completed',
                downloaded_path=?,
                download_error=NULL
            WHERE file_id=?
        """, (str(path), file_id))


def mark_failed(file_id, attempt, error):
    if attempt >= MAX_ATTEMPTS:
        status = "failed"
        retry_time = 0
    else:
        status = "pending"
        retry_time = time.time() + (15 * (2 ** (attempt - 1)))

    with connect() as db:
        db.execute("""
            UPDATE scan_results
            SET download_status=?,
                next_download_retry=?,
                download_error=?
            WHERE file_id=?
        """, (
            status,
            retry_time,
            str(error)[:2000],
            file_id
        ))

    log.warning(
        "ID %s: attempt %s failed: %s",
        file_id,
        attempt,
        error
    )


# ==========================================
# DOWNLOAD
# ==========================================

def safe_filename(filename, file_id):
    filename = Path(filename or "download").name

    filename = re.sub(
        r'[<>:"/\\|?*\x00-\x1f]',
        "_",
        filename
    ).strip(" .")

    if not filename:
        filename = "download"

    return f"{file_id}_{filename}"


async def download_file(browser, item):
    file_id = item["file_id"]
    attempt = item["attempt"]

    context = await browser.new_context(
        accept_downloads=True
    )

    page = await context.new_page()

    try:
        url = BASE_URL.format(file_id)

        log.info(
            "Starting download: %s (attempt %s)",
            file_id,
            attempt
        )

        response = await page.goto(
            url,
            wait_until="domcontentloaded",
            timeout=60000
        )

        if response and response.status != 200:
            raise Exception(
                f"Page returned HTTP {response.status}"
            )

        async with page.expect_download(
            timeout=DOWNLOAD_TIMEOUT
        ) as download_event:

            await page.get_by_role(
                "link",
                name="Download"
            ).click(timeout=20000)

        download = await download_event.value

        filename = safe_filename(
            download.suggested_filename,
            file_id
        )

        destination = DOWNLOAD_DIR / filename

        await download.save_as(str(destination))

        if not destination.exists():
            raise Exception("Downloaded file does not exist")

        size = destination.stat().st_size

        if size == 0:
            destination.unlink()
            raise Exception("Downloaded file is empty")

        mark_completed(file_id, destination, size)

        log.info(
            "COMPLETED: %s | %s | %s bytes",
            file_id,
            filename,
            size
        )

    except Exception as error:
        mark_failed(file_id, attempt, error)

    finally:
        await context.close()


# ==========================================
# WORKERS
# ==========================================

async def worker(worker_id, browser, stop_event):
    log.info("Worker %s started", worker_id)

    while not stop_event.is_set():

        item = claim_item()

        if item is None:
            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=POLL_INTERVAL
                )
            except asyncio.TimeoutError:
                pass

            continue

        await download_file(browser, item)

    log.info("Worker %s stopped", worker_id)


# ==========================================
# MAIN
# ==========================================

async def main():
    initialize_database()

    # Recover downloads interrupted by a previous run.
    with connect() as db:
        db.execute("""
            UPDATE scan_results
            SET download_status='pending'
            WHERE status='FOUND'
              AND download_status='downloading'
        """)

    counts = get_counts()

    log.info("=" * 55)
    log.info("DOWNLOADER STARTING")
    log.info("Found records: %s", counts["total"])
    log.info("Pending: %s", counts["pending"])
    log.info("Completed: %s", counts["completed"])
    log.info("Failed: %s", counts["failed"])
    log.info("Concurrent workers: %s", MAX_WORKERS)
    log.info("=" * 55)

    stop_event = asyncio.Event()

    async with async_playwright() as p:

        browser = await p.chromium.launch(
            headless=True
        )

        tasks = [
            asyncio.create_task(
                worker(i + 1, browser, stop_event)
            )
            for i in range(MAX_WORKERS)
        ]

        try:
            await asyncio.gather(*tasks)

        finally:
            stop_event.set()

            for task in tasks:
                task.cancel()

            await asyncio.gather(
                *tasks,
                return_exceptions=True
            )

            await browser.close()

            counts = get_counts()

            log.info("=" * 55)
            log.info("DOWNLOADER STOPPED")
            log.info("Completed: %s", counts["completed"])
            log.info("Pending: %s", counts["pending"])
            log.info("Failed: %s", counts["failed"])
            log.info("=" * 55)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopping downloader...")
