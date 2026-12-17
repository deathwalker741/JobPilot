import sqlite3
import json

conn = sqlite3.connect('data/jobpilot.db')
cur = conn.cursor()

cur.execute("""
    SELECT j.id, j.company, j.title, j.url
    FROM jobs j
    LEFT JOIN applications a ON j.id = a.job_id
    WHERE j.url LIKE '%naukri.com%' AND (a.status IS NULL OR a.status != 'applied')
    ORDER BY j.id DESC
    LIMIT 20
""")
naukri_jobs = cur.fetchall()
print(f"Sample Naukri jobs ({len(naukri_jobs)}):")
for j in naukri_jobs:
    print(f"  ID: {j[0]} | {j[1]} | {j[2]}")

conn.close()

