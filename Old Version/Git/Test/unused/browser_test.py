from pathlib import Path
from playwright.sync_api import sync_playwright
import sys

# Configuration
ROOT = Path(__file__).parent
OUTPUT = ROOT / "Downloads"
OUTPUT.mkdir(parents=True, exist_ok=True)

FILE_ID = "21457830"
URL = f"https://dl.bunkr.cr/file/{FILE_ID}"

print("=" * 55)
print("Bunkr Background Download Test")
print("=" * 55)

with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True
    )

    context = browser.new_context(
        accept_downloads=True
    )

    page = context.new_page()

    try:
        print(f"\nOpening file page: {URL}")

        response = page.goto(
            URL,
            wait_until="domcontentloaded",
            timeout=60000
        )

        print("Page status:", response.status if response else "Unknown")
        print("Page URL:", page.url)

        print("\nLooking for Download control...")

        with page.expect_download(timeout=60000) as download_info:
            page.get_by_role("link", name="Download").click()

        download = download_info.value

        filename = Path(download.suggested_filename).name
        destination = OUTPUT / filename

        download.save_as(destination)

        if not destination.exists() or destination.stat().st_size == 0:
            raise Exception("Downloaded file is missing or empty.")

        print("\nSUCCESS!")
        print("Filename:", filename)
        print("Saved to:", destination)
        print("Size:", f"{destination.stat().st_size:,} bytes")

    except Exception as e:
        print("\nDOWNLOAD FAILED")
        print("Error:", str(e))
        print("Current page:", page.url)

        try:
            print("Page title:", page.title())
        except Exception:
            pass

        sys.exit_code = 1

    finally:
        browser.close()

print("\nBrowser closed.")
