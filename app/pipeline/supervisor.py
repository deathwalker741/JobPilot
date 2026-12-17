"""Self-Learning Supervisor & Rulebook (`data/learned_corrections.json`).
Ensures both Non-AI (deterministic) and AI (Gemini Flash-Lite) modes share the same
supervised guardrails, author-extraction rules, company normalizations, and few-shot lessons.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

from app.config import settings

LEARNED_FILE = settings.data_dir / "learned_corrections.json"


def load_learned_corrections() -> Dict[str, Any]:
    """Load persistent supervised rules and corrections from `data/learned_corrections.json`."""
    if LEARNED_FILE.exists():
        try:
            return json.loads(LEARNED_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "blocked_email_substrings": ["collabs@", "noreply@"],
        "blocked_post_keywords": [],
        "blocked_role_title_substrings": ["intern", "passionate individuals"],
        "non_human_greeting_tokens": ["linkedin", "feed", "post", "hiring", "civil", "er"],
        "company_name_normalizations": {
            "deloitte": "Deloitte",
            "pwc": "PwC",
            "ey": "EY",
            "kpmg": "KPMG",
            "zsassociates": "ZS Associates",
            "mckinsey": "McKinsey & Company",
            "bcg": "BCG",
            "bain": "Bain & Company",
            "hcltech": "HCLTech",
            "tcs": "TCS",
        },
        "few_shot_training_rules": [],
    }


def record_learned_correction(category: str, value: Any, key: str = "") -> None:
    """Persist a new supervised correction into `data/learned_corrections.json`."""
    if isinstance(value, str):
        value = value.strip()
        if len(value) < 2:
            return
    data = load_learned_corrections()
    if category in data:
        if isinstance(data[category], list) and value not in data[category]:
            data[category].append(value)
        elif isinstance(data[category], dict) and key and key.strip():
            data[category][key.strip().lower()] = value
        LEARNED_FILE.parent.mkdir(parents=True, exist_ok=True)
        LEARNED_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def normalize_company_name(raw_company: str) -> str:
    """Normalize company names using learned overrides (e.g., 'Hcltech' -> 'HCLTech', 'Tcs' -> 'TCS')."""
    c = (raw_company or "").strip()
    if not c:
        return "Hiring Organization"
    learned = load_learned_corrections().get("company_name_normalizations", {})
    low = c.lower().replace(".com", "").replace(".co.in", "").replace(".in", "").replace(".co", "").strip()
    if low in learned:
        return str(learned[low])
    return c


def _get_excluded_company_patterns() -> List[str]:
    """Load excluded/disliked company regex patterns from `data/master/preferences.yaml`
    and `data/master/profile.yaml` (`companies_to_avoid`).
    """
    patterns: List[str] = []
    try:
        from app.resume.profile import load_preferences, load_profile
        prefs = load_preferences()
        for comp in list(prefs.hard_filters.exclude_companies) + list(prefs.disliked_companies):
            c = (comp or "").strip()
            if c:
                patterns.append(rf"\b{re.escape(c.lower())}\b")
        prof = load_profile()
        for comp in list(prof.companies_to_avoid or []):
            c = (comp or "").strip()
            if c:
                patterns.append(rf"\b{re.escape(c.lower())}\b")
    except Exception:
        pass
    return list(dict.fromkeys(patterns))


EXCLUDED_COMPANY_PATTERNS: List[str] = []


def is_excluded_company(
    company: str = "",
    url: str = "",
    email: str = "",
    title: str = "",
) -> bool:
    """Return True if the job belongs to a company listed in `companies_to_avoid` or `preferences.yaml`."""
    haystack = " ".join(
        part.strip().lower()
        for part in (company or "", url or "", email or "", title or "")
        if part and part.strip()
    )
    if not haystack:
        return False
    all_patterns = list(EXCLUDED_COMPANY_PATTERNS) + _get_excluded_company_patterns()
    return any(re.search(pat, haystack) for pat in all_patterns)


def is_post_or_email_blocked(email: str, post_text: str, role_title: str = "") -> bool:
    """Return True if the email, post text, or role title matches any supervised block rule."""
    if is_excluded_company(email=email, title=role_title):
        return True
    txt_low = (post_text or "").strip().lower()
    all_patterns = list(EXCLUDED_COMPANY_PATTERNS) + _get_excluded_company_patterns()
    if any(re.search(pat, txt_low) for pat in all_patterns):
        return True

    learned = load_learned_corrections()
    em_low = (email or "").strip().lower()
    rt_low = (role_title or "").strip().lower()

    if em_low:
        for sub in learned.get("blocked_email_substrings", []):
            s_clean = (sub or "").strip().lower()
            if s_clean and s_clean in em_low:
                return True

    for kw in learned.get("blocked_post_keywords", []):
        k_clean = (kw or "").strip().lower()
        if k_clean and k_clean in txt_low:
            return True

    if rt_low:
        for b_rt in learned.get("blocked_role_title_substrings", []):
            r_clean = (b_rt or "").strip().lower()
            if r_clean and re.search(rf"\b{re.escape(r_clean)}\b", rt_low):
                return True

    return False


def extract_true_author_and_salutation(
    post_text: str,
    author_header: str,
    recipient_email: str,
    company_name: str = "",
) -> str:
    """Always return 'Hiring Team' so emails use 'Dear Hiring Team,' and never mention recruiter names."""
    return "Hiring Team"


def get_few_shot_rules_block() -> str:
    """Return formatted learned rules block to inject into Gemini Flash-Lite system prompts."""
    rules = load_learned_corrections().get("few_shot_training_rules", [])
    if not rules:
        return ""
    joined = "\n".join(f"- {r}" for r in rules)
    return f"\nSUPERVISED SELF-CORRECTION RULES:\n{joined}\n"


# Patterns that indicate a post is for pure engineering/ERP/recruiters/sales rather than MBA Strategy/Product/Analytics/Founder's Office
SUPERVISOR_AUTO_LEARN_IRRELEVANT_PATTERNS = [
    r"\b(workday\s+integration|sap\s+abap|sap\s+fico|sap\s+mm|salesforce\s+developer|servicenow\s+developer|mule\s*soft)\b",
    r"\b(full\s*stack\s+developer|frontend\s+developer|backend\s+developer|python\s+developer|golang\s+developer|node\.?js\s+developer|angular\s+developer|vuejs\s+developer)\b",
    r"\b(pre[-\s]?sales\s+solutions\s+engineer|technical\s+recruiter|it\s+recruiter|us\s+it\s+recruiter|bench\s+sales)\b",
    r"\b(inside\s+sales\s+executive|field\s+sales\s+executive|b2c\s+sales|cold\s+calling|lead\s+generation\s+executive)\b",
    r"\b(human\s+resource\s+executive|hr\s+generalist|talent\s+acquisition\s+specialist|payroll\s+executive)\b",
    r"\b(red\s+teaming|penetration\s+tester|cyber\s*security\s+engineer|soc\s+analyst|water\s+resources|civil\s+draughtsman)\b",
]


def supervise_and_self_train_non_ai_post(
    post_text: str,
    meta: Dict[str, str],
) -> tuple[bool, Dict[str, str], List[str]]:
    """Supervise a Non-AI extracted post in parallel before applying:
    1. Detects any new irrelevant role patterns in `post_text` and permanently adds them to
       `data/learned_corrections.json` (`blocked_post_keywords`), returning `is_approved=False`.
    2. Audits `poster_name`, `company`, `role_title`, and `job_id`; if any token is noisy,
       trains `data/learned_corrections.json` on the spot and returns the corrected `meta`.
    """
    lessons_learned: List[str] = []
    low_text = (post_text or "").lower()
    email = meta.get("recipient_email", "")

    # 1. Check auto-learn irrelevant patterns
    for pat in SUPERVISOR_AUTO_LEARN_IRRELEVANT_PATTERNS:
        m = re.search(pat, low_text, re.I)
        if m:
            matched_kw = m.group(1).strip().lower()
            record_learned_correction("blocked_post_keywords", matched_kw)
            lessons_learned.append(f"Learned new blocked_post_keyword='{matched_kw}' from {email}")
            return False, meta, lessons_learned

    # 2. Check if post lacks any real strategy/product/analytics/founder's office/consulting/management signal
    strong_target_signals = (
        "founder's office",
        "founders office",
        "chief of staff",
        "strategy",
        "strategic",
        "consultant",
        "consulting",
        "pricing",
        "market access",
        "product manager",
        "product analyst",
        "product strategy",
        "program manager",
        "business analyst",
        "business analytics",
        "data analyst",
        "fp&a",
        "deal desk",
        "commercial",
        "p&l",
        "growth manager",
        "category manager",
    )
    if not any(sig in low_text for sig in strong_target_signals):
        if email and email.strip():
            record_learned_correction("blocked_email_substrings", email.strip().lower())
            lessons_learned.append(
                f"Learned blocked_email='{email.strip().lower()}' (no MBA/Strategy/Product/Analytics/Founder's Office signal in post)"
            )
        return False, meta, lessons_learned

    # 3. Audit poster_name (ensure it's not a company prefix, generic HR word, or 2-letter abbreviation)
    poster = meta.get("poster_name", "Hiring Team")
    p_low = poster.lower()
    suspicious_prefixes = ("hr", "career", "job", "info", "admin", "team", "recrui", "talent", "office", "consult", "tech", "global", "india")
    if p_low != "hiring team" and (any(p_low.startswith(sp) for sp in suspicious_prefixes) or len(p_low) <= 2):
        record_learned_correction("non_human_greeting_tokens", p_low)
        meta["poster_name"] = "Hiring Team"
        lessons_learned.append(f"Learned non_human_greeting_token='{p_low}' -> corrected greeting to 'Hiring Team'")

    # 4. Audit company name (strip trailing 'inc', 'pvt', 'consulting', 'consultants', 'technologies' if fused and not already normalized)
    comp = meta.get("company", "Hiring Organization")
    comp_low = comp.lower()
    existing_norms = load_learned_corrections().get("company_name_normalizations", {})
    fused_suffixes = ("consultants", "consulting", "technologies", "solutions", "services", "advisors", "ventures", "capital", "partners", "global", "india", "inc")
    if comp_low not in existing_norms:
        for suf in fused_suffixes:
            if comp_low.endswith(suf) and len(comp_low) > len(suf) + 2 and " " not in comp:
                prefix = comp[: -len(suf)].capitalize()
                clean_comp = f"{prefix} {suf.capitalize()}"
                record_learned_correction("company_name_normalizations", clean_comp, key=comp_low)
                meta["company"] = clean_comp
                lessons_learned.append(f"Learned company normalization '{comp}' -> '{clean_comp}'")
                break

    return True, meta, lessons_learned


JOB_IRRELEVANT_TITLE_PATTERNS = [
    r"\b(ota\s+executive|hotel|resort|hospitality|front\s+desk|guest\s+relations|travel\s+agent)\b",
    r"\b(store\s+manager|retail\s+sales|floor\s+manager|showroom|cashier|branch\s+relationship)\b",
    r"\b(telecaller|bpo|call\s+center|voice\s+process|customer\s+support\s+executive)\b",
    r"\b(civil\s+engineer|site\s+engineer|mechanical\s+engineer|electrical\s+engineer|registered\s+nurse|pharmacist)\b",
    r"\b(java\s+developer|dotnet\s+developer|ios\s+developer|android\s+developer|devops\s+engineer|qa\s+tester)\b",
]


def supervise_and_self_train_linkedin_job(title: str, company: str, desc_text: str = "") -> tuple[bool, List[str]]:
    """Supervise a scraped LinkedIn Job listing in parallel:
    Rejects hospitality/OTA/store/developer/irrelevant roles and trains `blocked_role_title_substrings`
    in `data/learned_corrections.json`.
    """
    lessons: List[str] = []
    t_low = (title or "").lower()
    c_low = (company or "").lower()

    if is_excluded_company(company=company, title=title):
        lessons.append(f"Blocked excluded company job listing ({company})")
        return False, lessons

    if is_post_or_email_blocked("", desc_text[:500], role_title=title):
        return False, lessons

    for pat in JOB_IRRELEVANT_TITLE_PATTERNS:
        m = re.search(pat, t_low, re.I)
        if m:
            bad_tok = m.group(1).strip().lower()
            record_learned_correction("blocked_role_title_substrings", bad_tok)
            lessons.append(f"Learned blocked_role_title_substring='{bad_tok}' from LinkedIn job '{title}'")
            return False, lessons

    return True, lessons


