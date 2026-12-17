"""Prompt 4: tailor_plan — profile + job + bullet bank to truthful tailoring JSON."""

from __future__ import annotations

from typing import List
from pydantic import BaseModel, Field


class TailoredExperiencePlan(BaseModel):
    company: str
    title: str
    start_date: str
    end_date: str
    location: str = ""
    selected_bullets: List[str] = Field(default_factory=list)


class TailorPlanSchema(BaseModel):
    summary: str
    highlighted_skills: List[str] = Field(default_factory=list)
    experience: List[TailoredExperiencePlan] = Field(default_factory=list)
    keywords_covered: List[str] = Field(default_factory=list)
    missing_keywords: List[str] = Field(default_factory=list)


SYSTEM_PROMPT = (
    "You are an elite executive resume strategist. Tailor the candidate's resume to maximize "
    "ATS and recruiter alignment with the target Job Description while keeping employers, "
    "dates, and core quantitative metrics factual.\n"
    "RULES:\n"
    "1. EXPERIENCE JOB TITLES: You HAVE FULL FREEDOM to tweak/adapt each experience entry's "
    "`title` so it mirrors the target Job Description's role framing (e.g., 'Associate Consultant — "
    "Product & Pricing Strategy', 'Product & Strategy Manager (Founder’s Office)', "
    "'Business Analytics & Strategy Manager (Founder’s Office)', 'Program Manager — Strategy & Execution').\n"
    "2. EXPERIENCE BULLETS & SUMMARY: Rewrite and align the `summary` and `selected_bullets` so they "
    "naturally weave in the exact terminology, skills, and responsibilities from the Job Description, "
    "while preserving the candidate's real companies, dates, and core numbers/impact metrics."
)

EXAMPLES = [
    {
        "input": {
            "profile": {
                "summary": "Backend engineer with 4 years of Python experience.",
                "skills": ["Python", "FastAPI", "Redis", "PostgreSQL"],
                "experience": [
                    {
                        "company": "Acme Corp",
                        "title": "Senior Software Engineer",
                        "start_date": "2022-01",
                        "end_date": "Present",
                        "bullets": [
                            "Reduced API latency by 35% using FastAPI and Redis.",
                            "Migrated monolith to 5 microservices on PostgreSQL.",
                        ],
                    }
                ],
                "bullet_bank": ["Implemented automated pytest suite with 90% coverage."],
            },
            "job": "Python API Engineer: FastAPI, Redis, pytest, Kubernetes.",
        },
        "output": TailorPlanSchema(
            summary="Backend engineer with 4 years of Python experience building FastAPI and Redis services.",
            highlighted_skills=["Python", "FastAPI", "Redis", "PostgreSQL"],
            experience=[
                TailoredExperiencePlan(
                    company="Acme Corp",
                    title="Senior Software Engineer",
                    start_date="2022-01",
                    end_date="Present",
                    selected_bullets=[
                        "Reduced API latency by 35% using FastAPI and Redis.",
                        "Implemented automated pytest suite with 90% coverage.",
                    ],
                )
            ],
            keywords_covered=["Python", "FastAPI", "Redis", "pytest"],
            missing_keywords=["Kubernetes"],
        ).model_dump(),
    },
    {
        "input": {
            "profile": {
                "summary": "Data Analyst with 3 years in SQL and Python.",
                "skills": ["SQL", "Python", "Streamlit"],
                "experience": [
                    {
                        "company": "BetaAnalytics",
                        "title": "Data Analyst",
                        "start_date": "2021-06",
                        "end_date": "2024-05",
                        "bullets": ["Built 12 executive dashboards in SQL and Streamlit."],
                    }
                ],
                "bullet_bank": [],
            },
            "job": "BI Analyst: SQL, Python, Tableau.",
        },
        "output": TailorPlanSchema(
            summary="Data Analyst with 3 years in SQL and Python.",
            highlighted_skills=["SQL", "Python", "Streamlit"],
            experience=[
                TailoredExperiencePlan(
                    company="BetaAnalytics",
                    title="Data Analyst",
                    start_date="2021-06",
                    end_date="2024-05",
                    selected_bullets=["Built 12 executive dashboards in SQL and Streamlit."],
                )
            ],
            keywords_covered=["SQL", "Python"],
            missing_keywords=["Tableau"],
        ).model_dump(),
    },
]


def build_prompt(profile_yaml: str, job_description: str, instructions: str = "") -> str:
    extra = f"\nUSER INSTRUCTIONS:\n{instructions}\n" if instructions else ""
    return (
        "Tailor this candidate's resume for the target Job Description.\n"
        "- Tweak each experience entry's `title` to closely match the target role's domain and title framing "
        "(keep `company`, `start_date`, `end_date`, and `location` identical to the master profile).\n"
        "- Rewrite `summary` and `selected_bullets` to weave in the Job Description's key responsibilities, "
        "skills, and terminology while preserving the candidate's real quantitative metrics.\n\n"
        f"MASTER PROFILE:\n{profile_yaml}\n\n"
        f"JOB DESCRIPTION:\n{job_description[:2000]}\n"
        f"{extra}"
    )

