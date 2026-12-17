"""Section 7.3.5: ATS check — re-parses the generated PDF with `pdfplumber` to confirm
reading order, contact info, and standard sections (`Experience`, `Education`, `Skills`) survive,
and computes honest keyword coverage against the job description.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import pdfplumber

from app.pipeline.rank import extract_canonical_skills
from app.resume.profile import MasterProfile


REQUIRED_SECTIONS = ("SUMMARY", "EXPERIENCE", "EDUCATION", "SKILLS")


def check_ats_compliance(
    pdf_path: Path,
    profile: MasterProfile,
    job_description: str,
) -> Dict[str, Any]:
    """Re-parse the generated PDF with `pdfplumber` and verify ATS readiness."""
    with pdfplumber.open(str(pdf_path)) as pdf:
        extracted_pages = [page.extract_text() or "" for page in pdf.pages]
    extracted_text = "\n".join(extracted_pages).strip()

    lower_text = extracted_text.lower()

    # 1. Confirm contact info survived
    contact_survived = (
        profile.contact.name.lower() in lower_text
        and (not profile.contact.email or profile.contact.email.lower() in lower_text)
    )

    # 2. Confirm standard headings survived in reading order (supports both "SUMMARY" and "PROFESSIONAL SUMMARY", etc.)
    import re
    section_positions: List[int] = []
    missing_sections: List[str] = []
    for sec in REQUIRED_SECTIONS:
        match = re.search(
            rf"(?m)^\s*(?:PROFESSIONAL\s+|WORK\s+|CORE\s+)?{re.escape(sec)}\s*$",
            extracted_text,
            re.IGNORECASE,
        )
        if not match:
            missing_sections.append(sec)
        else:
            section_positions.append(match.start())

    reading_order_ok = (
        len(missing_sections) == 0
        and section_positions == sorted(section_positions)
    )

    # 3. Compute keyword coverage against job description
    job_keywords = sorted(extract_canonical_skills(job_description))
    matched_keywords = [
        kw for kw in job_keywords if kw.lower() in lower_text
    ]
    missing_keywords = [
        kw for kw in job_keywords if kw not in matched_keywords
    ]

    if job_keywords:
        kw_coverage = (len(matched_keywords) / len(job_keywords)) * 100.0
    else:
        kw_coverage = 90.0

    structure_score = 100.0
    if not contact_survived:
        structure_score -= 30.0
    if not reading_order_ok:
        structure_score -= 30.0

    ats_score = round(0.5 * structure_score + 0.5 * kw_coverage, 1)

    return {
        "extracted_text": extracted_text,
        "contact_survived": contact_survived,
        "reading_order_ok": reading_order_ok,
        "missing_sections": missing_sections,
        "matched_keywords": matched_keywords,
        "missing_keywords": missing_keywords,
        "ats_score": ats_score,
        "page_count": len(extracted_pages),
    }
