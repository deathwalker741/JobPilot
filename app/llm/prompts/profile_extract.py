"""Prompt 1: profile_extract — resume text to profile.yaml schema."""

from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class ContactInfo(BaseModel):
    name: str
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""


class SkillItem(BaseModel):
    name: str
    years: Optional[float] = None
    category: str = "general"


class ExperienceEntry(BaseModel):
    company: str
    title: str
    start_date: str
    end_date: str = "Present"
    location: str = ""
    bullets: List[str] = Field(default_factory=list)


class ProjectEntry(BaseModel):
    name: str
    description: str = ""
    technologies: List[str] = Field(default_factory=list)
    bullets: List[str] = Field(default_factory=list)
    link: str = ""


class EducationEntry(BaseModel):
    institution: str
    degree: str
    start_date: str = ""
    end_date: str = ""
    gpa_or_score: str = ""
    bullets: List[str] = Field(default_factory=list)


class SkillCategoryLine(BaseModel):
    category: str
    items: str


class ProfileExtractSchema(BaseModel):
    contact: ContactInfo
    summary: str
    skills: List[SkillItem] = Field(default_factory=list)
    skill_categories: List[SkillCategoryLine] = Field(default_factory=list)
    bold_phrases: List[str] = Field(default_factory=list)
    experience: List[ExperienceEntry] = Field(default_factory=list)
    projects: List[ProjectEntry] = Field(default_factory=list)
    education: List[EducationEntry] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    links: List[str] = Field(default_factory=list)


SYSTEM_PROMPT = (
    "You are an expert resume parser. Extract only factual information present in the "
    "resume text. Never invent employers, titles, dates, degrees, skills, or metrics."
)

EXAMPLES = [
    {
        "input": (
            "Aarav Sharma | aarav@example.com | Bengaluru\n"
            "Summary: Backend engineer with 4 years of Python experience.\n"
            "Experience: Senior Software Engineer at Acme Corp (2022-01 to Present)\n"
            "- Reduced API latency by 35% using FastAPI and Redis.\n"
            "Education: B.Tech in CS, IIT Delhi (2018 - 2022)"
        ),
        "output": ProfileExtractSchema(
            contact=ContactInfo(
                name="Aarav Sharma", email="aarav@example.com", location="Bengaluru"
            ),
            summary="Backend engineer with 4 years of Python experience.",
            skills=[
                SkillItem(name="Python", years=4.0, category="language"),
                SkillItem(name="FastAPI", category="framework"),
                SkillItem(name="Redis", category="database"),
            ],
            experience=[
                ExperienceEntry(
                    company="Acme Corp",
                    title="Senior Software Engineer",
                    start_date="2022-01",
                    end_date="Present",
                    bullets=["Reduced API latency by 35% using FastAPI and Redis."],
                )
            ],
            education=[
                EducationEntry(
                    institution="IIT Delhi",
                    degree="B.Tech in CS",
                    start_date="2018",
                    end_date="2022",
                )
            ],
        ).model_dump(),
    },
    {
        "input": (
            "Priya Nair | priya@example.org | Remote\n"
            "Data Analyst skilled in SQL (3 yrs) and Python (2 yrs).\n"
            "Experience: Data Analyst at BetaAnalytics (2021-06 to 2024-05)\n"
            "- Built 12 executive dashboards in SQL and Streamlit.\n"
            "Education: B.Sc Statistics, Mumbai University (2018 - 2021)"
        ),
        "output": ProfileExtractSchema(
            contact=ContactInfo(
                name="Priya Nair", email="priya@example.org", location="Remote"
            ),
            summary="Data Analyst skilled in SQL (3 yrs) and Python (2 yrs).",
            skills=[
                SkillItem(name="SQL", years=3.0, category="language"),
                SkillItem(name="Python", years=2.0, category="language"),
                SkillItem(name="Streamlit", category="tool"),
            ],
            experience=[
                ExperienceEntry(
                    company="BetaAnalytics",
                    title="Data Analyst",
                    start_date="2021-06",
                    end_date="2024-05",
                    bullets=["Built 12 executive dashboards in SQL and Streamlit."],
                )
            ],
            education=[
                EducationEntry(
                    institution="Mumbai University",
                    degree="B.Sc Statistics",
                    start_date="2018",
                    end_date="2021",
                )
            ],
        ).model_dump(),
    },
]


def build_prompt(resume_text: str) -> str:
    return (
        "Extract a structured profile from the following resume text. "
        "Include only facts explicitly stated in the text.\n\n"
        f"RESUME TEXT:\n{resume_text}"
    )

