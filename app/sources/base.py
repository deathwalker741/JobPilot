"""Base utilities for job sources: User-Agent, rate limiting, robots.txt check, HTML cleaning."""

from __future__ import annotations

import html
import re
import time
from typing import Dict
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.config import logger

USER_AGENT = "JobPilotPersonalBot/0.1 (+http://localhost:8000; personal job tracker)"

_LAST_HOST_REQUEST: Dict[str, float] = {}
_ROBOTS_CACHE: Dict[str, RobotFileParser] = {}


def respect_rate_limit(url: str, min_interval_sec: float = 2.0) -> None:
    """Ensure at least `min_interval_sec` seconds between requests to the same host."""
    host = urlparse(url).netloc.lower()
    if not host or min_interval_sec <= 0:
        return
    now = time.monotonic()
    last = _LAST_HOST_REQUEST.get(host)
    if last is not None:
        elapsed = now - last
        if elapsed < min_interval_sec:
            time.sleep(min_interval_sec - elapsed)
    _LAST_HOST_REQUEST[host] = time.monotonic()


def is_allowed_by_robots(url: str, timeout: float = 5.0) -> bool:
    """Check if fetching `url` is allowed by the host's robots.txt."""
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return False

    host_root = f"{parsed.scheme}://{parsed.netloc}"
    # Explicitly block scraping of prohibited platforms per Section 1.3 & 4.C
    prohibited_domains = ("linkedin.com", "naukri.com", "indeed.com", "glassdoor.com")
    if any(domain in parsed.netloc.lower() for domain in prohibited_domains):
        return False

    if host_root not in _ROBOTS_CACHE:
        rp = RobotFileParser()
        robots_url = f"{host_root}/robots.txt"
        try:
            with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
                resp = client.get(robots_url)
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                else:
                    rp.allow_all = True
        except Exception:
            rp.allow_all = True
        _ROBOTS_CACHE[host_root] = rp

    return _ROBOTS_CACHE[host_root].can_fetch(USER_AGENT, url)


def http_get_json(url: str, params: dict | None = None, timeout: float = 15.0) -> object:
    """Perform a rate-limited HTTP GET returning parsed JSON."""
    respect_rate_limit(url, min_interval_sec=0.05)  # light throttle for distinct API calls
    with httpx.Client(
        timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=True
    ) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()


def clean_html_to_text(raw_html: str) -> str:
    """Strip HTML tags, unescape entities, and normalize whitespace."""
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    # Replace block tags with newlines
    text = re.sub(r"</?(?:p|div|li|br|ul|ol|h[1-6]|tr)[^>]*>", "\n", unescaped, flags=re.I)
    # Remove all remaining tags
    text = re.sub(r"<[^>]+>", " ", text)
    # Collapse whitespace
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)

