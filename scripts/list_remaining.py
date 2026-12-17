import sqlite3

conn = sqlite3.connect("data/jobpilot.db")
cur = conn.cursor()
cur.execute("""
    SELECT j.id, j.company, j.title, j.apply_url, j.url, a.status
    FROM jobs j
    LEFT JOIN applications a ON j.id = a.job_id
    WHERE j.title LIKE '%Founder%' OR j.title LIKE '%Product%' OR j.title LIKE '%Strategy%' OR j.title LIKE '%Program%'
    ORDER BY j.id DESC
""")
rows = cur.fetchall()
print(f"Total relevant jobs: {len(rows)}")

unapplied = [r for r in rows if r[5] != 'applied']
print(f"Unapplied jobs: {len(unapplied)}")
for r in unapplied[:15]:
    print(f"  ID: {r[0]} | {r[1]} | {r[2]} | Apply: {r[3][:60] if r[3] else 'None'}")
conn.close()

