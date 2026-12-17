import sqlite3

conn = sqlite3.connect('data/jobpilot.db')
c = conn.cursor()
query = """
    SELECT j.id, j.company, j.title, j.apply_url, j.url, j.source
    FROM jobs j
    LEFT JOIN applications a ON j.id = a.job_id
    WHERE a.status IS NULL OR a.status NOT IN ('applied', 'APPLIED')
    ORDER BY j.id DESC
"""
rows = c.execute(query).fetchall()
print(f"Total unapplied jobs: {len(rows)}")
for r in rows[:30]:
    url = r[3] or r[4] or ""
    print(f"ID {r[0]:4} | {r[1][:25]:25} | {r[2][:30]:30} | {url[:60]}")
conn.close()

