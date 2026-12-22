import sqlite3

conn = sqlite3.connect("crawler.db")

before = conn.execute("""
    SELECT COUNT(*)
    FROM scan_results
    WHERE status = 'FOUND'
      AND download_status IS NULL
""").fetchone()[0]

conn.execute("""
    UPDATE scan_results
    SET download_status = 'pending',
        download_attempts = 0,
        progress_bytes = 0,
        progress_total_bytes = 0
    WHERE status = 'FOUND'
      AND download_status IS NULL
""")

conn.commit()

after = conn.execute("""
    SELECT COUNT(*)
    FROM scan_results
    WHERE status = 'FOUND'
      AND download_status IS NULL
""").fetchone()[0]

conn.close()

print(f"Records repaired: {before - after}")
print(f"Records still missing status: {after}")
print("Completed downloads were not changed.")
