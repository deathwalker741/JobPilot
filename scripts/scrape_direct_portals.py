"""
Direct Company Career Portal Scraper (First-Post Priority).
Scrapes open India/Remote strong-fit roles directly from official company career portals
listed in data/master/career_portals.yaml before they hit third-party job boards.
"""
import asyncio
import hashlib
import re
import sqlite3
from datetime import datetime, timezone
from typing import List, Dict, Any
import httpx
import yaml
from playwright.async_api import async_playwright

from scripts.ingest_target_portals import is_location_eligible, is_role_fit
from scripts.autonomous_job_pilot import check_salary_eligibility

PORTALS_YAML = "data/master/career_portals.yaml"
DB_PATH = "data/jobpilot.db"

async def fetch_amazon_jobs(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    jobs = []
    for kw in ["Strategy", "Program Manager", "Category Manager", "Product Manager", "Business Operations"]:
        try:
            r = await client.get(
                "https://www.amazon.jobs/en/search.json",
                params={"base_query": kw, "country": "IND", "result_limit": 25},
                timeout=12.0,
            )
            if r.status_code == 200:
                for item in r.json().get("jobs", []):
                    title = item.get("title", "")
                    loc = item.get("normalized_location") or item.get("location") or "India"
                    job_path = item.get("job_path", "")
                    url = f"https://www.amazon.jobs{job_path}" if job_path.startswith("/") else job_path
                    desc = f"{item.get('description_short', '')}\n{item.get('basic_qualifications', '')}"
                    jobs.append({
                        "source": "career_portal_amazon",
                        "source_id": str(item.get("id_icims") or item.get("id") or url),
                        "url": url,
                        "title": title,
                        "company": "Amazon",
                        "location": loc,
                        "description": desc,
                    })
        except Exception as e:
            print(f"Amazon Jobs ({kw}) soft error: {e}")
    return jobs

async def fetch_smartrecruiters_jobs(client: httpx.AsyncClient, company: str, company_id: str) -> List[Dict[str, Any]]:
    jobs = []
    try:
        r = await client.get(
            f"https://api.smartrecruiters.com/v1/companies/{company_id}/postings",
            params={"limit": 100},
            timeout=12.0,
        )
        if r.status_code == 200:
            for item in r.json().get("content", []):
                loc_obj = item.get("location", {}) or {}
                loc = f"{loc_obj.get('city', '')}, {loc_obj.get('country', '')}".strip(", ")
                if loc_obj.get("remote"):
                    loc = f"{loc} (Remote)".strip()
                pid = item.get("id", "")
                url = f"https://jobs.smartrecruiters.com/{company_id}/{pid}"
                jobs.append({
                    "source": "career_portal_smartrecruiters",
                    "source_id": pid,
                    "url": url,
                    "title": item.get("name", ""),
                    "company": company,
                    "location": loc,
                    "description": "",
                })
    except Exception as e:
        print(f"SmartRecruiters ({company}) soft error: {e}")
    return jobs

async def scrape_playwright_career_portal(context, entry: Dict[str, Any]) -> List[Dict[str, Any]]:
    url = entry["career_url"]
    company = entry["company"]
    jobs = []
    page = await context.new_page()
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=20000)
        await asyncio.sleep(3)
        links = await page.evaluate('''() => {
            const out = [];
            document.querySelectorAll('a[href]').forEach(a => {
                const text = (a.innerText || '').trim();
                const href = a.href || '';
                if (text.length > 5 && text.length < 140 && href.startsWith('http')) {
                    if (/job|career|position|opening|role|apply|requisition/i.test(href)) {
                        out.push({ title: text, url: href });
                    }
                }
            });
            return out.slice(0, 120);
        }''')
        for l in links:
            jobs.append({
                "source": "career_portal_direct",
                "source_id": hashlib.md5(l["url"].encode()).hexdigest()[:16],
                "url": l["url"],
                "title": l["title"],
                "company": company,
                "location": "India",
                "description": "",
            })
    except Exception as e:
        print(f"Direct portal scrape ({company}) warning: {e}")
    finally:
        await page.close()
    return jobs

async def main(limit_portals: int = 20):
    with open(PORTALS_YAML, encoding="utf-8") as f:
        portals = (yaml.safe_load(f) or {}).get("portals", [])

    raw_jobs: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0"}) as client:
        print("Polling direct API career portals (Amazon, SmartRecruiters)...")
        raw_jobs.extend(await fetch_amazon_jobs(client))
        for comp, sr_id in [("Visa", "Visa"), ("Freshworks", "Freshworks"), ("BrowserStack", "BrowserStack")]:
            raw_jobs.extend(await fetch_smartrecruiters_jobs(client, comp, sr_id))

    # Also scrape custom direct company career portals via Chrome CDP
    custom_entries = [p for p in portals if p.get("engine") in ("custom", "darwinbox", "avature", "phenom", "microsoft_careers")][:limit_portals]
    if custom_entries:
        try:
            async with async_playwright() as p:
                browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9222")
                context = browser.contexts[0]
                for entry in custom_entries:
                    print(f"Scanning direct portal: {entry['company']} -> {entry['career_url']}")
                    raw_jobs.extend(await scrape_playwright_career_portal(context, entry))
        except Exception as e:
            print(f"CDP browser scan warning: {e}")

    print(f"Collected {len(raw_jobs)} raw direct-portal postings.")

    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cur = conn.cursor()
    existing_urls = set(r[0] for r in cur.execute("SELECT url FROM jobs").fetchall() if r[0])
    conn.close()

    to_insert = []
    for j in raw_jobs:
        if not is_location_eligible(j["location"]):
            continue
        if not is_role_fit(j["title"]):
            continue
        if j["url"] in existing_urls:
            continue
        is_ok, reason = check_salary_eligibility(j["description"], title=j["title"], company=j["company"])
        if not is_ok:
            continue
        h = hashlib.sha256(f"{j['source']}::{j['company']}::{j['title']}::{j['url']}".encode()).hexdigest()[:32]
        now_iso = datetime.now(timezone.utc).isoformat()
        to_insert.append((j["source"], j["source_id"], j["url"], j["url"], j["title"], j["company"], j["location"], j["description"], now_iso, h))
        existing_urls.add(j["url"])

    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cur = conn.cursor()
    inserted = []
    for row in to_insert:
        try:
            cur.execute("""
                INSERT INTO jobs (source, source_id, url, apply_url, title, company, location, remote_type, description_text, fetched_at, hash, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'unknown', ?, ?, ?, 'SHORTLISTED')
            """, row)
            inserted.append(cur.lastrowid)
        except Exception:
            pass
    conn.commit()
    conn.close()
    print(f"Inserted {len(inserted)} new direct-career-portal jobs (>= 20 LPA): {inserted}")
    with open("data/master/direct_portal_job_ids.txt", "w", encoding="utf-8") as f:
        f.write(" ".join(str(i) for i in inserted))

if __name__ == "__main__":
    asyncio.run(main())

