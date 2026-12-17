import urllib.request
import json
import sqlite3
from datetime import datetime, timezone

res = urllib.request.urlopen('http://127.0.0.1:9222/json').read()
tabs = json.loads(res)
for t in tabs:
    if t.get('type') == 'page':
        print(f"{t['id']}: {t['title']} -> {t['url']}")

conn = sqlite3.connect("data/jobpilot.db")
cur = conn.cursor()
cur.execute("SELECT id, title, company FROM jobs WHERE company LIKE '%PayU%'")
job = cur.fetchone()
print("PayU Job in DB:", job)
if job:
    job_id = job[0]
    cur.execute("SELECT id, status FROM applications WHERE job_id = ?", (job_id,))
    app = cur.fetchone()
    now_iso = datetime.now(timezone.utc).isoformat()
    if app:
        cur.execute("""
            UPDATE applications
            SET status = 'applied',
                applied_at = ?,
                method = 'external_ats_cdp',
                notes = 'Applied on SAP SuccessFactors via CDP. Tailored resume: data/generated/Your_Tailored_Resume.pdf'
            WHERE job_id = ?
        """, (now_iso, job_id))
    else:
        cur.execute("""
            INSERT INTO applications (job_id, method, applied_at, status, notes)
            VALUES (?, 'external_ats_cdp', ?, 'applied', 'Applied on SAP SuccessFactors via CDP. Tailored resume: data/generated/Your_Tailored_Resume.pdf')
        """, (job_id, now_iso))
    conn.commit()
    print("Successfully updated applications table for PayU in jobpilot.db!")

# Also print all submitted applications
cur.execute("""
    SELECT a.id, j.company, j.title, a.status, a.method, a.applied_at
    FROM applications a
    JOIN jobs j ON a.job_id = j.id
    WHERE a.status = 'applied'
    ORDER BY a.applied_at DESC
    LIMIT 10
""")
applied_rows = cur.fetchall()
print("Recent APPLIED applications:")
for r in applied_rows:
    print(" ", r)
conn.close()

