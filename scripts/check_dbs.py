import sqlite3
import glob

for db in glob.glob('data/*.db') + glob.glob('*.db'):
    print('DB:', db)
    conn = sqlite3.connect(db)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cur.fetchall()
    print('  Tables:', tables)
    for t in tables:
        tname = t[0]
        cur.execute(f"PRAGMA table_info({tname});")
        cols = [c[1] for c in cur.fetchall()]
        print(f"    {tname} cols: {cols}")
        cur.execute(f"SELECT COUNT(*) FROM {tname};")
        print(f"    {tname} count: {cur.fetchone()[0]}")

