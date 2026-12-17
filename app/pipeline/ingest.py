"""Section 7.1: Ingest, normalize, dedupe (hash + rapidfuzz), and hard-filter job postings."""

from __future__ import annotations

import hashlib
import re
from typing import Dict, List, Optional, Tuple

from rapidfuzz import fuzz
from sqlmodel import Session, select

from app.config import logger
from app.models import Job, JobPosting, JobStatus, RunLog, utcnow
from app.resume.profile import PreferencesConfig, load_preferences
from app.sources.ats import fetch_all_target_company_ats_jobs
from app.sources.base import clean_html_to_text
from app.sources.feeds_and_alerts import fetch_rss_feeds
from app.sources.public_apis import (
    fetch_adzuna_jobs,
    fetch_remoteok_jobs,
    fetch_remotive_jobs,
)

DIRECT_ATS_SOURCES = {"greenhouse", "lever", "ashby"}


def normalize_token(text: str) -> str:
    """Normalize company, title, or location string for consistent hashing and fuzzy comparison."""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    # Strip corporate suffixes
    cleaned = re.sub(r"\b(inc|llc|ltd|corp|corporation|technologies|systems|pvt)\b", "", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def compute_job_hash(company: str, title: str, location: str) -> str:
    """Compute SHA-256 hash of normalized (company, title, location)."""
    key = f"{normalize_token(company)}|{normalize_token(title)}|{normalize_token(location)}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def detect_remote_type(title: str, location: str, description: str, current: str = "unknown") -> str:
    if current in ("remote", "hybrid", "onsite"):
        return current
    combined = f"{title} {location} {description[:600]}".lower()
    if "remote" in combined or "work from home" in combined or "anywhere" in combined:
        return "remote"
    if "hybrid" in combined:
        return "hybrid"
    if "onsite" in combined or "on-site" in combined or "in-office" in combined:
        return "onsite"
    return "unknown"


def parse_salary_regex(text: str) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    """Extract salary min/max/currency via regex rules (saving LLM quota per Section 7.1)."""
    if not text:
        return None, None, None

    # USD pattern: $100,000 - $140,000 or $100k - $140k
    usd_match = re.search(
        r"\$\s*(\d{2,3}(?:,\d{3})+|\d{2,3}k?)\s*(?:-|to|–)\s*\$\s*(\d{2,3}(?:,\d{3})+|\d{2,3}k?)",
        text,
        re.IGNORECASE,
    )
    if usd_match:
        def _to_num(val: str) -> float:
            v = val.lower().replace(",", "").strip()
            return float(v[:-1]) * 1000.0 if v.endswith("k") else float(v)

        return _to_num(usd_match.group(1)), _to_num(usd_match.group(2)), "USD"

    # INR LPA pattern: 20 - 35 LPA
    lpa_match = re.search(
        r"(\d{1,2}(?:\.\d+)?)\s*(?:-|to|–)\s*(\d{1,2}(?:\.\d+)?)\s*LPA",
        text,
        re.IGNORECASE,
    )
    if lpa_match:
        return (
            float(lpa_match.group(1)) * 100000.0,
            float(lpa_match.group(2)) * 100000.0,
            "INR",
        )

    return None, None, None


def normalize_posting(posting: JobPosting) -> JobPosting:
    """Clean HTML, detect remote/hybrid, and parse salary if missing."""
    cleaned_desc = clean_html_to_text(posting.description_text)
    remote = detect_remote_type(posting.title, posting.location, cleaned_desc, posting.remote_type)
    sal_min, sal_max, sal_curr = posting.salary_min, posting.salary_max, posting.salary_currency
    if sal_min is None:
        r_min, r_max, r_curr = parse_salary_regex(cleaned_desc)
        sal_min = r_min
        sal_max = r_max
        sal_curr = r_curr

    return posting.model_copy(
        update={
            "title": posting.title.strip(),
            "company": posting.company.strip(),
            "location": posting.location.strip() or "Unknown",
            "remote_type": remote,
            "salary_min": sal_min,
            "salary_max": sal_max,
            "salary_currency": sal_curr,
            "description_text": cleaned_desc,
        }
    )


def passes_hard_filters(posting: JobPosting, prefs: PreferencesConfig) -> bool:
    """Check if a normalized JobPosting passes hard filters from preferences.yaml."""
    hf = prefs.hard_filters
    company_lower = posting.company.lower()
    if any(excl.lower() in company_lower for excl in hf.exclude_companies):
        return False

    combined_text = f"{posting.title} {posting.description_text}".lower()
    for kw in hf.exclude_keywords:
        if kw.lower() in combined_text:
            return False

    if hf.allowed_remote_types and posting.remote_type not in hf.allowed_remote_types:
        return False

    if hf.salary_floor is not None and posting.salary_max is not None:
        if posting.salary_max < hf.salary_floor:
            return False

    if hf.locations:
        loc_lower = posting.location.lower()
        if posting.remote_type != "remote" and not any(
            allowed.lower() in loc_lower for allowed in hf.locations
        ):
            return False

    return True


def _is_fuzzy_duplicate(candidate: JobPosting, existing: Job, threshold: float = 92.0) -> bool:
    """Return True if candidate matches existing job on company + location and fuzzy title."""
    if normalize_token(candidate.company) != normalize_token(existing.company):
        return False
    if normalize_token(candidate.location) != normalize_token(existing.location):
        return False
    # Different numeric identifiers/levels in titles mean distinct openings
    cand_nums = re.findall(r"\d+", candidate.title)
    exist_nums = re.findall(r"\d+", existing.title)
    if cand_nums != exist_nums:
        return False
    ratio = fuzz.token_sort_ratio(
        normalize_token(candidate.title), normalize_token(existing.title)
    )
    return float(ratio) >= threshold


def ingest_postings(
    session: Session,
    postings: List[JobPosting],
    prefs: Optional[PreferencesConfig] = None,
) -> Dict[str, int]:
    """Normalize, hard-filter, deduplicate (hash + rapidfuzz), and persist JobPostings.
    Prefers direct company ATS apply URLs when merging duplicate postings.
    """
    active_prefs = prefs or load_preferences()
    run_log = RunLog(step="ingest")
    session.add(run_log)
    session.commit()

    existing_jobs: List[Job] = list(session.exec(select(Job)).all())
    by_hash: Dict[str, Job] = {j.hash: j for j in existing_jobs}

    counts = {
        "fetched": len(postings),
        "new": 0,
        "deduped": 0,
        "filtered_out": 0,
    }

    for raw_posting in postings:
        norm = normalize_posting(raw_posting)
        if not passes_hard_filters(norm, active_prefs):
            counts["filtered_out"] += 1
            continue

        job_hash = compute_job_hash(norm.company, norm.title, norm.location)
        matched_job = by_hash.get(job_hash)

        if matched_job is None:
            for ex in existing_jobs:
                if _is_fuzzy_duplicate(norm, ex):
                    matched_job = ex
                    break

        if matched_job is not None:
            counts["deduped"] += 1
            extra = list(matched_job.extra_sources or [])
            if norm.source not in extra and norm.source != matched_job.source:
                extra.append(norm.source)
                matched_job.extra_sources = extra
            # Prefer direct company ATS apply URL over aggregators
            if norm.source in DIRECT_ATS_SOURCES and matched_job.source not in DIRECT_ATS_SOURCES:
                matched_job.apply_url = norm.apply_url or norm.url
                matched_job.url = norm.url
                matched_job.source = norm.source
            if len(norm.description_text) > len(matched_job.description_text):
                matched_job.description_text = norm.description_text
            session.add(matched_job)
        else:
            new_job = Job(
                source=norm.source,
                source_id=norm.source_id,
                url=norm.url,
                apply_url=norm.apply_url or norm.url,
                title=norm.title,
                company=norm.company,
                location=norm.location,
                remote_type=norm.remote_type,
                salary_min=norm.salary_min,
                salary_max=norm.salary_max,
                salary_currency=norm.salary_currency,
                description_text=norm.description_text,
                posted_at=norm.posted_at,
                fetched_at=norm.fetched_at,
                hash=job_hash,
                status=JobStatus.NEW,
                extra_sources=[norm.source],
            )
            session.add(new_job)
            existing_jobs.append(new_job)
            by_hash[job_hash] = new_job
            counts["new"] += 1

    run_log.finished_at = utcnow()
    run_log.counts = counts
    session.add(run_log)
    session.commit()
    logger.info("Ingest completed: %s", counts)
    return counts


def run_all_enabled_sources(session: Session) -> Dict[str, int]:
    """Only LinkedIn sources (LinkedIn Easy Apply + LinkedIn Hiring Posts + Gmail Similar Jobs) are enabled."""
    collected: List[JobPosting] = []
    return ingest_postings(session, collected)
