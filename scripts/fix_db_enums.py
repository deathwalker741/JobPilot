import sqlite3

conn = sqlite3.connect('data/jobpilot.db', timeout=30.0)
c = conn.cursor()
c.execute("UPDATE jobs SET status = UPPER(status) WHERE status != UPPER(status)")
print("Normalized jobs.status rows:", c.rowcount)
c.execute("UPDATE applications SET status = UPPER(status) WHERE status != UPPER(status)")
print("Normalized applications.status rows:", c.rowcount)
c.execute("DELETE FROM applications WHERE status = 'SKIPPED'")
print("Cleaned SKIPPED from applications (kept on jobs.status=SKIPPED):", c.rowcount)
c.execute("UPDATE applications SET method = 'PORTAL' WHERE method NOT IN ('PORTAL','EMAIL','FORM','REFERRAL')")
print("Normalized applications.method rows:", c.rowcount)
conn.commit()
conn.close()

