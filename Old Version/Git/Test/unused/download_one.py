import requests
from bs4 import BeautifulSoup
from pathlib import Path
from urllib.parse import urljoin
import re
import sys

ROOT = Path(__file__).parent
OUTPUT = ROOT / "Downloads"
OUTPUT.mkdir(exist_ok=True)

file_id = sys.argv[1] if len(sys.argv) > 1 else "21457830"

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0"
})

try:
    page = session.get(
        f"https://dl.bunkr.cr/file/{file_id}",
        timeout=30
    )
    page.raise_for_status()

    soup = BeautifulSoup(page.text, "html.parser")

    heading = soup.find("h1")
    filename = heading.get_text(strip=True) if heading else f"{file_id}.download"
    filename = Path(filename).name
    filename = re.sub(r'[<>:"/\\|?*]', "_", filename)

    link = next(
        (a for a in soup.find_all("a", href=True)
         if a.get_text(strip=True).lower() == "download"),
        None
    )

    if not link:
        raise Exception("Download link not found")

    download_url = urljoin(page.url, link["href"])

    print(f"Downloading: {filename}")

    response = session.get(
        download_url,
        headers={"Referer": page.url},
        stream=True,
        timeout=60
    )
    response.raise_for_status()

    temp = OUTPUT / (filename + ".part")

    with temp.open("wb") as f:
        for chunk in response.iter_content(1024 * 1024):
            if chunk:
                f.write(chunk)

    response.close()

    with temp.open("rb") as f:
        signature = f.read(16)

    if filename.lower().endswith((".jpg", ".jpeg")):
        valid = signature.startswith(b"\xff\xd8\xff")
    elif filename.lower().endswith(".png"):
        valid = signature.startswith(b"\x89PNG\r\n\x1a\n")
    else:
        valid = not signature.lstrip().startswith(b"<")

    if not valid:
        temp.unlink(missing_ok=True)
        raise Exception("Server did not return a valid image")

    destination = OUTPUT / filename
    temp.replace(destination)

    print(f"SUCCESS: {destination}")
    print(f"Size: {destination.stat().st_size:,} bytes")

except Exception as error:
    print(f"FAILED: {error}")

finally:
    session.close()
