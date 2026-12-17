"""Adzuna, Remotive, and RemoteOK public API job sources (Section 4.A)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from app.config import logger, settings
from app.models import JobPosting
from app.sources.base import clean_html_to_text, http_get_json


def fetch_adzuna_jobs(query: str = "python", max_results: int = 50) -> List[JobPosting]:
    """Fetch jobs from Adzuna API (requires free ADZUNA_APP_ID and ADZUNA_APP_KEY)."""
    if not settings.adzuna_app_id or not settings.adzuna_app_key:
        logger.debug("Adzuna API keys not set; skipping live Adzuna call.")
        return []

    country = settings.adzuna_country or "in"
    url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/1"
    params = {
        "app_id": settings.adzuna_app_id,
        "app_key": settings.adzuna_app_key,
        "results_per_page": max_results,
        "what": query,
        "content-type": "application/json",
    }
    try:
        data = http_get_json(url, params=params)
        if not isinstance(data, dict):
            return []
        postings: List[JobPosting] = []
        for item in data.get("results", [])[:max_results]:
            postings.append(
                JobPosting(
                    source="adzuna",
                    source_id=str(item.get("id", "")),
                    url=str(item.get("redirect_url", "")),
                    apply_url=str(item.get("redirect_url", "")),
                    title=str(item.get("title", "")).strip(),
                    company=str(item.get("company", {}).get("display_name", "Unknown")).strip(),
                    location=str(item.get("location", {}).get("display_name", "Unknown")).strip(),
                    salary_min=item.get("salary_min"),
                    salary_max=item.get("salary_max"),
                    description_text=clean_html_to_text(str(item.get("description", ""))),
                )
            )
        return postings
    except Exception as exc:
        logger.warning("Adzuna source failed softly: %s", exc)
        return []


def fetch_remotive_jobs(limit: int = 100) -> List[JobPosting]:
    """Fetch remote software development jobs from Remotive public API."""
    url = "https://remotive.com/api/remote-jobs?category=software-dev"
    try:
        data = http_get_json(url)
        if not isinstance(data, dict):
            return []
        postings: List[JobPosting] = []
        for item in data.get("jobs", [])[:limit]:
            postings.append(
                JobPosting(
                    source="remotive",
                    source_id=str(item.get("id", "")),
                    url=str(item.get("url", "")),
                    apply_url=str(item.get("url", "")),
                    title=str(item.get("title", "")).strip(),
                    company=str(item.get("company_name", "Unknown")).strip(),
                    location=str(item.get("candidate_required_location", "Remote")).strip(),
                    remote_type="remote",
                    description_text=clean_html_to_text(str(item.get("description", ""))),
                )
            )
        return postings
    except Exception as exc:
        logger.warning("Remotive source failed softly: %s", exc)
        return []


def fetch_remoteok_jobs(limit: int = 100) -> List[JobPosting]:
    """Fetch remote jobs from RemoteOK public API."""
    url = "https://remoteok.com/api"
    try:
        data = http_get_json(url)
        if not isinstance(data, list):
            return []
        postings: List[JobPosting] = []
        for item in data[1 : limit + 1]:  # First item in RemoteOK API is legal notice
            if not isinstance(item, dict) or not item.get("id"):
                continue
            tags = ", ".join(item.get("tags", []))
            desc = clean_html_to_text(str(item.get("description", "")))
            if tags:
                desc = f"{desc}\nSkills: {tags}"
            postings.append(
                JobPosting(
                    source="remoteok",
                    source_id=str(item.get("id", "")),
                    url=str(item.get("url", "")),
                    apply_url=str(item.get("apply_url") or item.get("url", "")),
                    title=str(item.get("position", "")).strip(),
                    company=str(item.get("company", "Unknown")).strip(),
                    location=str(item.get("location") or "Remote").strip(),
                    remote_type="remote",
                    salary_min=item.get("salary_min"),
                    salary_max=item.get("salary_max"),
                    salary_currency="USD" if item.get("salary_min") else None,
                    description_text=desc,
                )
            )
        return postings
    except Exception as exc:
        logger.warning("RemoteOK source failed softly: %s", exc)
        return []

