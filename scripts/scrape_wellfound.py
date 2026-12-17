import asyncio
import hashlib
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from playwright.async_api import async_playwright
from app.pipeline.supervisor import is_excluded_company

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DB_PATH = os.path.abspath("data/jobpilot.db")
IDS_OUT = os.path.abspath("data/master/wellfound_ids.txt")

SEARCH_URLS = [
    "https://wellfound.com/jobs",
    "https://wellfound.com/role/l/product-manager/india",
    "https://wellfound.com/role/l/chief-of-staff/india",
    "https://wellfound.com/role/l/program-manager/india",
    "https://wellfound.com/role/l/business-analyst/india",
    "https://wellfound.com/role/l/operations/india",
    "https://wellfound.com/role/l/product-manager/bengaluru",
    "https://wellfound.com/role/l/product-manager/mumbai",
    "https://wellfound.com/role/l/product-manager/hyderabad",
    "https://wellfound.com/role/l/product-manager/delhi",
    "https://wellfound.com/role/l/product-manager/pune",
    "https://wellfound.com/role/l/project-manager/india",
    "https://wellfound.com/role/l/data-analyst/india",
    "https://wellfound.com/role/l/growth-hacker/india",
    "https://wellfound.com/role/l/marketing/india",
    "https://wellfound.com/role/l/operations/bengaluru",
    "https://wellfound.com/role/l/operations/mumbai",
    "https://wellfound.com/role/l/operations/delhi",
    "https://wellfound.com/role/l/business-analyst/bengaluru",
    "https://wellfound.com/role/l/chief-of-staff/bengaluru",
    "https://wellfound.com/role/l/program-manager/bengaluru",
    "https://wellfound.com/role/l/product-manager/remote",
    "https://wellfound.com/role/l/chief-of-staff/remote",
    "https://wellfound.com/role/l/program-manager/remote",
    "https://wellfound.com/role/l/business-analyst/remote",
    "https://wellfound.com/role/l/operations/remote",
    "https://wellfound.com/role/l/project-manager/remote",
    "https://wellfound.com/role/l/data-analyst/remote",
    "https://wellfound.com/role/l/growth-hacker/remote",
]

TARGET_KEYWORDS = [
    "product", "strategy", "strategic", "chief of staff", "founder", "consultant",
    "consulting", "program", "project", "pmo", "business operations", "bizops",
    "analytics", "analyst", "growth", "operations", "category", "general manager",
    "gtm", "go-to-market", "revenue", "revops", "commercial", "partnerships",
    "alliances", "eir", "entrepreneur in residence", "marketing", "management",
    "brand", "retention", "monetization", "supply chain", "transformation",
    "advisory", "m&a", "corporate development", "ceo office", "special projects",
    "business development", "customer success", "account manager", "finance",
    "director", "head of", "vp ", "vice president", "lead", "manager",
]

EXCLUDE_TITLE_KEYWORDS = [
    "intern", "unpaid", "part-time", "volunteer", "software engineer",
    "backend", "frontend", "full stack", "fullstack", "devops", "sre",
    "qa engineer", "test engineer", "ui/ux", "graphic designer", "video editor",
    "accountant", "recruiter", "hr ", "human resources", "sales representative",
    "sdr", "bdr", "telecaller", "customer support",
]

INDIA_OR_GLOBAL_GEO = [
    "india", "bengaluru", "bangalore", "mumbai", "delhi", "ncr", "gurgaon",
    "gurugram", "hyderabad", "pune", "chennai", "noida", "everywhere",
    "worldwide", "anywhere", "global", "apac", "asia",
]

REJECT_GEO = [
    "united states", "usa only", "us only", "san francisco", "new york",
    "london", "uk only", "berlin", "europe only", "emea", "canada",
    "north america shift", "pst", "est ",
]


def parse_salary_inr_lpa(text: str):
    """Return (min_lpa, max_lpa) in INR Lakhs if salary is explicitly present, else (None, None)."""
    if not text:
        return None, None
    # INR Lakhs: e.g. ₹20L – ₹35L or ₹15L - ₹25L
    inr_l = re.findall(r"₹\s*(\d+(?:\.\d+)?)\s*[lL]", text)
    if inr_l:
        vals = [float(v) for v in inr_l]
        return min(vals), max(vals)
    # INR raw: e.g. ₹10,000 – ₹15,000 (monthly stipend)
    inr_raw = re.findall(r"₹\s*(\d[\d,]{3,})", text)
    if inr_raw:
        vals = [float(v.replace(",", "")) / 100000.0 for v in inr_raw]
        return min(vals), max(vals)
    # USD: e.g. $80k – $120k (1 USD ~ 85 INR -> $1k = 0.85 LPA)
    usd_k = re.findall(r"\$\s*(\d+(?:\.\d+)?)\s*[kK]", text)
    if usd_k:
        vals = [float(v) * 0.85 for v in usd_k]
        return min(vals), max(vals)
    return None, None


def is_eligible(title: str, company: str, card_text: str) -> tuple[bool, str]:
    t_low = title.lower()
    c_low = company.lower()
    full_low = f"{title} {company} {card_text}".lower()

    if is_excluded_company(company=company, title=title):
        return False, "excluded_company"
    if any(k in t_low for k in EXCLUDE_TITLE_KEYWORDS) and "product manager" not in t_low:
        return False, "excluded_role_type"
    if not any(k in t_low for k in TARGET_KEYWORDS):
        return False, "not_target_role"

    if any(rg in full_low for rg in REJECT_GEO) and not any(ig in full_low for ig in ["india", "bengaluru", "bangalore", "everywhere", "worldwide"]):
        return False, "geo_mismatch"

    sal_min, sal_max = parse_salary_inr_lpa(card_text)
    if sal_max is not None and sal_max < 20.0:
        return False, f"salary_below_20l ({sal_max:.1f}L)"

    return True, "ok"


async def scrape():
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cur = conn.cursor()
    cur.execute("SELECT url FROM jobs WHERE url IS NOT NULL")
    existing_urls = {r[0].split("?")[0].rstrip("/") for r in cur.fetchall() if r[0]}
    cur.execute("SELECT job_id FROM applications WHERE status IN ('APPLIED', 'applied') AND job_id IS NOT NULL")
    applied_job_ids = {r[0] for r in cur.fetchall()}

    discovered = {}
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp("http://localhost:9222")
        ctx = b.contexts[0]
        pg = await ctx.new_page()

        # 0. Interactive role & keyword slicing inside logged-in https://wellfound.com/jobs (1,639+ results pool)
        try:
            await pg.goto("https://wellfound.com/jobs", wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(4)
            role_queries = [
                "Operations", "Product Manager", "Project Manager", "Business Analyst",
                "Data Analyst", "Marketing", "Management", "Finance", "Sales",
                "Strategy", "Chief of Staff", "Growth", "Business Development",
                "Program Manager", "Founder's Office", "Category Manager",
                "Consultant", "Customer Success", "Account Manager", "Supply Chain",
                "General Manager", "Product Operations", "Corporate Development",
            ]
            for rq in role_queries:
                try:
                    await pg.evaluate("window.scrollTo(0, 0)")
                    await asyncio.sleep(0.5)
                    role_btn = await pg.query_selector("[data-test='SearchBar-RoleSelect-FocusButton']")
                    if role_btn and await role_btn.is_visible():
                        await role_btn.click()
                        await asyncio.sleep(0.6)
                    inp = await pg.query_selector("input[id*='react-select']")
                    if not inp:
                        continue
                    await inp.focus()
                    for _ in range(6):
                        await pg.keyboard.press("Backspace")
                        await asyncio.sleep(0.08)
                    await pg.keyboard.type(rq, delay=22)
                    await asyncio.sleep(0.8)
                    await pg.keyboard.press("Enter")
                    await asyncio.sleep(0.5)
                    await pg.mouse.click(20, 250)
                    await asyncio.sleep(2.8)
                    for _ in range(15):
                        await pg.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                        await asyncio.sleep(0.85)
                    q_cards = await pg.evaluate("""() => {
                        const out = [];
                        const links = Array.from(document.querySelectorAll('a[href*="/jobs/"]')).filter(a => /\\/jobs\\/\\d{4,}/.test(a.href));
                        for (const a of links) {
                            const href = a.href.split('?')[0].replace(/\\/$/, '');
                            const title = (a.innerText || '').trim().split('\\n')[0].trim();
                            if (!title) continue;
                            let card = a.closest('[class*="styles_component"]') || a.closest('[data-test="StartupResult"]') || a.parentElement?.parentElement?.parentElement;
                            const cardText = (card ? card.innerText : a.parentElement?.innerText || '').trim();
                            let company = 'Startup';
                            if (card) {
                                const compEl = card.querySelector('h2, [class*="companyName"], a[href*="/company/"]');
                                if (compEl && compEl.innerText.trim()) {
                                    company = compEl.innerText.trim().split('\\n')[0].trim();
                                }
                            }
                            out.push({href, title, company, cardText: cardText.slice(0, 500)});
                        }
                        return out;
                    }""")
                    for c in q_cards:
                        if c["href"] not in discovered:
                            discovered[c["href"]] = c
                    print(f"Scraped {len(q_cards)} cards from /jobs role query '{rq}' (total unique so far: {len(discovered)})")
                except Exception as rqe:
                    print(f"Role query '{rq}' warning: {rqe}")
        except Exception as e0:
            print(f"Interactive /jobs slice warning: {e0}")

        for url in SEARCH_URLS:
            try:
                await pg.goto(url, wait_until="domcontentloaded", timeout=30000)
                await asyncio.sleep(4)
                # Scroll down to load more cards (deep scroll on logged-in /jobs feed)
                n_scrolls = 85 if url.endswith("/jobs") else 8
                for _ in range(n_scrolls):
                    await pg.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await asyncio.sleep(1.1)

                cards = await pg.evaluate("""() => {
                    const out = [];
                    const links = Array.from(document.querySelectorAll('a[href*="/jobs/"]')).filter(a => /\\/jobs\\/\\d{4,}/.test(a.href));
                    for (const a of links) {
                        const href = a.href.split('?')[0].replace(/\\/$/, '');
                        const title = (a.innerText || '').trim().split('\\n')[0].trim();
                        if (!title) continue;
                        let card = a.closest('[class*="styles_component"]') || a.closest('[data-test="StartupResult"]') || a.parentElement?.parentElement?.parentElement;
                        const cardText = (card ? card.innerText : a.parentElement?.innerText || '').trim();
                        // Try finding company name inside card
                        let company = 'Startup';
                        if (card) {
                            const compEl = card.querySelector('h2, [class*="companyName"], a[href*="/company/"]');
                            if (compEl && compEl.innerText.trim()) {
                                company = compEl.innerText.trim().split('\\n')[0].trim();
                            }
                        }
                        out.push({href, title, company, cardText: cardText.slice(0, 500)});
                    }
                    return out;
                }""")
                print(f"Scraped {len(cards)} raw cards from {pg.url}")
                for c in cards:
                    if c["href"] not in discovered:
                        discovered[c["href"]] = c
            except Exception as e:
                print(f"Error scraping {url}: {e}")

        await pg.close()

    now_iso = datetime.now(timezone.utc).isoformat()
    inserted = 0
    skipped = 0
    eligible_ids = []

    for href, item in discovered.items():
        ok, reason = is_eligible(item["title"], item["company"], item["cardText"])
        if not ok:
            skipped += 1
            continue

        sal_min, sal_max = parse_salary_inr_lpa(item["cardText"])
        sal_min_inr = int(sal_min * 100000) if sal_min else None
        sal_max_inr = int(sal_max * 100000) if sal_max else None

        if href in existing_urls:
            cur.execute("SELECT id, status FROM jobs WHERE url = ?", (href,))
            row = cur.fetchone()
            if row and row[0] not in applied_job_ids and row[1] in ("NEW", "SHORTLISTED"):
                if row[0] not in eligible_ids:
                    eligible_ids.append(row[0])
            continue

        m = re.search(r"/jobs/(\d+)", href)
        ext_id = f"wf_{m.group(1)}" if m else href.split("/")[-1]
        job_hash = hashlib.sha256(f"WELLFOUND|{ext_id}|{href}".encode("utf-8")).hexdigest()[:16]
        cur.execute(
            """
            INSERT INTO jobs (
                source, source_id, url, apply_url, title, company, location,
                remote_type, salary_min, salary_max, salary_currency,
                description_text, fetched_at, hash, status
            ) VALUES ('WELLFOUND', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'INR', ?, ?, ?, 'NEW')
            """,
            (
                ext_id,
                href,
                href,
                item["title"][:200],
                item["company"][:150],
                "India / Remote",
                "REMOTE" if "remote" in item["cardText"].lower() else "HYBRID",
                sal_min_inr,
                sal_max_inr,
                item["cardText"],
                now_iso,
                job_hash,
            ),
        )
        eligible_ids.append(cur.lastrowid)
        existing_urls.add(href)
        inserted += 1

    # Also include any existing NEW/SHORTLISTED WELLFOUND jobs not yet applied
    cur.execute("SELECT id FROM jobs WHERE source = 'WELLFOUND' AND status IN ('NEW', 'SHORTLISTED')")
    for (jid,) in cur.fetchall():
        if jid not in applied_job_ids and jid not in eligible_ids:
            eligible_ids.append(jid)

    conn.commit()
    conn.close()

    os.makedirs(os.path.dirname(IDS_OUT), exist_ok=True)
    with open(IDS_OUT, "w", encoding="utf-8") as f:
        for jid in eligible_ids:
            f.write(f"{jid}\n")

    print(f"Wellfound Scrape Summary: raw={len(discovered)}, inserted={inserted}, skipped={skipped}, queued_ids={len(eligible_ids)}")


if __name__ == "__main__":
    asyncio.run(scrape())

