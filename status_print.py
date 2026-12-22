import sqlite3

conn = sqlite3.connect("crawler.db")

rows = conn.execute("""
    SELECT
        COALESCE(download_status, 'NULL') AS status,
        COUNT(*) AS total
    FROM scan_results
    WHERE status = 'FOUND'
    GROUP BY download_status
    ORDER BY status
""").fetchall()

print("\nDOWNLOAD STATUS BREAKDOWN")
print("-" * 35)

for status, total in rows:
    print(f"{status:20} {total:>8}")

print("-" * 35)

conn.close()
