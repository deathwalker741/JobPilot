import sqlite3
import json

conn = sqlite3.connect('data/jobpilot.db')
cur = conn.cursor()

cur.execute('SELECT COUNT(*), MIN(created_at), MAX(created_at) FROM resumes')
stats = cur.fetchone()
print("Total resume records in DB:", stats[0])
print("Oldest resume created:", stats[1])
print("Newest resume created:", stats[2])

cur.execute("""
    SELECT r.id, j.company, j.title, r.file_path_pdf, r.keywords_used, r.ats_score, r.created_at
    FROM resumes r
    JOIN jobs j ON r.job_id = j.id
    LIMIT 5
""")
samples = cur.fetchall()
print("\nSample records:")
for s in samples:
    print(f"  Job: {s[1]} - {s[2]}")
    print(f"    File: {s[3]}")
    print(f"    Keywords: {s[4][:80] if s[4] else 'None'}")
    print(f"    ATS Score: {s[5]} | Created: {s[6]}")

# Check pipeline runs
cur.execute("SELECT id, step, started_at, finished_at, counts FROM runs ORDER BY id DESC LIMIT 5")
print("\nRecent pipeline runs:")
for r in cur.fetchall():
    print(" ", r)

conn.close()

