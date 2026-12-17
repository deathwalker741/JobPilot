"""Prompt 8: followup_draft — polite follow-up referencing the original application."""

from __future__ import annotations

from pydantic import BaseModel, Field


class FollowupDraftSchema(BaseModel):
    subject: str
    body: str = Field(description="Polite, concise follow-up email under 120 words")


SYSTEM_PROMPT = (
    "Write a polite, concise follow-up email (under 120 words) referencing the candidate's "
    "original job application date, role, and company without sounding pushy."
)

EXAMPLES = [
    {
        "input": {
            "candidate_name": "Aarav Sharma",
            "company": "Acme Corp",
            "role": "Senior Software Engineer",
            "applied_date": "2026-10-25",
            "key_highlight": "4 years of Python and FastAPI experience",
        },
        "output": FollowupDraftSchema(
            subject="Following up: Senior Software Engineer application — Aarav Sharma",
            body=(
                "Hi Acme Corp Hiring Team,\n\n"
                "I hope your week is going well. I wanted to briefly follow up on my application "
                "for the Senior Software Engineer role submitted on October 25, 2026. I remain very "
                "interested in the position and confident that my four years of experience building "
                "low-latency Python and FastAPI services would be a strong match for your team.\n\n"
                "Please let me know if I can provide any additional details or code samples.\n\n"
                "Best regards,\nAarav Sharma"
            ),
        ).model_dump(),
    },
    {
        "input": {
            "candidate_name": "Priya Nair",
            "company": "BetaAnalytics",
            "role": "Product Data Analyst",
            "applied_date": "2026-10-20",
            "key_highlight": "SQL and Python executive reporting",
        },
        "output": FollowupDraftSchema(
            subject="Follow-up on Product Data Analyst application — Priya Nair",
            body=(
                "Hello BetaAnalytics Recruiting Team,\n\n"
                "I am writing to follow up on my application for the Product Data Analyst role, "
                "which I submitted on October 20, 2026. I am still very keen on the opportunity "
                "to contribute my SQL and Python analytics background to your product team.\n\n"
                "Thank you for your time and consideration, and I look forward to hearing from you.\n\n"
                "Sincerely,\nPriya Nair"
            ),
        ).model_dump(),
    },
]


def build_prompt(
    candidate_name: str,
    company: str,
    role: str,
    applied_date: str,
    key_highlight: str,
) -> str:
    return (
        "Draft a brief, polite follow-up email referencing the original application.\n\n"
        f"Candidate: {candidate_name}\n"
        f"Company: {company}\n"
        f"Role: {role}\n"
        f"Applied Date: {applied_date}\n"
        f"Highlight: {key_highlight}"
    )

