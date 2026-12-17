import sqlite3

conn = sqlite3.connect('data/jobpilot.db')
cur = conn.cursor()

cur.execute("""
    SELECT j.id, j.company, j.title, j.apply_url, j.url
    FROM jobs j
    LEFT JOIN applications a ON j.id = a.job_id
    WHERE (a.status IS NULL OR a.status != 'applied')
      AND (
        j.title LIKE '%Founder%'
        OR j.title LIKE '%Chief of Staff%'
        OR j.title LIKE '%Product Manager%'
        OR j.title LIKE '%Product Strategy%'
        OR j.title LIKE '%Program Manager%'
        OR j.title LIKE '%Corporate Strategy%'
        OR j.title LIKE '%Strategic Initiatives%'
      )
    ORDER BY j.id DESC
""")
filtered = cur.fetchall()
print(f"Target matched unapplied jobs: {len(filtered)}")
for f in filtered[:25]:
    print(f"  ID: {f[0]} | {f[1]} | {f[2]} | {f[4][:60]}")

conn.close()

