# bunkr-dl-MASTER

A set of Python scripts that scans a specified range of file IDs on a file-hosting site, records what it finds in a local SQLite database, and downloads the files that exist. It uses Playwright and headless Chromium to download files, and keeps progress in the database so you can stop and restart at any time.

## What each file does

| File | Purpose |
| --- | --- |
| `range_scanner.py` | Checks every ID from `START_ID` to `END_ID` and saves the result (`FOUND`, `NOT_FOUND`, `ERROR`) in `crawler.db`. |
| `downloader.py` | Reads `FOUND` rows from `crawler.db`, downloads each file to `Downloads/`, and updates progress and status. Retries failed downloads up to 3 times. |
| `status.py` | Live terminal view of the download queue: totals, active downloads with progress bars, and recently completed files. Refreshes every 2 seconds. |
| `download_folder_monitor.py` | Live view of the `Downloads/` folder size and free space on the `C:` drive. Refreshes every 2 seconds. |
| `retry_failed.py` | Resets rows with status `failed` back to `pending` so the downloader tries them again. Asks for confirmation first. |
| `repair_status.py` | Gives `pending` status to `FOUND` rows that have no download status yet. Does not change completed downloads. |
| `status_print.py` | Prints one summary table of download status counts. |

## Requirements

- Python 3.9 or newer.
- Windows. `status.py` and `download_folder_monitor.py` use `cls` and the `C:` drive path.
- Python packages: `requests` and `playwright`.
- The Chromium browser for Playwright.

Install the dependencies:

```bash
pip install requests playwright
playwright install chromium
```

## How to use it

Run the steps in this order. Run all commands from the repo folder via cd from admin powershell window.

### 1. Configure the scanner

Open `range_scanner.py` and set these values:

- `START_ID` and `END_ID`: the number range to scan. IDs are zero-padded to 8 digits (for example `00012345`). Large ranges (more than 100000) create a large database and can look stuck while they start.
- `BASE_URL`: the page URL template. It must end with `{}`, for example `https://dl.bunkr.cr/file/{}`. The scanner leaves this empty on purpose so you set the site yourself.
- `MAX_WORKERS`: number of parallel checks. The recommended maximum is 5.
- `REQUEST_DELAY`: pause between requests to avoid rate limits.

Only scan a site you own or are allowed to access.

### 2. Scan the range

```bash
py .\range_scanner.py
```

The scanner creates `crawler.db` and the `scan_results` table, then saves each result. If you run it again, it skips IDs that are already in the database. You can stop it with Ctrl+C and run it again later.

### 3. Start the downloader

```bash
py .\downloader.py
```

The downloader does three things first:

- Adds the download columns to `scan_results` if they are missing.
- Marks all `FOUND` rows as `pending`.
- Resets any download left in `downloading` state by a previous run.

Then it starts 5 workers. Each worker opens a hidden Chromium page, clicks the Download link, and saves the file as `Downloads/<file_id>_<filename>`. Files get a 5-second wait when the queue is empty. If a download fails, it retries with a growing delay, up to 3 attempts in total. It logs to the console and to `Logs/downloader.log`.

Stop it with Ctrl+C. Run it again to continue from where it stopped.

Note: `downloader.py` has the site URL in its own `BASE_URL` setting. Make sure it matches the site you scanned.

### 4. Watch progress (optional)

Open a second terminal while the downloader runs:

```bash
py .\status.py
```

This shows totals, active downloads, and recent files. To watch disk usage instead, run:

```bash
py .\download_folder_monitor.py
```

The monitor reads the `C:` drive. Change `DRIVE` in that file if your downloads go to another drive.

### 5. Retry failed downloads (optional)

If some downloads used all 3 attempts, they have status `failed`. To try them again:

```bash
py .\retry_failed.py
```

Type `Y` to confirm. The script resets those rows to `pending` and resets their attempt count, then you run `downloader.py` again.

### 6. Repair and summary tools (optional)

```bash
py .\repair_status.py
py .\status_print.py
```

`repair_status.py` fixes `FOUND` rows with a missing `download_status`, for example if the downloader stopped after adding the columns. `status_print.py` prints a count for each status.

## Files created at run time

- `crawler.db`: the SQLite database shared by all scripts. Keep the scripts in the same folder as this file.
- `scanner.log`: scanner log.
- `Logs/downloader.log`: downloader log.
- `Downloads/`: downloaded files.

## Database states

Each `FOUND` row has a `download_status` value:

- `pending`: waiting in the queue, or waiting for the retry delay.
- `downloading`: a worker is downloading it now.
- `completed`: the file is saved and its path is in `downloaded_path`.
- `failed`: all attempts failed. Use `retry_failed.py` to reset it.

## Notes and limits

- Do not run two downloaders at the same time on the same database. Each one would reset the other's active downloads.
- The downloader deletes empty files and counts them as failed.
- The scanner uses plain HTTP requests and looks for a download link or the text "Download" on the page. If the site changes its page layout, update `DownloadLinkParser`.
- Run every script from the repo folder so it finds `crawler.db`.
