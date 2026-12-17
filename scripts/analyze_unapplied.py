import sqlite3
import re

conn = sqlite3.connect('data/jobpilot.db')
cur = conn.cursor()

cur.execute("""
    SELECT j.id, j.company, j.title, j.apply_url, j.url
    FROM jobs j
    LEFT JOIN applications a ON j.id = a.job_id
    WHERE a.status IS NULL OR a.status != 'applied'
    ORDER BY j.id DESC
""")
rows = cur.fetchall()
print(f"Total unapplied jobs in DB: {len(rows)}")

ats_groups = {
    'lever': [],
    'workday': [],
    'greenhouse': [],
    'ashby': [],
    'keka': [],
    'pyjama': [],
    'sap': [],
    'naukri_direct': [],
    'other': []
}

for r in rows:
    url = (r[3] or r[4] or '').lower()
    matched = False
    for ats in ['lever', 'workday', 'greenhouse', 'ashby', 'keka', 'pyjama', 'sap']:
        if ats in url:
            ats_groups[ats].append(r)
            matched = True
            break
    if not matched:
        if 'naukri.com' in url:
            ats_groups['naukri_direct'].append(r)
        else:
            ats_groups['other'].append(r)

for ats, items in ats_groups.items():
    print(f"  {ats}: {len(items)} jobs")

conn.close()

