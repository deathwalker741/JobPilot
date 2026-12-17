import asyncio
import hashlib
import re
import sqlite3
from datetime import datetime, timezone
from playwright.async_api import async_playwright

from scripts.autonomous_job_pilot import check_salary_eligibility, ensure_iimjobs_login
from scripts.ingest_target_portals import is_role_fit

DB_PATH = "data/jobpilot.db"

SEARCH_URLS = [
    "https://www.iimjobs.com/search/strategy-jobs",
    "https://www.iimjobs.com/search/founders-office-jobs",
    "https://www.iimjobs.com/search/chief-of-staff-jobs",
    "https://www.iimjobs.com/search/product-manager-jobs",
    "https://www.iimjobs.com/search/program-manager-jobs",
    "https://www.iimjobs.com/search/category-manager-jobs",
    "https://www.iimjobs.com/search/business-operations-jobs",
    "https://www.iimjobs.com/search/pricing-strategy-jobs",
    "https://www.iimjobs.com/search/corporate-strategy-jobs",
    "https://www.iimjobs.com/search/management-consulting-jobs",
    "https://www.iimjobs.com/search/consultant-jobs",
    "https://www.iimjobs.com/search/associate-consultant-jobs",
    "https://www.iimjobs.com/search/business-analyst-jobs",
    "https://www.iimjobs.com/search/analytics-jobs",
    "https://www.iimjobs.com/search/growth-jobs",
    "https://www.iimjobs.com/search/project-manager-jobs",
    "https://www.iimjobs.com/search/general-management-jobs",
    "https://www.iimjobs.com/search/e-commerce-jobs",
    "https://www.iimjobs.com/search/ceo-office-jobs",
    "https://www.iimjobs.com/search/product-management-jobs",
    "https://www.iimjobs.com/search/operations-manager-jobs",
    "https://www.iimjobs.com/search/gtm-jobs",
    "https://www.iimjobs.com/search/revenue-operations-jobs",
    "https://www.iimjobs.com/search/mergers-and-acquisitions-jobs",
    "https://www.iimjobs.com/search/digital-transformation-jobs",
    "https://www.iimjobs.com/search/business-strategy-jobs",
    "https://www.iimjobs.com/search/corporate-planning-jobs",
    "https://www.iimjobs.com/search/pmo-jobs",
    "https://www.iimjobs.com/search/project-management-jobs",
    "https://www.iimjobs.com/search/program-management-jobs",
    "https://www.iimjobs.com/search/data-analytics-jobs",
    "https://www.iimjobs.com/search/business-intelligence-jobs",
    "https://www.iimjobs.com/search/product-operations-jobs",
    "https://www.iimjobs.com/search/product-strategy-jobs",
    "https://www.iimjobs.com/search/ai-product-manager-jobs",
    "https://www.iimjobs.com/search/fintech-jobs",
    "https://www.iimjobs.com/search/saas-jobs",
    "https://www.iimjobs.com/search/d2c-jobs",
    "https://www.iimjobs.com/search/quick-commerce-jobs",
    "https://www.iimjobs.com/search/supply-chain-strategy-jobs",
    "https://www.iimjobs.com/search/operations-strategy-jobs",
    "https://www.iimjobs.com/search/commercial-strategy-jobs",
    "https://www.iimjobs.com/search/go-to-market-jobs",
    "https://www.iimjobs.com/search/partnerships-jobs",
    "https://www.iimjobs.com/search/strategic-alliances-jobs",
    "https://www.iimjobs.com/search/new-initiatives-jobs",
    "https://www.iimjobs.com/search/special-projects-jobs",
    "https://www.iimjobs.com/search/entrepreneur-in-residence-jobs",
    "https://www.iimjobs.com/search/eir-jobs",
    "https://www.iimjobs.com/search/central-operations-jobs",
    "https://www.iimjobs.com/search/process-excellence-jobs",
    "https://www.iimjobs.com/search/business-excellence-jobs",
    "https://www.iimjobs.com/search/transformation-jobs",
    "https://www.iimjobs.com/search/advisory-jobs",
    "https://www.iimjobs.com/search/deal-advisory-jobs",
    "https://www.iimjobs.com/search/due-diligence-jobs",
    "https://www.iimjobs.com/search/market-research-jobs",
    "https://www.iimjobs.com/search/competitive-intelligence-jobs",
    "https://www.iimjobs.com/search/customer-experience-jobs",
    "https://www.iimjobs.com/search/retention-jobs",
    "https://www.iimjobs.com/search/monetization-jobs",
]

def parse_min_exp(card_text: str) -> float:
    m = re.search(r"(\d+)\s*-\s*(\d+)\s*yrs?", card_text, re.I)
    if m:
        return float(m.group(1))
    return 0.0

def split_company_title(raw_title: str) -> tuple[str, str]:
    first_line = (raw_title or "").splitlines()[0].strip()
    if " - " in first_line:
        parts = first_line.split(" - ", 1)
        return parts[0].strip(), parts[1].strip()
    return "IIMJobs Company", first_line

async def main():
    raw_cards = []
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp("http://127.0.0.1:9222")
        page = await b.contexts[0].new_page()
        await page.goto("https://www.iimjobs.com/login", wait_until="domcontentloaded", timeout=20000)
        await asyncio.sleep(2)
        await ensure_iimjobs_login(page)

        seen_urls = set()
        for url in SEARCH_URLS:
            print(f"Scanning IIMJobs: {url}")
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=20000)
                await asyncio.sleep(2.5)
                for _ in range(10):
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await asyncio.sleep(1.0)
                cards = await page.evaluate('''() => {
                    const out = [];
                    document.querySelectorAll('a[href*="/j/"]').forEach(a => {
                        const href = a.href.split('?')[0];
                        const text = (a.innerText || '').trim();
                        if (text.length > 4) {
                            out.push({ href, text });
                        }
                    });
                    return out;
                }''')
                for c in cards:
                    if c["href"] not in seen_urls:
                        seen_urls.add(c["href"])
                        raw_cards.append(c)
            except Exception as e:
                print(f"IIMJobs search warning ({url}): {e}")
        await page.close()

    print(f"Collected {len(raw_cards)} unique IIMJobs postings.")

    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cur = conn.cursor()
    existing_urls = set(r[0].split("?")[0] for r in cur.execute("SELECT url FROM jobs").fetchall() if r[0])
    conn.close()

    to_insert = []
    skipped_exp = 0
    skipped_sal = 0
    for c in raw_cards:
        clean_url = c["href"]
        if clean_url in existing_urls:
            continue
        company, title = split_company_title(c["text"])
        min_exp = parse_min_exp(c["text"])
        if min_exp >= 6.0:
            skipped_exp += 1
            continue
        if not is_role_fit(title):
            continue
        is_ok, reason = check_salary_eligibility(c["text"], title=title, company=company)
        if not is_ok:
            skipped_sal += 1
            continue

        h = hashlib.sha256(f"iimjobs::{company}::{title}::{clean_url}".encode()).hexdigest()[:32]
        now_iso = datetime.now(timezone.utc).isoformat()
        to_insert.append(("iimjobs", clean_url.rsplit("-", 1)[-1], clean_url, clean_url, title, company, c["text"], now_iso, h))
        existing_urls.add(clean_url)

    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cur = conn.cursor()
    inserted = []
    for row in to_insert:
        try:
            cur.execute("""
                INSERT INTO jobs (source, source_id, url, apply_url, title, company, location, remote_type, description_text, fetched_at, hash, status)
                VALUES (?, ?, ?, ?, ?, ?, 'India', 'UNKNOWN', ?, ?, ?, 'SHORTLISTED')
            """, row)
            inserted.append(cur.lastrowid)
        except Exception:
            pass
    # Include all unapplied iimjobs IDs in DB
    cur.execute("""
        SELECT j.id FROM jobs j
        LEFT JOIN applications a ON j.id = a.job_id AND a.status IN ('APPLIED', 'applied')
        WHERE j.source = 'iimjobs' AND a.id IS NULL AND (j.status IS NULL OR j.status NOT IN ('SKIPPED', 'skipped'))
        ORDER BY j.id DESC
    """)
    all_pending = [r[0] for r in cur.fetchall()]
    conn.commit()
    conn.close()
    print(f"Inserted {len(inserted)} eligible IIMJobs roles (skipped {skipped_exp} for >=6y exp, {skipped_sal} for <20L salary). Total queued: {len(all_pending)}")
    with open("data/master/iimjobs_ids.txt", "w", encoding="utf-8") as f:
        f.write(" ".join(str(i) for i in all_pending))

if __name__ == "__main__":
    asyncio.run(main())

