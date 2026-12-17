import sqlite3

with open('data/master/new_ats_job_ids.txt') as f:
    ids = [int(x) for x in f.read().split() if x.strip()]

conn = sqlite3.connect('data/jobpilot.db', timeout=30.0)
c = conn.cursor()
ph = ','.join(['?'] * len(ids))
rows = c.execute(f'SELECT id, company, title, location, description_text FROM jobs WHERE id IN ({ph})', ids).fetchall()

VISA_OK_KW = (
    'visa sponsorship', 'sponsor visa', 'will sponsor', 'sponsorship available',
    'relocation support', 'relocation assistance', 'relocation package', 'work permit',
    'global mobility', 'visa support',
)
VISA_NO_KW = (
    'no visa sponsorship', 'not sponsor', 'cannot sponsor', 'unable to sponsor',
    'without visa sponsorship', 'does not sponsor', 'do not sponsor',
)

eligible_ids = []
excluded_geo = 0
for jid, comp, title, loc, desc in rows:
    l = (loc or '').lower()
    d = (desc or '').lower()
    has_india = any(k in l for k in ['india', 'bangalore', 'bengaluru', 'hyderabad', 'mumbai', 'pune', 'gurugram', 'gurgaon', 'noida', 'delhi', 'chennai', 'apac', 'worldwide', 'anywhere', 'global'])
    offers_visa = any(vk in d for vk in VISA_OK_KW) and not any(vn in d for vn in VISA_NO_KW)
    is_locked_foreign = any(k in l for k in ['united states', 'canada', 'ireland', 'united kingdom', 'uk', 'france', 'germany', 'emea', 'europe', 'australia', 'japan', 'singapore', 'latam', 'brazil', 'netherlands', 'spain', 'israel'])
    if has_india or offers_visa or not is_locked_foreign:
        eligible_ids.append(jid)
    else:
        excluded_geo += 1
        c.execute("UPDATE jobs SET status = 'SKIPPED' WHERE id = ?", (jid,))

conn.commit()
conn.close()
print(f'Kept {len(eligible_ids)} India/Global-Remote career-portal jobs (filtered out {excluded_geo} US/EU/foreign-locked roles).')
with open('data/master/eligible_ats_job_ids.txt', 'w') as f:
    f.write(' '.join(str(i) for i in eligible_ids))
