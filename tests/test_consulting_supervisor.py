"""Tests for Consulting, Home Feed Recruiter parsing, and Supervisor training.
"""

from __future__ import annotations

import json
from app.pipeline.supervisor import (
    get_few_shot_rules_block,
    is_post_or_email_blocked,
    load_learned_corrections,
    normalize_company_name,
    supervise_and_self_train_non_ai_post,
)
from app.sources.linkedin import extract_hiring_post_metadata


def test_email_deobfuscation_in_hiring_post() -> None:
    raw_post = (
        "We are hiring Associate Consultants at Deloitte Bangalore! "
        "Send your resume directly to: shivani.sharma [at] deloitte [dot] com. "
        "Immediate joiners preferred."
    )
    meta = extract_hiring_post_metadata(raw_post, author_header="Shivani Sharma", use_llm=False)
    assert meta is not None
    assert meta["recipient_email"] == "shivani.sharma@deloitte.com"
    assert "Consultant" in meta["role_title"] or "Associate" in meta["role_title"]
    assert meta["company"] == "Deloitte"


def test_naked_shortlink_form_extraction() -> None:
    raw_post = (
        "Hiring Strategy Managers in Hyderabad! "
        "Fill our application form here: forms.gle/xYz987abc "
        "Looking for MBA with 3+ years experience."
    )
    meta = extract_hiring_post_metadata(raw_post, author_header="Talent Acquisition", use_llm=False)
    assert meta is not None
    assert meta["apply_channel"] == "form"
    assert meta["apply_url"] == "https://forms.gle/xYz987abc"


def test_consulting_company_normalization() -> None:
    assert normalize_company_name("deloitte") == "Deloitte"
    assert normalize_company_name("pwc") == "PwC"
    assert normalize_company_name("ey") == "EY"
    assert normalize_company_name("kpmg") == "KPMG"
    assert normalize_company_name("zsassociates") == "ZS Associates"
    assert normalize_company_name("mckinsey") == "McKinsey & Company"


def test_supervisor_blocks_technical_non_mba_roles() -> None:
    raw_post = (
        "Deloitte is hiring Red Teaming Professionals and Penetration Testers. "
        "Email your profile to intacyber@deloitte.com"
    )
    mock_meta = {
        "recipient_email": "intacyber@deloitte.com",
        "company": "Deloitte",
        "role_title": "Red Teaming Professional",
    }
    is_approved, _, lessons = supervise_and_self_train_non_ai_post(raw_post, mock_meta)
    assert not is_approved
    assert any("blocked" in l.lower() for l in lessons)


def test_few_shot_training_rules_injected() -> None:
    rules_block = get_few_shot_rules_block()
    assert isinstance(rules_block, str)

