import sqlite3
import os
import glob

conn = sqlite3.connect('data/jobpilot.db')
cur = conn.cursor()

# Get all pdf files in data/generated/
pdfs = glob.glob('data/generated/*.pdf')
print(f"Total PDFs in data/generated/: {len(pdfs)}")

# Check against jobs in db
matches = []
for p in pdfs:
    fname = os.path.basename(p)
    # Parse company name from FirstName_LastName_{Company}_{Role}.pdf
    parts = fname.replace('.pdf', '').split('_')[2:]
    comp_cand = parts[0]
    cur.execute("""
        SELECT j.id, j.company, j.title, j.apply_url, j.url, a.status
        FROM jobs j
        LEFT JOIN applications a ON j.id = a.job_id
        WHERE j.company LIKE ? AND (a.status IS NULL OR a.status != 'applied')
    """, (f"%{comp_cand}%",))
    rows = cur.fetchall()
    for r in rows:
        matches.append((r[0], r[1], r[2], r[3], fname))

print(f"Total matching unapplied jobs with tailored resumes: {len(matches)}")
# Deduplicate by job id
seen = set()
unique_matches = []
for m in matches:
    if m[0] not in seen:
        seen.add(m[0])
        unique_matches.append(m)

print(f"Unique matching jobs: {len(unique_matches)}")
for m in unique_matches[:20]:
    print(f"  ID: {m[0]} | {m[1]} | {m[2]} | PDF: {m[4]} | Apply: {m[3][:60] if m[3] else 'None'}")
conn.close()

