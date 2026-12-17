import sqlite3
from urllib.parse import urlparse

conn = sqlite3.connect('data/jobpilot.db')
c = conn.cursor()
rows = c.execute("""
    SELECT j.id, j.company, j.title, j.apply_url, j.url, j.source
    FROM jobs j
    LEFT JOIN applications a ON j.id = a.job_id
    WHERE a.status IS NULL OR a.status NOT IN ('applied', 'APPLIED')
""").fetchall()

domains = {}
for r in rows:
    raw_url = r[3] or r[4] or ""
    try:
        domain = urlparse(raw_url).netloc
    except Exception:
        domain = "invalid"
    domains[domain] = domains.get(domain, 0) + 1

print(f"Total unapplied jobs: {len(rows)}")
print("Domains breakdown:")
for d, count in sorted(domains.items(), key=lambda x: x[1], reverse=True):
    print(f"  {d:35}: {count}")

conn.close()

