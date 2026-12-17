"""Prompt 2: job_extract — description to structured requirements."""

from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class JobExtractSchema(BaseModel):
    must_have_skills: List[str] = Field(default_factory=list)
    nice_to_have_skills: List[str] = Field(default_factory=list)
    min_years_experience: Optional[float] = None
    seniority: str = "mid"  # intern, junior, mid, senior, staff, lead, unknown
    remote_type: str = "unknown"  # remote, hybrid, onsite, unknown
    location: str = "Unknown"
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    key_responsibilities: List[str] = Field(default_factory=list)


SYSTEM_PROMPT = (
    "You extract structured job requirements from raw job descriptions accurately and concisely."
)

EXAMPLES = [
    {
        "input": (
            "Senior Python Engineer (Remote, India). Salary: $80,000 - $110,000 USD. "
            "Requires 5+ years experience with Python, FastAPI, PostgreSQL. "
            "Bonus: Docker and Kubernetes. You will design scalable APIs."
        ),
        "output": JobExtractSchema(
            must_have_skills=["Python", "FastAPI", "PostgreSQL"],
            nice_to_have_skills=["Docker", "Kubernetes"],
            min_years_experience=5.0,
            seniority="senior",
            remote_type="remote",
            location="India",
            salary_min=80000.0,
            salary_max=110000.0,
            salary_currency="USD",
            key_responsibilities=["Design scalable APIs"],
        ).model_dump(),
    },
    {
        "input": (
            "Junior Frontend Developer - Hybrid in Bengaluru. 1+ year experience in "
            "React and TypeScript. Nice to have: Tailwind CSS. Build responsive web UIs."
        ),
        "output": JobExtractSchema(
            must_have_skills=["React", "TypeScript"],
            nice_to_have_skills=["Tailwind CSS"],
            min_years_experience=1.0,
            seniority="junior",
            remote_type="hybrid",
            location="Bengaluru",
            key_responsibilities=["Build responsive web UIs"],
        ).model_dump(),
    },
]


def build_prompt(description_text: str) -> str:
    return (
        "Extract structured requirements (skills, years of experience, seniority, "
        "location, remote type, salary, and responsibilities) from this job description:\n\n"
        f"{description_text}"
    )

