"""Direct company career page ATS plugins: Greenhouse, Lever, and Ashby (Section 4.B)."""

from __future__ import annotations

from typing import List

import httpx

from app.config import logger
from app.models import JobPosting
from app.resume.profile import TargetCompanyEntry, load_target_companies
from app.sources.base import USER_AGENT, clean_html_to_text, http_get_json


def fetch_greenhouse_board(board_token: str, company_name: str, limit: int = 80) -> List[JobPosting]:
    """Fetch jobs from Greenhouse public JSON endpoint:
    https://boards-api.greenhouse.io/v1/boards/{company}/jobs?content=true
    """
    url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs"
    try:
        data = http_get_json(url, params={"content": "true"})
        if not isinstance(data, dict):
            return []
        postings: List[JobPosting] = []
        for item in data.get("jobs", [])[:limit]:
            loc = item.get("location", {}).get("name", "Unknown")
            abs_url = str(item.get("absolute_url", ""))
            postings.append(
                JobPosting(
                    source="greenhouse",
                    source_id=f"{board_token}-{item.get('id')}",
                    url=abs_url,
                    apply_url=abs_url,
                    title=str(item.get("title", "")).strip(),
                    company=company_name,
                    location=str(loc).strip(),
                    description_text=clean_html_to_text(str(item.get("content", ""))),
                )
            )
        return postings
    except Exception as exc:
        logger.warning("Greenhouse board '%s' failed softly: %s", board_token, exc)
        return []


def fetch_lever_board(board_token: str, company_name: str, limit: int = 80) -> List[JobPosting]:
    """Fetch jobs from Lever public JSON endpoint:
    https://api.lever.co/v0/postings/{company}?mode=json
    """
    url = f"https://api.lever.co/v0/postings/{board_token}"
    try:
        data = http_get_json(url, params={"mode": "json"})
        if not isinstance(data, list):
            return []
        postings: List[JobPosting] = []
        for item in data[:limit]:
            if not isinstance(item, dict):
                continue
            categories = item.get("categories", {}) or {}
            loc = categories.get("location") or "Unknown"
            hosted_url = str(item.get("hostedUrl", ""))
            apply_url = str(item.get("applyUrl") or hosted_url)
            desc = clean_html_to_text(
                f"{item.get('descriptionPlain', '')}\n{item.get('additionalPlain', '')}"
            )
            postings.append(
                JobPosting(
                    source="lever",
                    source_id=f"{board_token}-{item.get('id')}",
                    url=hosted_url,
                    apply_url=apply_url,
                    title=str(item.get("text", "")).strip(),
                    company=company_name,
                    location=str(loc).strip(),
                    remote_type=str(item.get("workplaceType", "unknown")).lower(),
                    description_text=desc,
                )
            )
        return postings
    except Exception as exc:
        logger.warning("Lever board '%s' failed softly: %s", board_token, exc)
        return []


def fetch_ashby_board(board_token: str, company_name: str, limit: int = 80) -> List[JobPosting]:
    """Fetch jobs from Ashby public job-board API:
    https://api.ashbyhq.com/posting-api/job-board/{company}
    """
    url = f"https://api.ashbyhq.com/posting-api/job-board/{board_token}"
    try:
        with httpx.Client(timeout=15.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = client.get(url, params={"includeCompensation": "true"})
            resp.raise_for_status()
            data = resp.json()
        if not isinstance(data, dict):
            return []
        postings: List[JobPosting] = []
        for item in data.get("jobs", [])[:limit]:
            job_url = str(item.get("jobUrl") or f"https://jobs.ashbyhq.com/{board_token}/{item.get('id')}")
            apply_url = str(item.get("applyUrl") or job_url)
            is_remote = bool(item.get("isRemote"))
            postings.append(
                JobPosting(
                    source="ashby",
                    source_id=f"{board_token}-{item.get('id')}",
                    url=job_url,
                    apply_url=apply_url,
                    title=str(item.get("title", "")).strip(),
                    company=company_name,
                    location=str(item.get("location", "Remote" if is_remote else "Unknown")).strip(),
                    remote_type="remote" if is_remote else "unknown",
                    description_text=clean_html_to_text(
                        str(item.get("descriptionPlain") or item.get("descriptionHtml", ""))
                    ),
                )
            )
        return postings
    except Exception as exc:
        logger.warning("Ashby board '%s' failed softly: %s", board_token, exc)
        return []


def fetch_all_target_company_ats_jobs(
    companies: List[TargetCompanyEntry] | None = None,
) -> List[JobPosting]:
    """Poll all target companies configured in target_companies.yaml."""
    entries = companies if companies is not None else load_target_companies().companies
    results: List[JobPosting] = []
    for entry in entries:
        ats = entry.ats.lower().strip()
        if ats == "greenhouse":
            results.extend(fetch_greenhouse_board(entry.board_token, entry.name))
        elif ats == "lever":
            results.extend(fetch_lever_board(entry.board_token, entry.name))
        elif ats == "ashby":
            results.extend(fetch_ashby_board(entry.board_token, entry.name))
    return results

