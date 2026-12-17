import sqlite3

conn = sqlite3.connect("data/jobpilot.db")
cur = conn.cursor()
for term in ['Enterpret', 'Skan', 'Drivetrain', 'Vahan', 'Newtrace', 'ION']:
    cur.execute("SELECT id, company, title, apply_url, url FROM jobs WHERE company LIKE ?", (f"%{term}%",))
    rows = cur.fetchall()
    print(f"--- {term} ({len(rows)}) ---")
    for r in rows:
        print(f"  ID: {r[0]} | {r[1]} | {r[2]} | {r[3]}")
conn.close()

