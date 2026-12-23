# Bunkr queue downloader

## Scope
This package imports a list of known, authorized numeric IDs into SQLite and
downloads queued IDs. It does not scan or enumerate Bunkr's numeric ID space.

## Setup (PowerShell)
```powershell
cd "C:\\INSTALL LOCATION"
py -m pip install --upgrade pip
py -m pip install playwright
py -m playwright install chromium
```

Copy `scanner.py` and `downloader.py` into your Crawler folder.

## Add known IDs
Create/edit `ids.txt` in the same folder. Put one ID per line:
```text
21457830
21457831
# comments are ignored
```

## Import IDs into SQLite
```powershell
py .\\scanner.py
```
This creates `crawler.db` and adds new IDs as pending. Running it again is safe:
existing IDs are not duplicated.

## Start downloader
```powershell
py .\\downloader.py
```
It runs headlessly with up to five concurrent downloads and checks the queue
every five seconds. Stop with Ctrl+C.

## Output
- `crawler.db`: queue and download state
- `Downloads\\`: downloaded files
- `Logs\\downloader.log`: activity and errors

Failed downloads are retried up to three times with backoff. To retry terminal
failures manually, use:
```powershell
py -c "import sqlite3; c=sqlite3.connect('crawler.db'); c.execute(\\"UPDATE files SET status='pending', attempts=0, next_retry=0 WHERE status='failed'\\"); c.commit(); c.close()"
```
