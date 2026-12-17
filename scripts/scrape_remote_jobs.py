"""Multi-source Remote Jobs scraper for India / APAC / Global-Remote roles (>= 20 LPA)."""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DB_PATH = os.path.abspath("data/jobpilot.db")
IDS_OUT = os.path.abspath("data/master/remote_job_ids.txt")

TARGET_ROLE_KEYWORDS = [
    "product manager",
    "product management",
    "product ops",
    "product operations",
    "product lead",
    "head of product",
    "director of product",
    "vp of product",
    "strategy",
    "chief of staff",
    "founder's office",
    "founders office",
    "program manager",
    "project manager",
    "business operations",
    "bizops",
    "operations manager",
    "business analyst",
    "analytics manager",
    "management consultant",
    "consultant",
    "growth manager",
    "growth lead",
    "product marketing",
    "general manager",
]

EXCLUDE_ROLE_KEYWORDS = [
    "intern",
    "unpaid",
    "volunteer",
    "software engineer",
    "backend engineer",
    "frontend engineer",
    "full stack",
    "fullstack",
    "devops",
    "sre",
    "qa engineer",
    "test engineer",
    "ui/ux",
    "graphic designer",
    "video editor",
    "recruiter",
    "customer support",
    "support specialist",
    "sdr",
    "bdr",
    "telecaller",
    "account executive",
    "sales representative",
    "sap ",
    "sap,",
    "nurse",
    "physician",
    "doctor",
    "medical",
]

ALLOW_GEO_KEYWORDS = [
    "india",
    "apac",
    "asia",
    "worldwide",
    "anywhere",
    "global",
    "remote (global)",
    "work from anywhere",
    "bengaluru",
    "bangalore",
]

REJECT_GEO_KEYWORDS = [
    "usa only",
    "us only",
    "united states",
    "u.s. only",
    "north america",
    "americas",
    "canada",
    "uk only",
    "united kingdom",
    "europe",
    "eu only",
    "emea",
    "latam",
    "latin america",
    "germany",
    "france",
    "australia only",
    "pst only",
    "est only",
    "slovenia",
    "croatia",
    "serbia",
    "romania",
    "bulgaria",
]


def _parse_usd_or_inr_lpa(text: str, sal_min: Any = None, sal_max: Any = None) -> Tuple[Optional[float], Optional[float]]:
    """Return (min_lpa, max_lpa) in INR Lakhs if salary is explicitly present."""
    try:
        if sal_max is not None and float(sal_max) > 0:
            v_max = float(sal_max)
            v_min = float(sal_min) if sal_min else v_max
            # Heuristic: >= 500000 is INR, 1000..499999 is USD annual
            if v_max >= 500000:
                return v_min / 100000.0, v_max / 100000.0
            if v_max >= 1000:
                return (v_min * 85.0) / 100000.0, (v_max * 85.0) / 100000.0
    except Exception:
        pass

    if not text:
        return None, None
    inr_l = re.findall(r"(?:₹|inr|rs\.?)\s*(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|l\b)", text, re.I)
    if inr_l:
        vals = [float(v) for v in inr_l]
        return min(vals), max(vals)
    usd_k = re.findall(r"\$\s*(\d+(?:\.\d+)?)\s*k", text, re.I)
    if usd_k:
        vals = [float(v) * 0.85 for v in usd_k]
        return min(vals), max(vals)
    usd_raw = re.findall(r"\$\s*(\d{2,3},\d{3})", text)
    if usd_raw:
        vals = [(float(v.replace(",", "")) * 85.0) / 100000.0 for v in usd_raw]
        return min(vals), max(vals)
    return None, None


def is_eligible(title: str, company: str, geo_text: str, desc_text: str, sal_min: Any = None, sal_max: Any = None) -> Tuple[bool, str]:
    t_low = title.lower()
    c_low = company.lower()
    g_low = (geo_text or "").lower().strip()

    if "stripe" in c_low or "pwc" in c_low.split() or "pricewaterhousecoopers" in c_low or "CurrentEmployer" in c_low or "PreviousEmployer" in c_low:
        return False, "excluded_company"
    if any(k in t_low for k in EXCLUDE_ROLE_KEYWORDS) and "product manager" not in t_low:
        return False, "excluded_role"
    if not any(k in t_low for k in TARGET_ROLE_KEYWORDS):
        return False, "not_target_role"

    # Geo check: allow India/Global-Remote OR any international role offering visa sponsorship / relocation
    d_low = (desc_text or "").lower()
    offers_visa = any(vk in d_low for vk in (
        "visa sponsorship", "sponsor visa", "will sponsor", "sponsorship available",
        "relocation support", "relocation assistance", "relocation package", "work permit", "global mobility",
    )) and not any(vn in d_low for vn in ("no visa sponsorship", "not sponsor", "cannot sponsor", "unable to sponsor", "without visa sponsorship"))
    has_allow = any(k in g_low for k in ALLOW_GEO_KEYWORDS)
    has_reject = any(k in g_low for k in REJECT_GEO_KEYWORDS)
    if not offers_visa:
        if has_reject and not any(k in g_low for k in ["india", "worldwide", "anywhere", "global", "apac"]):
            return False, f"geo_restricted ({geo_text})"
        if g_low and not has_allow and not has_reject:
            # e.g. specific city/country like "Berlin" or "Brazil"
            if any(c in g_low for c in ["brazil", "spain", "poland", "netherlands", "australia", "mexico", "argentina", "ireland", "sweden"]):
                return False, f"geo_other ({geo_text})"

    min_lpa, max_lpa = _parse_usd_or_inr_lpa(f"{title} {geo_text} {desc_text[:1000]}", sal_min, sal_max)
    if max_lpa is not None and max_lpa < 20.0:
        return False, f"salary_below_20l ({max_lpa:.1f}L)"

    return True, "ok"


def fetch_himalayas(client: httpx.Client) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for offset in (0, 50):
        try:
            r = client.get(f"https://himalayas.app/jobs/api?limit=50&offset={offset}", timeout=15)
            if r.status_code != 200:
                continue
            for j in r.json().get("jobs", []):
                locs = j.get("locationRestrictions") or []
                geo = ", ".join(locs) if locs else "Worldwide"
                items.append({
                    "source": "HIMALAYAS",
                    "source_id": f"him_{j.get('guid', j.get('applicationLink', ''))[-24:]}",
                    "title": j.get("title", ""),
                    "company": j.get("companyName", "Remote Company"),
                    "location": f"Remote ({geo})",
                    "url": j.get("applicationLink") or j.get("guid") or "",
                    "geo": geo,
                    "desc": re.sub(r"<[^>]+>", " ", j.get("description", "") or "")[:3000],
                    "sal_min": j.get("minSalary"),
                    "sal_max": j.get("maxSalary"),
                })
        except Exception as e:
            print(f"[RemoteScraper] Himalayas offset={offset} error: {e}")
    return items


def fetch_remotive(client: httpx.Client) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for cat in ("product", "business"):
        try:
            r = client.get(f"https://remotive.com/api/remote-jobs?category={cat}", timeout=15)
            if r.status_code != 200:
                continue
            for j in r.json().get("jobs", []):
                geo = j.get("candidate_required_location") or "Worldwide"
                items.append({
                    "source": "REMOTIVE",
                    "source_id": f"rem_{j.get('id')}",
                    "title": j.get("title", ""),
                    "company": j.get("company_name", "Remote Company"),
                    "location": f"Remote ({geo})",
                    "url": j.get("url", ""),
                    "geo": geo,
                    "desc": re.sub(r"<[^>]+>", " ", j.get("description", "") or "")[:3000],
                    "sal_min": None,
                    "sal_max": None,
                })
        except Exception as e:
            print(f"[RemoteScraper] Remotive {cat} error: {e}")
    return items


def fetch_remoteok(client: httpx.Client) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    try:
        r = client.get("https://remoteok.com/api", timeout=15)
        if r.status_code == 200:
            for j in r.json()[1:]:
                if not isinstance(j, dict) or not j.get("position"):
                    continue
                geo = j.get("location") or "Worldwide"
                items.append({
                    "source": "REMOTEOK",
                    "source_id": f"rok_{j.get('id')}",
                    "title": j.get("position", ""),
                    "company": j.get("company", "Remote Company"),
                    "location": f"Remote ({geo})",
                    "url": j.get("apply_url") or j.get("url") or "",
                    "geo": geo,
                    "desc": re.sub(r"<[^>]+>", " ", j.get("description", "") or "")[:3000],
                    "sal_min": j.get("salary_min"),
                    "sal_max": j.get("salary_max"),
                })
    except Exception as e:
        print(f"[RemoteScraper] RemoteOK error: {e}")
    return items


def fetch_wwr_rss(client: httpx.Client) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    feeds = [
        "https://weworkremotely.com/categories/remote-product-jobs.rss",
        "https://weworkremotely.com/categories/remote-management-and-finance-jobs.rss",
    ]
    for url in feeds:
        try:
            r = client.get(url, timeout=15)
            if r.status_code != 200:
                continue
            root = ET.fromstring(r.text)
            for item in root.findall(".//item"):
                raw_title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                region = (item.findtext("region") or "Worldwide").strip()
                desc = re.sub(r"<[^>]+>", " ", item.findtext("description") or "")[:3000]
                if ":" in raw_title:
                    company, title = [x.strip() for x in raw_title.split(":", 1)]
                else:
                    company, title = "Remote Company", raw_title
                items.append({
                    "source": "WWR",
                    "source_id": f"wwr_{hashlib.sha1(link.encode()).hexdigest()[:12]}",
                    "title": title,
                    "company": company,
                    "location": f"Remote ({region})",
                    "url": link,
                    "geo": region,
                    "desc": desc,
                    "sal_min": None,
                    "sal_max": None,
                })
        except Exception as e:
            print(f"[RemoteScraper] WWR {url} error: {e}")
    return items


def fetch_jobicy(client: httpx.Client) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    try:
        r = client.get("https://jobicy.com/api/v2/remote-jobs?count=50", timeout=15)
        if r.status_code == 200:
            for j in r.json().get("jobs", []):
                geo = j.get("jobGeo") or "Worldwide"
                items.append({
                    "source": "JOBICY",
                    "source_id": f"jbc_{j.get('id')}",
                    "title": j.get("jobTitle", ""),
                    "company": j.get("companyName", "Remote Company"),
                    "location": f"Remote ({geo})",
                    "url": j.get("url", ""),
                    "geo": geo,
                    "desc": re.sub(r"<[^>]+>", " ", j.get("jobDescription", "") or "")[:3000],
                    "sal_min": j.get("annualSalaryMin"),
                    "sal_max": j.get("annualSalaryMax"),
                })
    except Exception as e:
        print(f"[RemoteScraper] Jobicy error: {e}")
    return items


def scrape_all() -> None:
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    with httpx.Client(headers=headers, follow_redirects=True) as client:
        raw_items = (
            fetch_himalayas(client)
            + fetch_remotive(client)
            + fetch_remoteok(client)
            + fetch_wwr_rss(client)
            + fetch_jobicy(client)
        )

    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cur = conn.cursor()
    cur.execute("SELECT url FROM jobs WHERE url IS NOT NULL")
    existing_urls = {r[0].split("?")[0].rstrip("/") for r in cur.fetchall() if r[0]}

    now_iso = datetime.now(timezone.utc).isoformat()
    seen = set()
    inserted = 0
    skipped = 0
    eligible_ids: List[int] = []

    for item in raw_items:
        url = (item.get("url") or "").split("?")[0].rstrip("/")
        if not url or not url.startswith("http") or url in seen:
            continue
        seen.add(url)

        ok, _ = is_eligible(
            item["title"], item["company"], item["geo"], item["desc"], item.get("sal_min"), item.get("sal_max")
        )
        if not ok:
            skipped += 1
            continue

        min_lpa, max_lpa = _parse_usd_or_inr_lpa(
            f"{item['title']} {item['geo']} {item['desc'][:1000]}", item.get("sal_min"), item.get("sal_max")
        )
        sal_min_inr = int(min_lpa * 100000) if min_lpa else None
        sal_max_inr = int(max_lpa * 100000) if max_lpa else None

        if url in existing_urls:
            cur.execute("SELECT id, status FROM jobs WHERE url = ?", (url,))
            row = cur.fetchone()
            if row and row[1] not in ("APPLIED",):
                eligible_ids.append(row[0])
            continue

        job_hash = hashlib.sha256(f"{item['source']}|{item['source_id']}|{url}".encode("utf-8")).hexdigest()[:16]
        cur.execute(
            """
            INSERT INTO jobs (
                source, source_id, url, apply_url, title, company, location,
                remote_type, salary_min, salary_max, salary_currency,
                description_text, fetched_at, hash, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'REMOTE', ?, ?, 'INR', ?, ?, ?, 'NEW')
            """,
            (
                item["source"],
                item["source_id"],
                url,
                url,
                item["title"][:200],
                item["company"][:150],
                item["location"][:150],
                sal_min_inr,
                sal_max_inr,
                item["desc"],
                now_iso,
                job_hash,
            ),
        )
        eligible_ids.append(cur.lastrowid)
        existing_urls.add(url)
        inserted += 1

    # Also include existing unapplied REMOTE_BOARD/HIMALAYAS/REMOTIVE/REMOTEOK/WWR/JOBICY jobs
    cur.execute(
        """
        SELECT j.id FROM jobs j
        LEFT JOIN applications a ON j.id = a.job_id AND a.status = 'APPLIED'
        WHERE j.source IN ('HIMALAYAS', 'REMOTIVE', 'REMOTEOK', 'WWR', 'JOBICY', 'REMOTE_BOARD')
          AND j.status != 'SKIPPED' AND a.id IS NULL
        """
    )
    for (jid,) in cur.fetchall():
        if jid not in eligible_ids:
            eligible_ids.append(jid)

    conn.commit()
    conn.close()

    os.makedirs(os.path.dirname(IDS_OUT), exist_ok=True)
    with open(IDS_OUT, "w", encoding="utf-8") as f:
        for jid in eligible_ids:
            f.write(f"{jid}\n")

    print(
        f"Remote Jobs Scrape Summary: raw={len(raw_items)}, unique={len(seen)}, "
        f"inserted={inserted}, skipped={skipped}, queued_ids={len(eligible_ids)}",
        flush=True,
    )


if __name__ == "__main__":
    scrape_all()

