import os
import re
import hashlib
import sqlite3
from datetime import datetime, timezone
import yaml

from app.sources.ats import fetch_greenhouse_board, fetch_lever_board, fetch_ashby_board
from app.pipeline.supervisor import is_excluded_company
from scripts.autonomous_job_pilot import check_salary_eligibility

TARGET_YAML = "data/master/target_companies.yaml"
DISCOVERED_YAML = "data/master/discovered_ats_boards.yaml"
DB_PATH = "data/jobpilot.db"

# Role keywords matching FirstName's resume
FIT_KEYWORDS = [
    "strategy", "strategic", "founder", "chief of staff", "bizops", "business operations",
    "program manager", "program management", "project manager", "project management", "pmo",
    "product manager", "product management", "product owner", "product lead", "product analyst",
    "product operations", "product strategy", "ai product", "pricing", "category",
    "revenue operations", "revops", "market access", "commercial", "corporate development",
    "corporate planning", "business analytics", "product analytics", "data analytics",
    "analytics", "business analyst", "data analyst", "business intelligence",
    "operations manager", "operations lead", "central operations", "process excellence",
    "business excellence", "supply chain", "consultant", "consulting", "advisory",
    "transformation", "m&a", "mergers", "due diligence", "growth", "retention",
    "monetization", "insights", "gtm", "go to market", "go-to-market", "partnerships",
    "alliances", "general manager", "ceo office", "ceo's office", "special projects",
    "new initiatives", "eir", "entrepreneur in residence", "e-commerce", "ecommerce",
    "quick commerce", "d2c", "engagement manager", "operations", "marketing",
    "management", "finance", "business development", "customer success",
    "account manager", "brand", "director", "head of", "vp ", "vice president",
    "lead", "manager", "product", "program", "project", "analyst",
]

EXCLUDE_TITLE_KEYWORDS = [
    "software engineer", "frontend", "backend", "full stack", "fullstack", "devops",
    "sre", "site reliability", "ios", "android", "data engineer", "ml engineer",
    "machine learning engineer", "security engineer", "account executive", "sdr",
    "bdr", "sales representative", "recruiter", "talent acquisition", "payroll",
    "paralegal", "legal counsel", "intern", "internship", "graduate", "apprentice",
]

LOCATION_OK_KEYWORDS = [
    "india", "bengaluru", "bangalore", "hyderabad", "mumbai", "pune",
    "gurgaon", "gurugram", "noida", "delhi", "chennai", "remote", "anywhere",
    "apac", "global", "distributed", "work from home",
]

LOCATION_EXCLUDE_STRICT = [
    "united states only", "us only", "usa only", "remote - us", "remote (us)",
    "us remote", "remote, us", "canada only", "uk only", "emea only",
    "europe only", "latam", "brazil", "mexico", "japan", "korea", "china",
]

def is_location_eligible(loc: str, desc: str = "") -> bool:
    l = (loc or "").lower()
    d = (desc or "").lower()
    offers_visa = any(vk in d for vk in (
        "visa sponsorship", "sponsor visa", "will sponsor", "sponsorship available",
        "relocation support", "relocation assistance", "relocation package", "work permit", "global mobility",
    )) and not any(vn in d for vn in ("no visa sponsorship", "not sponsor", "cannot sponsor", "unable to sponsor", "without visa sponsorship"))
    if offers_visa:
        return True
    if any(bad in l for bad in LOCATION_EXCLUDE_STRICT):
        return False
    # Explicit US state abbreviations like ", CA" or ", NY" without remote/india
    if re.search(r",\s*(ca|ny|tx|wa|ma|il|ga|fl|va|co|nc|nj|pa|az|oh|mi|or|ut|mn)\b", l) and "india" not in l and "remote" not in l:
        return False
    return any(ok in l for ok in LOCATION_OK_KEYWORDS)

def is_role_fit(title: str) -> bool:
    t = (title or "").lower()
    if any(ex in t for ex in EXCLUDE_TITLE_KEYWORDS):
        return False
    return any(fit in t for fit in FIT_KEYWORDS)

def merge_target_companies():
    with open(TARGET_YAML, encoding="utf-8") as f:
        existing = yaml.safe_load(f) or {}
    with open(DISCOVERED_YAML, encoding="utf-8") as f:
        discovered = yaml.safe_load(f) or {}

    merged = {}
    for entry in existing.get("companies", []):
        name = entry["name"]
        if is_excluded_company(company=name, url=entry.get("domain", "")):
            continue
        merged[name.lower()] = {
            "name": name,
            "ats": entry["ats"],
            "board_token": entry["board_token"],
            "domain": entry.get("domain", ""),
        }

    for entry in discovered.get("companies", []):
        name = entry["name"]
        if is_excluded_company(company=name):
            continue
        if name.lower() not in merged:
            merged[name.lower()] = {
                "name": name,
                "ats": entry["ats"],
                "board_token": entry["board_token"],
                "domain": "",
            }

    final_list = list(merged.values())
    with open(TARGET_YAML, "w", encoding="utf-8") as f:
        yaml.safe_dump({"companies": final_list}, f, sort_keys=False)
    print(f"Merged target_companies.yaml -> {len(final_list)} verified career boards (Stripe excluded).")
    return final_list

def main():
    companies = merge_target_companies()
    all_postings = []
    for idx, entry in enumerate(companies, 1):
        ats = entry["ats"].lower()
        tok = entry["board_token"]
        name = entry["name"]
        if ats == "greenhouse":
            res = fetch_greenhouse_board(tok, name, limit=150)
        elif ats == "lever":
            res = fetch_lever_board(tok, name, limit=150)
        elif ats == "ashby":
            res = fetch_ashby_board(tok, name, limit=150)
        else:
            res = []
        all_postings.extend(res)

    print(f"Fetched {len(all_postings)} total raw jobs across {len(companies)} career portals.")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    existing_urls = set(r[0] for r in cur.execute("SELECT url FROM jobs").fetchall() if r[0])
    existing_hashes = set(r[0] for r in cur.execute("SELECT hash FROM jobs").fetchall() if r[0])

    inserted_ids = []
    skipped_salary = 0
    for p in all_postings:
        if not is_location_eligible(p.location, p.description_text or ""):
            continue
        if not is_role_fit(p.title):
            continue
        if p.url in existing_urls:
            continue

        # Check salary gate (disclosed or average role benchmark >= 20 LPA)
        is_ok, reason = check_salary_eligibility(p.description_text or "", title=p.title, company=p.company)
        if not is_ok:
            skipped_salary += 1
            continue

        h = hashlib.sha256(f"{p.source}::{p.company}::{p.title}::{p.url}".encode("utf-8")).hexdigest()[:32]
        if h in existing_hashes:
            continue

        now_iso = datetime.now(timezone.utc).isoformat()
        cur.execute("""
            INSERT INTO jobs (source, source_id, url, apply_url, title, company, location, remote_type, description_text, fetched_at, hash, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SHORTLISTED')
        """, (
            p.source, p.source_id, p.url, p.apply_url or p.url,
            p.title, p.company, p.location, p.remote_type or "unknown",
            p.description_text or "", now_iso, h
        ))
        inserted_ids.append(cur.lastrowid)
        existing_urls.add(p.url)
        existing_hashes.add(h)

    conn.commit()
    conn.close()
    print(f"Filtered & Inserted {len(inserted_ids)} strong-fit India/Remote jobs (>= 20 LPA). Skipped {skipped_salary} for < 20 LPA.")
    with open("data/master/new_ats_job_ids.txt", "w", encoding="utf-8") as f:
        f.write(" ".join(str(i) for i in inserted_ids))

if __name__ == "__main__":
    main()

