"""Prompt 3: fit_judge — profile + job to {score, reasons[], gaps[], apply: bool}."""

from __future__ import annotations

from typing import List
from pydantic import BaseModel, Field


class FitJudgeSchema(BaseModel):
    score: float = Field(ge=0.0, le=100.0)
    reasons: List[str] = Field(min_length=1, max_length=5)
    gaps: List[str] = Field(default_factory=list)
    apply: bool


SYSTEM_PROMPT = (
    "You are an objective technical recruiter evaluating candidate-job fit. "
    "Provide a realistic 0-100 score, up to 3 specific reasons the candidate fits, "
    "honest skill or experience gaps, and a boolean recommendation on whether to apply."
)

EXAMPLES = [
    {
        "input": {
            "profile": "4 years Python, FastAPI, SQLite, PostgreSQL, Docker. Location: Bengaluru.",
            "job": "Backend Engineer (Bengaluru/Hybrid). 3+ yrs Python, FastAPI, Postgres, AWS.",
        },
        "output": FitJudgeSchema(
            score=86.0,
            reasons=[
                "Exceeds the 3+ years Python and FastAPI requirement with 4 years of experience",
                "Strong database match with PostgreSQL and SQLite",
                "Location matches Bengaluru hybrid requirement",
            ],
            gaps=["AWS cloud experience is not explicitly listed in profile"],
            apply=True,
        ).model_dump(),
    },
    {
        "input": {
            "profile": "2 years Python Backend Engineer. Location: India.",
            "job": "Staff iOS Engineer (Onsite San Francisco, US work auth required). 8+ yrs Swift.",
        },
        "output": FitJudgeSchema(
            score=12.0,
            reasons=["Has general software engineering background"],
            gaps=[
                "Requires 8+ years Swift/iOS experience vs 2 years Python",
                "Requires US onsite work authorization in San Francisco",
            ],
            apply=False,
        ).model_dump(),
    },
]


def build_prompt(profile_summary: str, job_summary: str) -> str:
    return (
        "Evaluate fit between the candidate profile and the job posting.\n\n"
        f"CANDIDATE PROFILE:\n{profile_summary}\n\n"
        f"JOB POSTING:\n{job_summary}"
    )

