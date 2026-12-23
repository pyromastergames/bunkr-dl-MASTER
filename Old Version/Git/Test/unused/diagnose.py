import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

file_id = "21457830"

session = requests.Session()
session.headers["User-Agent"] = "Mozilla/5.0"

url = f"https://dl.bunkr.cr/file/{file_id}"

print("Requesting page...")
page = session.get(url, timeout=30)

print("Page status:", page.status_code)
print("Page URL:", page.url)

soup = BeautifulSoup(page.text, "html.parser")

for a in soup.find_all("a", href=True):
    print("LINK:", repr(a.get_text(strip=True)))
    print("HREF:", a["href"])

    if a.get_text(strip=True).lower() == "download":
        download_url = urljoin(page.url, a["href"])

        print("\nTesting download link...")
        response = session.get(
            download_url,
            headers={"Referer": page.url},
            stream=True,
            timeout=60
        )

        print("Download status:", response.status_code)
        print("Final URL:", response.url)
        print("Content-Type:", response.headers.get("Content-Type"))
        print("Content-Length:", response.headers.get("Content-Length"))

        first_bytes = next(response.iter_content(128), b"")

        print("First bytes:", repr(first_bytes[:128]))

        with open("diagnostic_response.txt", "w", encoding="utf-8") as f:
            f.write("URL: " + response.url + "\n")
            f.write("STATUS: " + str(response.status_code) + "\n")
            f.write("CONTENT TYPE: " + str(response.headers.get("Content-Type")) + "\n")
            f.write("FIRST BYTES: " + repr(first_bytes) + "\n")

        response.close()
        break

session.close()
