import sqlite3
from datetime import datetime, timezone

conn = sqlite3.connect('data/jobpilot.db')
cur = conn.cursor()
cur.execute("SELECT id, title, company FROM jobs WHERE company LIKE '%Drivetrain%' AND title LIKE '%Program Manager%'")
job = cur.fetchone()
print("Found Drivetrain job:", job)
if job:
    job_id = job[0]
    now_iso = datetime.now(timezone.utc).isoformat()
    cur.execute("SELECT id FROM applications WHERE job_id = ?", (job_id,))
    existing = cur.fetchone()
    if existing:
        cur.execute("""
            UPDATE applications
            SET status = 'applied',
                applied_at = ?,
                method = 'external_ats_lever_cdp',
                notes = 'Applied on Lever via CDP. Tailored resume: data/generated/Your_Tailored_Resume.pdf'
            WHERE job_id = ?
        """, (now_iso, job_id))
    else:
        cur.execute("""
            INSERT INTO applications (job_id, method, applied_at, status, notes)
            VALUES (?, 'external_ats_lever_cdp', ?, 'applied', 'Applied on Lever via CDP. Tailored resume: data/generated/Your_Tailored_Resume.pdf')
        """, (job_id, now_iso))
    conn.commit()
    print("Recorded Drivetrain application as APPLIED in jobpilot.db!")

cur.execute("""
    SELECT a.id, j.company, j.title, a.status, a.method, a.applied_at
    FROM applications a
    JOIN jobs j ON a.job_id = j.id
    WHERE a.status = 'applied'
    ORDER BY a.applied_at DESC
    LIMIT 8
""")
rows = cur.fetchall()
print(f"Total applied applications: {len(rows)}")
for r in rows:
    print(f"  - {r[1]} ({r[2]}): {r[3]} via {r[4]}")
conn.close()

