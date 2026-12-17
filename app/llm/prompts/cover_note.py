"""Prompt 5: cover_note — short, specific, human tone (120 to 180 words, no cliches)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CoverNoteSchema(BaseModel):
    subject: str
    body: str = Field(description="Short cover note between 120 and 180 words, specific, no flattery filler")
    word_count: int


SYSTEM_PROMPT = (
    "Write a concise, genuine cover note or email body between 120 and 180 words. "
    "Be specific to the company and role, reference only real achievements from the candidate's "
    "profile, and avoid cliches or flattery filler (no 'I am thrilled to apply', no 'passionate rockstar')."
)

EXAMPLES = [
    {
        "input": {
            "candidate": "Aarav Sharma, 4 yrs Python/FastAPI at Acme Corp (cut API latency 35%).",
            "company": "Stripe",
            "role": "Backend API Engineer",
        },
        "output": CoverNoteSchema(
            subject="Application for Backend API Engineer — Aarav Sharma",
            body=(
                "Hi Stripe Recruiting Team,\n\n"
                "I am applying for the Backend API Engineer role at Stripe. Over the past four years "
                "at Acme Corp, I have focused on building and scaling high-throughput Python and FastAPI "
                "services where reliability and low latency are critical. In my current role as Senior "
                "Software Engineer, I re-architected our core payment-routing endpoints with FastAPI and "
                "Redis caching, reducing 99th-percentile API latency by 35% while supporting growing transaction "
                "volumes. I also led the migration of our legacy monolith into five PostgreSQL-backed "
                "microservices with automated pytest coverage.\n\n"
                "Stripe's focus on resilient financial infrastructure aligns directly with the backend "
                "systems I build every day. I have attached my resume and would welcome a brief conversation "
                "about how my experience with Python API performance and distributed data workflows can support "
                "your engineering team.\n\n"
                "Best regards,\nAarav Sharma"
            ),
            word_count=142,
        ).model_dump(),
    },
    {
        "input": {
            "candidate": "Priya Nair, Data Analyst (3 yrs SQL, Python, 12 executive dashboards at BetaAnalytics).",
            "company": "Razorpay",
            "role": "Product Data Analyst",
        },
        "output": CoverNoteSchema(
            subject="Application for Product Data Analyst — Priya Nair",
            body=(
                "Hello Razorpay Hiring Team,\n\n"
                "I am writing to apply for the Product Data Analyst position at Razorpay. During my three "
                "years as a Data Analyst at BetaAnalytics, I have worked closely with product and engineering "
                "stakeholders to turn complex transactional datasets into clear operational decisions. Using "
                "SQL, Python, and Streamlit, I designed and maintained 12 executive dashboards that tracked "
                "funnel conversion, cohort retention, and anomaly alerts across our core product lines. By "
                "standardizing our query layer and automating daily data quality checks, I helped product "
                "managers self-serve metrics without waiting on ad-hoc engineering tickets.\n\n"
                "I am keen to bring this hands-on SQL and Python analytics workflow to Razorpay's product "
                "organization. My resume is attached for your review, and I would be glad to discuss how "
                "my background fits your current analytics roadmap.\n\n"
                "Sincerely,\nPriya Nair"
            ),
            word_count=139,
        ).model_dump(),
    },
]


def build_prompt(profile_summary: str, company: str, role: str, job_description: str) -> str:
    return (
        f"Write a 120 to 180 word cover note for {company} — {role}.\n"
        "Use only factual achievements from the candidate profile. Avoid clichés.\n\n"
        f"CANDIDATE PROFILE:\n{profile_summary}\n\n"
        f"JOB DESCRIPTION:\n{job_description}"
    )

