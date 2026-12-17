"""Prompt 7: email_classify — reply classification with extracted dates and links."""

from __future__ import annotations

from typing import List
from pydantic import BaseModel, Field
from app.models import MessageClassification


class EmailClassifySchema(BaseModel):
    classification: MessageClassification
    company_name: str = ""
    proposed_dates: List[str] = Field(default_factory=list)
    links: List[str] = Field(default_factory=list)
    summary: str = ""


SYSTEM_PROMPT = (
    "Classify incoming recruiter or job-application emails into one of: "
    "`acknowledgement`, `interview_request`, `assessment`, `rejection`, `offer`, "
    "`recruiter_outreach`, or `other`. Extract any proposed interview dates/times and meeting/test links."
)

EXAMPLES = [
    {
        "input": (
            "From: recruiting@acme.io\nSubject: Thank you for applying to Acme Corp\n"
            "Hi Aarav, we have received your application for Senior Backend Engineer and "
            "will review it shortly."
        ),
        "output": EmailClassifySchema(
            classification=MessageClassification.ACKNOWLEDGEMENT,
            company_name="Acme Corp",
            proposed_dates=[],
            links=[],
            summary="Application received confirmation from Acme Corp.",
        ).model_dump(),
    },
    {
        "input": (
            "From: talent@stripe.com\nSubject: Interview invitation - Backend Engineer\n"
            "Hi Aarav, we'd love to schedule a 45-min technical interview on 2026-11-05 at 15:00 IST. "
            "Book here: https://calendly.com/stripe-recruiting/tech-screen"
        ),
        "output": EmailClassifySchema(
            classification=MessageClassification.INTERVIEW_REQUEST,
            company_name="Stripe",
            proposed_dates=["2026-11-05 15:00 IST"],
            links=["https://calendly.com/stripe-recruiting/tech-screen"],
            summary="Technical interview invitation with Calendly booking link.",
        ).model_dump(),
    },
]


def build_prompt(sender: str, subject: str, snippet: str) -> str:
    return (
        "Classify this incoming email and extract any dates or links.\n\n"
        f"FROM: {sender}\n"
        f"SUBJECT: {subject}\n"
        f"BODY:\n{snippet}"
    )

