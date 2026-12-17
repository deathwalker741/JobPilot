"""Zero-AI LinkedIn Jobs & LinkedIn 'Hiring Now' Feed/Post Scraper using a persistent Chrome profile."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

from pydantic import BaseModel, Field

from app.config import logger, settings
from app.llm.client import LLMError, llm
from app.models import JobPosting
from app.pipeline.supervisor import (
    extract_true_author_and_salutation,
    get_few_shot_rules_block,
    is_post_or_email_blocked,
    normalize_company_name,
    supervise_and_self_train_linkedin_job,
    supervise_and_self_train_non_ai_post,
)

CHROME_PROFILE_DIR = settings.data_dir / "chrome_profile"

# Target role queries and priority cities (Hyderabad, Bengaluru, Vizag, India, Remote)
DEFAULT_LINKEDIN_ROLE_QUERIES = [
    "Strategy Manager",
    "Founder's Office",
    "Chief of Staff",
    "Strategy Consultant",
    "Associate Consultant",
    "Management Consultant",
    "Consultant - Strategy",
    "Strategy Associate",
    "Deloitte Consultant",
    "EY Consultant",
    "KPMG Consultant",
    "ZS Associates Consultant",
    "Product Manager",
    "Program Manager",
    "Business Analyst",
    "Pricing Strategy",
    "Market Access",
    "Business Analytics Manager",
    "Product Strategy Analyst",
    "Growth Manager",
    "Category Manager",
    "Operations Manager",
    "Deal Desk",
    "FP&A Analyst",
    "Revenue Operations",
    "Project Manager",
]

DEFAULT_LINKEDIN_LOCATIONS = [
    "Hyderabad, Telangana, India",
    "Bengaluru, Karnataka, India",
    "Visakhapatnam, Andhra Pradesh, India",
    "India",
]

DEFAULT_POST_SEARCH_QUERIES = [
    # Top tier consulting firms
    '"hiring" "Consultant" "Deloitte" ("resume" OR "cv" OR "email" OR "mail")',
    '"hiring" "Associate Consultant" "Deloitte"',
    '"hiring" "Consultant" "EY" ("resume" OR "cv" OR "email" OR "mail")',
    '"hiring" "Associate Consultant" "EY"',
    '"hiring" "Consultant" "KPMG" ("resume" OR "cv" OR "email" OR "mail")',
    '"hiring" "Associate Consultant" "KPMG"',
    '"hiring" "Consultant" "ZS Associates"',
    '"hiring" "Associate Consultant" "ZS Associates"',
    '"hiring" ("McKinsey" OR "Bain" OR "BCG") ("Consultant" OR "Analyst" OR "Associate")',
    # Role-specific strategy & consulting
    '"hiring" "Strategy Consultant" ("resume" OR "cv" OR "email" OR "mail")',
    '"hiring" "Management Consultant" ("resume" OR "cv" OR "email" OR "mail")',
    '"hiring" "Associate Consultant" ("Bangalore" OR "Bengaluru" OR "Hyderabad")',
    '"hiring" "Strategy Manager" ("resume" OR "cv" OR "email" OR "mail")',
    '"hiring" "Founder\'s Office" ("resume" OR "cv" OR "email" OR "mail")',
    '"hiring" "Chief of Staff" ("resume" OR "cv" OR "email" OR "mail")',
    '"hiring" "Business Analyst" "Consulting" ("resume" OR "cv" OR "email" OR "mail")',
    # Direct recruiter outreach phrases
    '"share your resume" "Associate Consultant"',
    '"send your resume" "Consultant" ("Bangalore" OR "Hyderabad" OR "India")',
    '"drop your resume" "Strategy" ("resume" OR "cv")',
    '"email your resume" "Consultant" OR "Strategy"',
    # Tech & Product strategy
    '"hiring" "Product Manager" ("resume" OR "cv" OR "email") ("Bangalore" OR "Hyderabad")',
    '"hiring" "Program Manager" ("resume" OR "cv" OR "email") ("Bangalore" OR "Hyderabad")',
    '"hiring" "Category Manager" ("resume" OR "cv" OR "email")',
    # Fast-application posts with forms or direct emails
    '"hiring" "Associate Consultant" ("forms.gle" OR "docs.google" OR "gmail.com")',
    '"hiring" "Strategy" ("forms.gle" OR "docs.google" OR "gmail.com")',
    '"hiring" "Founder\'s Office" ("forms.gle" OR "gmail.com")',
    '"hiring" "Product Manager" ("send your resume" OR "share your resume" OR "drop your resume")',
    '"hiring" "Program Manager" ("send your resume" OR "share your resume" OR "drop your resume")',
    '"hiring" "Project Manager" ("send your resume" OR "share your resume") ("Bangalore" OR "Hyderabad" OR "Mumbai" OR "Gurgaon")',
    '"hiring" "Business Analyst" ("send your resume" OR "share your resume") ("Bangalore" OR "Hyderabad" OR "Mumbai" OR "Gurgaon")',
    '"hiring" "Business Operations" ("resume" OR "cv" OR "email")',
    '"hiring" "Operations Manager" ("send your resume" OR "share your resume") ("Bangalore" OR "Hyderabad" OR "Mumbai")',
    '"hiring" "Analytics Manager" ("resume" OR "cv" OR "email")',
    '"hiring" "Growth Manager" ("resume" OR "cv" OR "email")',
    '"hiring" "General Manager" "Strategy" ("resume" OR "cv")',
    '"hiring" "Engagement Manager" ("resume" OR "cv" OR "email")',
    '"hiring" "Senior Consultant" ("Deloitte" OR "EY" OR "KPMG") ("resume" OR "cv")',
    '"hiring" "Consultant" ("Gurugram" OR "Gurgaon" OR "Mumbai" OR "Pune") ("resume" OR "cv")',
    '"hiring" "Product Owner" ("send your resume" OR "share your resume")',
    '"hiring" "PMO" ("send your resume" OR "share your resume") ("Bangalore" OR "Hyderabad" OR "India")',
]

EMAIL_REGEX = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
IGNORED_EMAIL_PREFIXES = ("noreply@", "no-reply@", "support@", "privacy@", "press@", "help@")

IRRELEVANT_POST_KEYWORDS = (
    "civil engineer",
    "site engineer",
    "structural engineer",
    "mechanical engineer",
    "electrical engineer",
    "autocad",
    "revit",
    "registered nurse",
    "staff nurse",
    "b.pharm",
    "d.pharm",
    "pharmacist",
    "cabin crew",
    "front office executive",
    "graphic designer",
    "video editor",
    "telecaller",
    "bpo voice",
    "delivery boy",
    "java developer",
    "dotnet developer",
    ".net developer",
    "ios developer",
    "android developer",
    "react native developer",
    "devops engineer",
    "qa automation tester",
    "selenium tester",
)

BOGUS_ROLE_PHRASES = (
    "passionate individuals",
    "passionate people",
    "talented individuals",
    "talented people",
    "immediate joiners",
    "dynamic individuals",
    "candidates",
    "freshers",
    "professionals",
    "multiple roles",
    "various roles",
    "following roles",
    "below roles",
    "openings",
    "you",
    "someone",
    "rockstar",
    "folks",
)

NON_HUMAN_GREETING_TOKENS = {
    "linkedin",
    "feed",
    "post",
    "hiring",
    "urgent",
    "we",
    "our",
    "team",
    "company",
    "civil",
    "tech",
    "digital",
    "global",
    "india",
    "jobs",
    "careers",
    "opportunity",
    "opening",
    "looking",
    "hello",
    "hi",
    "dear",
    "greeting",
    "alert",
    "update",
    "admin",
    "hr",
    "recruiter",
    "talent",
}

STRICT_ROLE_TITLE_PATTERNS = [
    r"\b((?:Senior\s+|Lead\s+|Associate\s+|Principal\s+|Assistant\s+|Deputy\s+|VP\s+|AVP\s+)?(?:Manager\s*[-–—]?\s*Founder'?s\s+Office|Founder'?s\s+Office\s+(?:Associate|Manager|Lead|Analyst)|Strategy\s+(?:& Operations\s+)?(?:Consultant|Manager|Analyst|Associate)|Associate\s+Consultant|Management\s+Consultant|Pricing\s+(?:&\s*Commercial\s+|Strategy\s+)?(?:Manager|Analyst|Lead|Specialist)|Market\s+Access\s+(?:Manager|Analyst|Consultant|Lead)|Business\s+(?:Strategy\s+)?Analyst|Product\s+(?:Strategy\s+|Data\s+)?(?:Manager|Analyst)|Program\s+Manager|Growth\s+(?:Strategy\s+)?Manager|Chief\s+of\s+Staff|Deal\s+Desk\s+(?:Manager|Analyst|Specialist)|FP&A\s+(?:Manager|Analyst)|Commercial\s+(?:Strategy\s+)?Manager|Revenue\s+Operations\s+(?:Manager|Analyst)))\b",
]

JOB_ID_PATTERNS = [
    r"\b(?:Job\s*ID|Req(?:uisition)?\s*ID|Ref(?:erence)?\s*(?:ID|No|Code)|Job\s*Code|Role\s*ID)\s*[:#\-–]?\s*([A-Za-z0-9_\-]{3,20})\b",
    r"\b(JR[-_]?\d{4,10}|REQ[-_]?\d{4,10}|JOB[-_]?\d{4,10}|R[-_]?\d{5,10})\b",
]


class HiringPostLLMExtract(BaseModel):
    is_relevant_mba_strategy_analytics_product_role: bool = Field(
        description="True ONLY if the post is hiring for Strategy, Consulting, Founder's Office, Chief of Staff, Product/Program Management, Business/Data Analytics, Pricing, Market Access, Deal Desk, or FP&A/Finance. False for Civil/Mechanical Engineering, Pure Software Dev, Nursing, etc."
    )
    role_title: str = Field(
        description="Clean job title ONLY (e.g. 'Manager - Founder\\'s Office', 'Associate Consultant', 'Senior Business Analyst', 'Product Manager'). Never include filler words like 'passionate individuals'."
    )
    job_id: str = Field(
        default="",
        description="Job ID, Req ID, or Reference Code if explicitly mentioned in the post; otherwise empty string ''.",
    )
    company: str = Field(
        default="",
        description="Hiring company name if mentioned or inferable from email domain; otherwise 'Hiring Organization'.",
    )
    recruiter_first_name: str = Field(
        default="Hiring Team",
        description="Recruiter's human first name if clear, otherwise 'Hiring Team'.",
    )
    location: str = Field(
        default="Bengaluru / Hyderabad / India",
        description="Job location city.",
    )


def free_chrome_profile_locks(profile_dir: Optional[Path] = None) -> None:
    """Safely terminate any orphaned background Chrome processes locking the profile directory and clear stale lock files."""
    p_dir = profile_dir or CHROME_PROFILE_DIR
    target_str = str(p_dir.resolve()).replace("/", "\\").lower()
    try:
        import subprocess
        ps_cmd = (
            f"Get-CimInstance Win32_Process -Filter \"name = 'chrome.exe'\" | "
            f"Where-Object {{ $_.CommandLine -and $_.CommandLine.ToLower().Contains('{target_str}') }} | "
            f"ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, timeout=5)
    except Exception:
        pass

    for fname in ("SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"):
        fpath = p_dir / fname
        try:
            if fpath.exists():
                fpath.unlink(missing_ok=True)
        except Exception:
            pass


def get_chrome_profile_dir() -> Path:
    CHROME_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    free_chrome_profile_locks(CHROME_PROFILE_DIR)
    return CHROME_PROFILE_DIR


def _is_clean_role_title(cand: str) -> bool:
    c = (cand or "").strip()
    if not (3 <= len(c) <= 65):
        return False
    low = c.lower()
    if "http://" in low or "https://" in low or "@" in low:
        return False
    if any(b in low for b in BOGUS_ROLE_PHRASES):
        return False
    valid_nouns = (
        "manager",
        "consultant",
        "analyst",
        "associate",
        "founder",
        "staff",
        "lead",
        "specialist",
        "director",
        "strategist",
        "partner",
        "head",
        "officer",
        "executive",
        "intern",
        "controller",
    )
    return any(n in low for n in valid_nouns)


def extract_hiring_post_metadata(
    post_text: str,
    author_header: str = "",
    post_url: str = "",
    use_llm: Optional[bool] = None,
) -> Optional[Dict[str, str]]:
    """Parse a LinkedIn 'Hiring Now' feed post using Gemini Flash-Lite (least token-consuming model)
    with strict deterministic validation and fallback.
    Returns None if the post does not contain a valid actionable email address or is irrelevant.
    """
    text_clean = (post_text or "").strip()
    if not text_clean:
        return None

    # De-obfuscate emails like name [at] company [dot] com or name(at)company.com
    deobf_text = re.sub(r"\s*\[at\]\s*|\s*\(at\)\s*|\s+at\s+", "@", text_clean, flags=re.I)
    deobf_text = re.sub(r"\s*\[dot\]\s*|\s*\(dot\)\s*|\s+dot\s+", ".", deobf_text, flags=re.I)

    emails = [
        e.strip(".,;:()[]<>\"'")
        for e in EMAIL_REGEX.findall(deobf_text)
        if not any(e.lower().startswith(p) for p in IGNORED_EMAIL_PREFIXES)
    ]

    form_urls: List[str] = []
    # Match shortlinks and forms first (with or without https://)
    for u in re.findall(
        r"(?:https?://)?(?:forms\.gle|docs\.google\.com/forms|airtable\.com|[\w-]+\.typeform\.com|tally\.so|lnkd\.in|bit\.ly|[\w.-]+\.(?:greenhouse\.io|lever\.co|ashbyhq\.com|workable\.com|notion\.site))/[^\s,;\"'<>)]+",
        text_clean,
        re.I,
    ):
        clean_u = u.strip(".,;:()[]<>\"'")
        if not clean_u.startswith("http"):
            clean_u = "https://" + clean_u
        if clean_u not in form_urls:
            form_urls.append(clean_u)

    if not form_urls:
        for u in re.findall(r"https?://[^\s,;\"'<>)]+", text_clean, re.I):
            clean_u = u.strip(".,;:()[]<>\"'")
            low_u = clean_u.lower()
            if not any(ign in low_u for ign in ("linkedin.com/in/", "linkedin.com/company/", "linkedin.com/feed", "linkedin.com/pulse")):
                form_urls.append(clean_u)
                break

    profile_urls = re.findall(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9._%-]+/?", text_clean, re.I)
    dm_signals = ("dm me", "dm for", "direct message", "message me", "reach out", "connect with me", "inbox me", "drop a message", "ping me")

    if not emails and not form_urls:
        if profile_urls and any(sig in text_clean.lower() for sig in dm_signals):
            apply_channel = "connect_dm"
            recipient_email = ""
            apply_url = profile_urls[0].rstrip("/")
        else:
            return None
    elif emails:
        apply_channel = "email"
        recipient_email = emails[0]
        apply_url = f"mailto:{recipient_email}"
    else:
        apply_channel = "form"
        recipient_email = ""
        apply_url = form_urls[0]

    low = text_clean.lower()
    # Reject clearly irrelevant trades (e.g. civil engineering, nursing, etc.)
    if any(irrel in low for irrel in IRRELEVANT_POST_KEYWORDS):
        return None

    hiring_signals = (
        "hiring",
        "opening",
        "looking for",
        "resume",
        "cv",
        "apply",
        "join our team",
        "join us",
        "drop your",
        "share your",
        "send your",
        "founder's office",
        "founders office",
        "strategy",
        "analyst",
        "consultant",
        "manager",
        "fill the form",
        "google form",
        "form link",
    )
    if not any(sig in low for sig in hiring_signals):
        return None

    email_domain = recipient_email.split("@")[-1].lower() if recipient_email else ""

    # Check supervised block rules (excluded companies, collabs@, irrelevant roles/internships)
    block_target = recipient_email or apply_url
    if is_post_or_email_blocked(block_target, text_clean):
        return None

    # 1. Deterministic baseline extraction
    generic_domains = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "rediffmail.com"}
    company = ""
    if email_domain and email_domain not in generic_domains:
        domain_stem = email_domain.split(".")[0]
        if len(domain_stem) >= 3 and domain_stem not in ("jobs", "careers", "info", "hr", "work", "mail"):
            company = normalize_company_name(domain_stem.replace("-", " ").title())

    if not company:
        m_comp = re.search(
            r"(?:at|join)\s+([A-Z][A-Za-z0-9&.\s]{2,25}?)(?:\s+in\b|\s+is\b|\s+we\b|\s+as\b|[.,!\n|])",
            text_clean,
        )
        if m_comp:
            cand_comp = m_comp.group(1).strip()
            if cand_comp.lower() not in ("our team", "us", "the team", "a fast", "we look for"):
                company = normalize_company_name(cand_comp)
    if not company:
        company = "Hiring Organization"

    poster_name = extract_true_author_and_salutation(
        text_clean, author_header, recipient_email, company_name=company
    )

    role_title = ""
    for pat in STRICT_ROLE_TITLE_PATTERNS:
        m_role = re.search(pat, text_clean, re.I)
        if m_role:
            cand = m_role.group(1).strip(" -–:.,|\n")
            if _is_clean_role_title(cand):
                role_title = cand
                break

    job_id = ""
    for jpat in JOB_ID_PATTERNS:
        m_jid = re.search(jpat, text_clean, re.I)
        if m_jid:
            cand_jid = m_jid.group(1).strip()
            if any(ch.isdigit() for ch in cand_jid):
                job_id = cand_jid
                break

    location = "Bengaluru / Hyderabad / India"
    for city in ("Hyderabad", "Bengaluru", "Bangalore", "Visakhapatnam", "Vizag", "Mumbai", "Pune", "Gurugram", "Gurgaon", "Delhi", "Chennai", "Remote"):
        if re.search(rf"\b{city}\b", text_clean, re.I):
            location = f"{city}, India" if city != "Remote" else "Remote, India"
            break

    # 2. Compact Gemini Flash-Lite extraction (if AI mode is enabled)
    should_use_llm = use_llm if use_llm is not None else settings.is_ai_enabled()
    if should_use_llm:
        try:
            compact_prompt = (
                f"Author header: {author_header[:100]}\n"
                f"Email: {recipient_email}\n"
                f"Post:\n{text_clean[:900]}"
            )
            extracted = llm(
                compact_prompt,
                schema=HiringPostLLMExtract,
                task="linkedin_post_extract",
                system_prompt=(
                    "Extract structured hiring metadata from this LinkedIn post. "
                    "Set is_relevant_mba_strategy_analytics_product_role=false if the post is for "
                    "civil/mechanical engineers, nurses, accountants, internships, influencer collabs, "
                    "pure coding-only software developers, or blue-collar roles."
                    + get_few_shot_rules_block()
                ),
                max_retries=2,
                timeout=18.0,
            )
            if not extracted.is_relevant_mba_strategy_analytics_product_role:
                logger.info("Skipping non-relevant LinkedIn post for %s (%s)", recipient_email, extracted.role_title)
                return None
            if is_post_or_email_blocked(recipient_email, text_clean, extracted.role_title):
                logger.info("Skipping blocked role/post for %s (%s)", recipient_email, extracted.role_title)
                return None
            if _is_clean_role_title(extracted.role_title):
                role_title = extracted.role_title.strip()
            if extracted.company and len(extracted.company.strip()) >= 2:
                company = normalize_company_name(extracted.company.strip())
            rec_first = re.sub(r"[^A-Za-z ]", "", extracted.recruiter_first_name or "").strip()
            if (
                rec_first
                and rec_first.split()[0].lower() not in NON_HUMAN_GREETING_TOKENS
                and rec_first.split()[0].lower() not in company.lower()
            ):
                poster_name = rec_first.split()[0].title()
            if extracted.location:
                location = extracted.location.strip()
        except LLMError as exc:
            logger.debug("Gemini Flash-Lite post extract fallback: %s", exc)

    if not _is_clean_role_title(role_title):
        # Fallback based on keywords in the post
        if "founder" in low or "chief of staff" in low:
            role_title = "Manager - Founder's Office"
        elif "pricing" in low:
            role_title = "Pricing & Strategy Manager"
        elif "market access" in low:
            role_title = "Market Access & Strategy Consultant"
        elif "product" in low:
            role_title = "Product Strategy & Operations Manager"
        elif "program" in low:
            role_title = "Program Manager - Strategy & Execution"
        elif "analyst" in low or "analytics" in low:
            role_title = "Senior Business & Strategy Analyst"
        elif "consultant" in low or "strategy" in low:
            role_title = "Associate Consultant - Strategy"
        else:
            return None

    result_meta = {
        "recipient_email": recipient_email,
        "apply_url": apply_url,
        "apply_channel": apply_channel,
        "poster_name": poster_name,
        "company": company,
        "role_title": role_title,
        "job_id": job_id,
        "location": location,
        "custom_subject": "",
        "post_text": text_clean,
        "post_url": post_url or apply_url,
    }

    # Parallel Supervisor & Self-Trainer: audit and train `data/learned_corrections.json`
    is_approved, corrected_meta, lessons = supervise_and_self_train_non_ai_post(text_clean, result_meta)
    for lesson in lessons:
        logger.info("[SUPERVISOR LEARNED] %s", lesson)
    if not is_approved:
        return None
    return corrected_meta


def scrape_linkedin_jobs_with_page(
    page: Any,
    queries: Optional[List[str]] = None,
    locations: Optional[List[str]] = None,
    max_per_query: int = 18,
) -> List[JobPosting]:
    """Use an active logged-in Playwright page to search LinkedIn Jobs (`f_AL=true` Easy Apply)
    across India, Bengaluru, Hyderabad, and Vizag and return normalized JobPosting items.
    Supports LinkedIn's 2026 `/jobs/search-results/` left-pane `<div role="button">` Easy Apply cards
    as well as `/jobs/view/<id>` links.
    """
    active_queries = queries or DEFAULT_LINKEDIN_ROLE_QUERIES
    # LinkedIn GeoIds: India (102713980), Bengaluru (105214831), Hyderabad (105556991)
    geo_configs = [
        ("102713980", "India"),
        ("105214831", "Bengaluru, Karnataka, India"),
        ("105556991", "Hyderabad, Telangana, India"),
    ]
    postings: List[JobPosting] = []
    seen_ids: set[str] = set()

    for geo_id, default_loc in geo_configs:
        for q in active_queries:
            if len(postings) >= 240:
                break
            search_url = (
                f"https://www.linkedin.com/jobs/search-results/?keywords={quote_plus(q)}"
                f"&geoId={geo_id}&f_AL=true"
            )
            try:
                page.goto(search_url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(3200)

                # Scroll job list to load lazy cards
                page.mouse.wheel(0, 1400)
                page.wait_for_timeout(900)

                # Find all 2026 Easy Apply job cards in the left pane (`div[role="button"]` containing 'Easy Apply')
                cards = page.locator("div[role='button']:has-text('Easy Apply')").all()
                collected_for_query = 0
                for card in cards:
                    if collected_for_query >= max_per_query or len(postings) >= 240:
                        break
                    try:
                        if not card.is_visible():
                            continue
                        card_text = card.inner_text().strip()
                        if len(card_text) < 20 or len(card_text) > 420:
                            continue
                        if "\nApplied\n" in card_text or card_text.endswith("Applied"):
                            continue

                        lines = [ln.strip() for ln in card_text.splitlines() if ln.strip() and ln.strip() != "·"]
                        if len(lines) < 3:
                            continue
                        raw_title = re.sub(r"\s*\(Verified job\)\s*$", "", lines[0], flags=re.I).strip()
                        # If line 1 is duplicate of line 0, company is line 2, else line 1
                        idx_comp = 2 if (len(lines) > 2 and lines[1].startswith(raw_title[:15])) else 1
                        comp_txt = lines[idx_comp] if idx_comp < len(lines) else "LinkedIn Employer"
                        loc_txt = lines[idx_comp + 1] if (idx_comp + 1) < len(lines) else default_loc

                        card.click(timeout=2000)
                        page.wait_for_timeout(650)

                        m_jid = re.search(r"currentJobId=(\d+)", page.url)
                        if not m_jid:
                            # Fallback: look for /jobs/view/<id> link in right pane
                            a_view = page.locator("a[href*='/jobs/view/']").first
                            if a_view.count() > 0:
                                m_jid = re.search(r"/jobs/view/(\d+)", a_view.get_attribute("href") or "")
                        if not m_jid:
                            continue

                        jid = m_jid.group(1)
                        if jid in seen_ids:
                            continue
                        seen_ids.add(jid)

                        full_url = f"https://www.linkedin.com/jobs/view/{jid}/"
                        desc_txt = f"{raw_title} at {comp_txt} ({loc_txt})\n{card_text}"
                        try:
                            main_el = page.locator("main").first
                            if main_el.count() > 0:
                                desc_txt = main_el.inner_text().strip()[:5000]
                        except Exception:
                            pass

                        ok_job, job_lessons = supervise_and_self_train_linkedin_job(raw_title, comp_txt, desc_txt)
                        for jl in job_lessons:
                            logger.info("[SUPERVISOR LEARNED] %s", jl)
                        if not ok_job:
                            continue

                        postings.append(
                            JobPosting(
                                source="linkedin",
                                source_id=f"li-job-{jid}",
                                url=full_url,
                                apply_url=full_url,
                                title=raw_title,
                                company=comp_txt,
                                location=loc_txt,
                                description_text=desc_txt[:6000],
                            )
                        )
                        collected_for_query += 1
                    except Exception:
                        continue
            except Exception as exc:
                logger.warning("LinkedIn job search (%s in %s) skipped softly: %s", q, default_loc, exc)

    return postings


def scrape_linkedin_hiring_posts_with_page(
    page: Any,
    scroll_feed_passes: int = 15,
    post_queries: Optional[List[str]] = None,
) -> List[JobPosting]:
    """Scan both the user's LinkedIn Home Feed (`linkedin.com/feed/`) and targeted Latest
    Content Search results for 'Hiring Now' posts (both direct recruiter emails and application forms).
    Uses 2026-compatible `'Feed post'` semantic block splitting so obfuscated CSS classes never break it.
    """
    postings: List[JobPosting] = []
    seen_keys: set[str] = set()

    def _collect_posts_on_current_page() -> None:
        # Click '...more' / 'see more' buttons so full post texts & email addresses / form links are revealed
        try:
            more_btns = page.locator(
                "button:has-text('…more'), button:has-text('...more'), "
                "button:has-text('see more'), span.feed-shared-inline-show-more-text__button, "
                "button.feed-shared-inline-show-more-text__button"
            ).all()
            for btn in more_btns[:35]:
                try:
                    if btn.is_visible():
                        btn.click(timeout=600)
                except Exception:
                    pass
        except Exception:
            pass

        blocks: List[str] = []

        # 1. Inspect individual post container cards in DOM for high-fidelity extraction
        try:
            post_cards = page.locator(
                "div.feed-shared-update-v2, div[data-activity-urn], div.occludable-update, "
                "div[data-view-name='feed-full-update'], div[data-urn*='activity'], "
                "li.artdeco-list__item, div.search-results-container div.feed-shared-update-v2"
            ).all()
            for card in post_cards[:120]:
                try:
                    c_txt = card.inner_text().strip()
                    # Also collect any external apply links or mailto hrefs attached to the card
                    for a_el in card.locator("a[href]").all()[:8]:
                        try:
                            href = (a_el.get_attribute("href") or "").strip()
                            if any(k in href for k in ("forms.gle", "docs.google", "airtable.com", "typeform.com", "tally.so", "lnkd.in", "bit.ly", "greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "mailto:")):
                                c_txt += f"\nApply Link: {href}\n"
                        except Exception:
                            pass
                    if len(c_txt) > 35 and c_txt not in blocks:
                        blocks.append(c_txt)
                except Exception:
                    pass
        except Exception:
            pass

        # 2. Extract 2026 obfuscated Home Feed / Content Search post blocks via 'Feed post' semantic split + link enrichment
        try:
            feed_blocks = page.evaluate("""() => {
                const root = document.querySelector('main#workspace') || document.querySelector('main') || document.body;
                if (!root) return [];
                const rawMain = root.innerText || '';
                const parts = rawMain.split(/(?:\\bFeed post\\b|\\bLike Comment Repost\\b|\\bLike\\s+Comment\\s+Share\\b)/);
                const links = Array.from(root.querySelectorAll('a[href]')).map(a => ({
                    href: a.href || '',
                    text: (a.innerText || '').trim()
                })).filter(l => /forms\\.gle|docs\\.google|airtable\\.com|typeform\\.com|tally\\.so|lnkd\\.in|bit\\.ly|greenhouse\\.io|lever\\.co|ashbyhq\\.com|workable\\.com|mailto:|linkedin\\.com\\/in\\//i.test(l.href));

                return parts.map(p => {
                    let s = p.trim();
                    if (s.length <= 40) return '';
                    for (const l of links) {
                        if (l.text && s.includes(l.text) && !s.includes(l.href)) {
                            const tag = /linkedin\\.com\\/in\\//i.test(l.href) ? 'Poster Profile: ' : 'Apply Link: ';
                            s += '\\n' + tag + l.href + '\\n';
                        }
                    }
                    return s;
                }).filter(Boolean);
            }""")
            for sb_clean in feed_blocks:
                if sb_clean not in blocks:
                    blocks.append(sb_clean)
        except Exception:
            pass

        for blk in blocks:
            blk_clean = blk.strip()
            if len(blk_clean) < 40:
                continue
            lines = [ln.strip() for ln in blk_clean.splitlines() if ln.strip()]
            author_line = lines[0] if lines else ""
            meta = extract_hiring_post_metadata(blk_clean, author_header=author_line, post_url=page.url)
            if not meta:
                continue
            apply_channel = meta.get("apply_channel", "email")
            apply_url = meta.get("apply_url") or f"mailto:{meta.get('recipient_email', '')}"
            post_key = (meta.get("recipient_email") or apply_url).lower()
            if not post_key or post_key in seen_keys:
                continue
            seen_keys.add(post_key)

            import hashlib
            unique_hash = hashlib.md5(post_key.encode("utf-8")).hexdigest()[:12]
            source_id = f"li-post-{unique_hash}"

            post_tag = "[LINKEDIN HOME FEED POST]" if "/feed" in (meta.get("post_url") or "").lower() else "[LINKEDIN HIRING POST]"
            enriched_desc = (
                f"{post_tag}\n"
                f"Poster: {meta['poster_name']}\n"
                f"Channel: {apply_channel}\n"
                f"Recipient / Target: {meta.get('recipient_email') or apply_url}\n"
                f"Job ID: {meta.get('job_id', '')}\n"
                f"Custom Subject: {meta.get('custom_subject', '')}\n"
                f"Post URL: {meta['post_url']}\n\n"
                f"{meta['post_text']}"
            )
            postings.append(
                JobPosting(
                    source="linkedin_post",
                    source_id=source_id,
                    url=meta["post_url"],
                    apply_url=apply_url,
                    title=meta["role_title"],
                    company=meta["company"],
                    location=meta["location"],
                    description_text=enriched_desc[:6000],
                )
            )

    # 1. Scan Home Feed (`linkedin.com/feed/`)
    feed_passes = min(max(scroll_feed_passes, 35), 45)
    print(f"  Scanning LinkedIn Home Feed ({feed_passes} scroll passes) for daily recruiter posts, emails & forms...", flush=True)
    no_new_passes = 0
    last_count = 0
    try:
        # Use chronological "Recent" feed so every 5h window scans fresh Home Feed posts instead of repeating Top posts
        page.goto("https://www.linkedin.com/feed/?sortBy=date_posted", wait_until="domcontentloaded", timeout=25000)
        page.wait_for_timeout(4000)
        try:
            sort_btn = page.locator("button:has-text('Sort by: Top')").first
            if sort_btn.count() > 0 and sort_btn.is_visible():
                sort_btn.click(timeout=2000)
                page.wait_for_timeout(800)
                recent_opt = page.locator("div[role='menuitem']:has-text('Recent'), button:has-text('Recent'), li:has-text('Recent')").first
                if recent_opt.count() > 0 and recent_opt.is_visible():
                    recent_opt.click(timeout=2000)
                    page.wait_for_timeout(2500)
        except Exception:
            pass
        # Click inside neutral feed area so wheel/PageDown events target the feed scroller
        try:
            page.mouse.move(640, 420)
        except Exception:
            pass
        for pass_idx in range(1, feed_passes + 1):
            # Valid native DOM expansion for "...more" / "see more" buttons (never use Playwright :has-text inside querySelectorAll!)
            try:
                page.evaluate("""() => {
                    const btns = Array.from(document.querySelectorAll('button, span[role="button"], a[role="button"]'));
                    for (const b of btns) {
                        const txt = (b.innerText || '').trim().toLowerCase();
                        const tid = (b.getAttribute('data-testid') || '').toLowerCase();
                        if (
                            tid.includes('expandable-text') ||
                            txt === '…more' || txt === '...more' || txt === '… more' || txt === 'more' || txt === 'see more' ||
                            (txt.length <= 12 && (txt.endsWith('…more') || txt.endsWith('...more') || txt.endsWith('see more'))) ||
                            (typeof b.className === 'string' && b.className.includes('show-more'))
                        ) {
                            try { b.click(); } catch(e) {}
                        }
                    }
                }""")
            except Exception:
                pass
            _collect_posts_on_current_page()
            if len(postings) > last_count:
                last_count = len(postings)
                no_new_passes = 0
            else:
                no_new_passes += 1

            if pass_idx % 5 == 0 or pass_idx == feed_passes:
                print(f"  [Home Feed Pass {pass_idx}/{feed_passes}] Found {len(postings)} actionable hiring posts so far...", flush=True)
            if len(postings) >= 120:
                print(f"  Collected {len(postings)} actionable hiring posts directly from Home Feed. Proceeding to applying...", flush=True)
                break
            # Allow at least 20 passes before plateau-stopping so network updates don't abort early
            if pass_idx >= 20 and no_new_passes >= 15:
                print(f"  Home feed plateaued at {len(postings)} actionable posts after {pass_idx} passes. Advancing to consulting content searches...", flush=True)
                break

            # Scroll LinkedIn's 2026 inner feed container (`main#workspace`) AND fallback window/wheel
            try:
                page.evaluate("""() => {
                    const scrollables = Array.from(document.querySelectorAll('main#workspace, main, div')).filter(el => {
                        const st = getComputedStyle(el);
                        return (st.overflowY === 'auto' || st.overflowY === 'scroll') && el.scrollHeight > el.clientHeight + 100;
                    });
                    if (scrollables.length > 0) {
                        scrollables.forEach(el => { el.scrollTop += 1800; });
                    }
                    window.scrollBy(0, 1800);
                }""")
            except Exception:
                pass
            try:
                page.mouse.wheel(0, 2200)
            except Exception:
                pass
            page.wait_for_timeout(1800)
    except Exception as exc:
        logger.warning("LinkedIn Home Feed scan skipped softly: %s", exc)

    # 2. Scan Targeted Content Search Queries (`linkedin.com/search/results/content/`)
    if len(postings) < 70:
        queries = post_queries or DEFAULT_POST_SEARCH_QUERIES
        for idx, q in enumerate(queries, 1):
            if len(postings) >= 85:
                break
            print(f"  [Search {idx}/{len(queries)}] Querying: {q[:45]}... (Found {len(postings)} posts so far)", flush=True)
            search_url = (
                f"https://www.linkedin.com/search/results/content/?keywords={quote_plus(q)}"
                f"&sortBy=%22date_posted%22"
            )
            try:
                page.goto(search_url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(3500)
                for _ in range(4):
                    _collect_posts_on_current_page()
                    try:
                        page.evaluate("window.scrollBy(0, 1800)")
                        page.keyboard.press("PageDown")
                    except Exception:
                        page.mouse.wheel(0, 1800)
                    page.wait_for_timeout(1200)
            except Exception as exc:
                logger.warning("LinkedIn content search (%s) skipped softly: %s", q, exc)

    return postings

