import sqlite3

conn = sqlite3.connect('data/jobpilot.db')
c = conn.cursor()

c.execute('SELECT count(*) FROM jobs')
total_jobs = c.fetchone()[0]

c.execute('SELECT count(*) FROM applications')
total_apps = c.fetchone()[0]

c.execute('SELECT status, count(*) FROM applications GROUP BY status')
app_status = c.fetchall()

c.execute('SELECT status, count(*) FROM jobs GROUP BY status')
job_status = c.fetchall()

print('Total Jobs in DB:', total_jobs)
print('Total Applications in DB:', total_apps)
print('\nApplication Table Status Breakdown:')
for s, cnt in app_status:
    print(f'  - {s}: {cnt}')

print('\nJobs Table Status Breakdown:')
for s, cnt in job_status:
    print(f'  - {s}: {cnt}')

c.execute("SELECT count(*) FROM applications WHERE status = 'skipped'")
skipped_salary = c.fetchone()[0]
print('\nTotal Roles Skipped for < 20 Lakhs Salary:', skipped_salary)

c.execute("SELECT count(*) FROM applications WHERE status IN ('applied', 'APPLIED', 'submitted')")
applied_count = c.fetchone()[0]
print('Total Applied / Confirmed:', applied_count)

c.execute("SELECT j.id, j.title, j.company, a.notes FROM applications a JOIN jobs j ON a.job_id = j.id WHERE a.status = 'skipped' LIMIT 5")
print('\nSample Skipped Jobs (< 20 LPA):')
for r in c.fetchall():
    print(f'  - [{r[0]}] {r[1]} at {r[2]}: {r[3]}')

c.execute("SELECT j.id, j.title, j.company, a.status, a.method, a.applied_at FROM applications a JOIN jobs j ON a.job_id = j.id WHERE a.status IN ('applied', 'APPLIED', 'submitted') ORDER BY a.applied_at DESC LIMIT 10")
print('\nSample Applied Jobs (>= 20 LPA):')
for r in c.fetchall():
    print(f'  - [{r[0]}] {r[1]} at {r[2]}: {r[3]} via {r[4]} at {r[5]}')

conn.close()

