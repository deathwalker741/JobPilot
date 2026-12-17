"""RSS job feeds (WeWorkRemotely, Himalayas, etc.), Gmail job-alert parser, and Paste-URL extractor."""

from __future__ import annotations

import re
from typing import Dict, List

import feedparser
import httpx

from app.config import logger
from app.models import JobPosting
from app.sources.base import USER_AGENT, clean_html_to_text, is_allowed_by_robots

DEFAULT_RSS_FEEDS: Dict[str, str] = {
    "weworkremotely": "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
    "himalayas": "https://himalayas.app/jobs/rss",
}


def parse_rss_feed_content(xml_content: str, source_name: str = "rss") -> List[JobPosting]:
    """Parse RSS/Atom XML string into JobPosting objects."""
    parsed = feedparser.parse(xml_content)
    postings: List[JobPosting] = []
    for idx, entry in enumerate(parsed.entries):
        raw_title = str(entry.get("title", "")).strip()
        link = str(entry.get("link", "")).strip()
        guid = str(entry.get("id") or link or f"{source_name}-{idx}")
        summary = clean_html_to_text(str(entry.get("summary") or entry.get("description", "")))

        # Many RSS feeds format title as "Company: Role Title" or "Role Title at Company"
        company = str(entry.get("author", "")).strip()
        title = raw_title
        if ":" in raw_title and not company:
            parts = raw_title.split(":", 1)
            company, title = parts[0].strip(), parts[1].strip()
        elif " at " in raw_title and not company:
            parts = raw_title.rsplit(" at ", 1)
            title, company = parts[0].strip(), parts[1].strip()

        postings.append(
            JobPosting(
                source=source_name,
                source_id=guid,
                url=link,
                apply_url=link,
                title=title or "Software Engineer",
                company=company or "Remote Company",
                location="Remote",
                remote_type="remote",
                description_text=summary,
            )
        )
    return postings


def fetch_rss_feeds(feeds: Dict[str, str] | None = None) -> List[JobPosting]:
    """Fetch all configured RSS feeds."""
    active_feeds = feeds if feeds is not None else DEFAULT_RSS_FEEDS
    all_postings: List[JobPosting] = []
    for name, url in active_feeds.items():
        try:
            with httpx.Client(timeout=15.0, headers={"User-Agent": USER_AGENT}) as client:
                resp = client.get(url)
                resp.raise_for_status()
                all_postings.extend(parse_rss_feed_content(resp.text, source_name=name))
        except Exception as exc:
            logger.warning("RSS feed '%s' failed softly: %s", name, exc)
    return all_postings


def parse_gmail_alert_emails(raw_emails: List[Dict[str, str]]) -> List[JobPosting]:
    """Parse job-alert emails from LinkedIn, Naukri, Indeed, Instahyre (Section 4.C).
    Each email dict has keys: `id`, `subject`, `body` (HTML or text).
    """
    postings: List[JobPosting] = []
    pattern = re.compile(
        r"(?P<title>[A-Za-z][A-Za-z0-9\s/&,-]{2,60})\s+at\s+"
        r"(?P<company>[A-Za-z0-9][A-Za-z0-9\s.&,-]{1,50})\s*"
        r"(?:\((?P<location>[^)]+)\))?\s*"
        r"(?P<url>https?://[^\s<>\"']+)",
        re.IGNORECASE,
    )

    for email_idx, email_item in enumerate(raw_emails):
        msg_id = email_item.get("id", f"email-{email_idx}")
        body_text = clean_html_to_text(email_item.get("body", ""))
        for match_idx, match in enumerate(pattern.finditer(body_text)):
            url = match.group("url").strip().rstrip(".,;)")
            postings.append(
                JobPosting(
                    source="gmail_alert",
                    source_id=f"{msg_id}-{match_idx}",
                    url=url,
                    apply_url=url,
                    title=match.group("title").strip(),
                    company=match.group("company").strip(),
                    location=(match.group("location") or "Unknown").strip(),
                    description_text=body_text[:1500],
                )
            )
    return postings


def fetch_job_from_pasted_url(url: str, html_override: str | None = None) -> JobPosting:
    """Fetch a public job page pasted by the user in the portal when allowed by robots.txt."""
    if html_override is None and not is_allowed_by_robots(url):
        raise PermissionError(
            f"Direct fetching of {url} is disallowed by robots.txt or platform terms. "
            "Use the 'Send to JobPilot' page-text paste option instead."
        )

    if html_override is not None:
        raw_html = html_override
    else:
        with httpx.Client(
            timeout=15.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True
        ) as client:
            resp = client.get(url)
            resp.raise_for_status()
            raw_html = resp.text

    title_match = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.I | re.S)
    raw_title = clean_html_to_text(title_match.group(1)) if title_match else "Job Posting"
    company = "Company"
    title = raw_title
    if " at " in raw_title:
        title, company = [p.strip() for p in raw_title.rsplit(" at ", 1)]
    elif " - " in raw_title:
        title, company = [p.strip() for p in raw_title.split(" - ", 1)]

    text = clean_html_to_text(raw_html)
    return JobPosting(
        source="manual_url",
        source_id=url,
        url=url,
        apply_url=url,
        title=title,
        company=company,
        location="Unknown",
        description_text=text[:8000],
    )

