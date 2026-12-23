"""
Headless, concurrent downloader for IDs already present in crawler.db.

Run: py downloader.py
Stop: Ctrl+C

The downloader does not discover IDs. It only processes queued IDs.
"""
import asyncio
import sqlite3
import time
import logging
import re
from pathlib import Path
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

ROOT = Path(__file__).resolve().parent
DB = ROOT / "crawler.db"
DOWNLOAD_DIR = ROOT / "Downloads"
LOG_DIR = ROOT / "Logs"
LOG_DIR.mkdir(exist_ok=True)
DOWNLOAD_DIR.mkdir(exist_ok=True)

BASE_URL = "https://dl.bunkr.cr/file/{}"
WORKERS = 5
POLL_SECONDS = 5
MAX_ATTEMPTS = 3
DOWNLOAD_TIMEOUT_MS = 60_000

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "downloader.log", encoding="utf-8"),
        logging.StreamHandler()
    ],
)
log = logging.getLogger("downloader")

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

def connect():
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    return con

def recover_interrupted():
    with connect() as con:
        cur = con.execute(
            """UPDATE files
               SET status='pending', updated_at=CURRENT_TIMESTAMP,
                   last_error=COALESCE(last_error, 'Recovered after interrupted run')
               WHERE status='downloading'"""
        )
        if cur.rowcount:
            log.info("Recovered %d interrupted item(s).", cur.rowcount)

def claim_one():
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            """SELECT file_id, attempts
               FROM files
               WHERE status='pending' AND next_retry <= ?
               ORDER BY discovered_at, file_id
               LIMIT 1""",
            (time.time(),)
        ).fetchone()

        if row is None:
            con.commit()
            return None

        con.execute(
            """UPDATE files
               SET status='downloading', attempts=attempts+1,
                   updated_at=CURRENT_TIMESTAMP
               WHERE file_id=? AND status='pending'""",
            (row["file_id"],)
        )
        con.commit()
        return {"file_id": row["file_id"], "attempt": row["attempts"] + 1}
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

def mark_completed(file_id, filename, path, size):
    with connect() as con:
        con.execute(
            """UPDATE files
               SET status='completed', filename=?, saved_path=?, file_size=?,
                   last_error=NULL, updated_at=CURRENT_TIMESTAMP
               WHERE file_id=?""",
            (filename, str(path), size, file_id)
        )

def mark_failed(file_id, attempt, error):
    terminal = attempt >= MAX_ATTEMPTS
    delay = min(300, 15 * (2 ** (attempt - 1)))
    with connect() as con:
        con.execute(
            """UPDATE files
               SET status=?, next_retry=?, last_error=?,
                   updated_at=CURRENT_TIMESTAMP
               WHERE file_id=?""",
            (
                "failed" if terminal else "pending",
                time.time() + delay,
                str(error)[:2000],
                file_id,
            )
        )
    if terminal:
        log.error("ID %s failed permanently after %s attempts: %s", file_id, attempt, error)
    else:
        log.warning("ID %s failed on attempt %s; retrying in %ss: %s", file_id, attempt, delay, error)

def safe_filename(name, file_id):
    name = Path(name or f"{file_id}.download").name
    name = re.sub(r'[<>:"/\\\\|?*\\x00-\\x1f]', "_", name).strip(" .")
    if not name:
        name = f"{file_id}.download"
    # Prefix with ID to prevent collisions between identical filenames.
    return f"{file_id}_{name}"

async def download_one(browser, item):
    file_id = item["file_id"]
    attempt = item["attempt"]
    context = await browser.new_context(accept_downloads=True)
    page = await context.new_page()
    try:
        url = BASE_URL.format(file_id)
        log.info("Starting %s (attempt %d)", file_id, attempt)
        response = await page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        if response is not None and response.status >= 400:
            raise RuntimeError(f"File page returned HTTP {response.status}")

        async with page.expect_download(timeout=DOWNLOAD_TIMEOUT_MS) as info:
            await page.get_by_role("link", name="Download").click(timeout=20_000)

        download = await info.value
        filename = safe_filename(download.suggested_filename, file_id)
        destination = DOWNLOAD_DIR / filename
        await download.save_as(str(destination))

        if not destination.exists():
            raise RuntimeError("Download completed but output file is missing")
        size = destination.stat().st_size
        if size <= 0:
            destination.unlink(missing_ok=True)
            raise RuntimeError("Downloaded file is empty")

        mark_completed(file_id, filename, destination, size)
        log.info("Completed %s -> %s (%s bytes)", file_id, destination.name, size)

    except Exception as exc:
        mark_failed(file_id, attempt, exc)
    finally:
        await context.close()

async def worker(worker_no, browser, stop_event):
    log.info("Worker %d ready", worker_no)
    while not stop_event.is_set():
        item = claim_one()
        if item is None:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=POLL_SECONDS)
            except asyncio.TimeoutError:
                pass
            continue
        await download_one(browser, item)
    log.info("Worker %d stopped", worker_no)

async def main():
    if not DB.exists():
        log.error("Database not found. Run scanner.py first to create crawler.db.")
        return

    recover_interrupted()
    stop_event = asyncio.Event()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        tasks = [
            asyncio.create_task(worker(i + 1, browser, stop_event))
            for i in range(WORKERS)
        ]
        log.info(
            "Downloader running: %d concurrent workers, polling every %ds. Press Ctrl+C to stop.",
            WORKERS, POLL_SECONDS
        )
        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            pass
        finally:
            stop_event.set()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await browser.close()
            log.info("Downloader stopped.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\\nStopping downloader...")
