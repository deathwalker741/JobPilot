import sqlite3
from datetime import datetime, timezone

conn = sqlite3.connect('data/jobpilot.db')
c = conn.cursor()
notes = 'Applied via Autonomous Pilot. Verified success modal: Success! Thank you. We will get back to you soon... Resume: data/generated/Your_Tailored_Resume.pdf'
c.execute("""
    UPDATE applications
    SET status = 'applied', method = 'autonomous_zoho_recruit_cdp', applied_at = ?, notes = ?
    WHERE job_id = 2911
""", (datetime.now(timezone.utc).isoformat(), notes))

if c.rowcount == 0:
    c.execute("""
        INSERT INTO applications (job_id, method, applied_at, status, notes)
        VALUES (2911, 'autonomous_zoho_recruit_cdp', ?, 'applied', ?)
    """, (datetime.now(timezone.utc).isoformat(), notes))

conn.commit()
print("Updated database for Job 2911 (Galaxeye Space)!")
c.execute("SELECT id, job_id, status, method, notes FROM applications WHERE job_id = 2911")
print("Record:", c.fetchone())
conn.close()

