"""Master profile and preferences schemas + YAML loader/saver (Section 5)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import yaml
from pydantic import BaseModel, Field

from app.config import settings
from app.llm.prompts.profile_extract import (
    ContactInfo,
    EducationEntry,
    ExperienceEntry,
    ProfileExtractSchema,
    ProjectEntry,
    SkillCategoryLine,
    SkillItem,
)


class MasterProfile(BaseModel):
    """Single source of truth for all candidate facts (`data/master/profile.yaml`)."""

    contact: ContactInfo = Field(default_factory=lambda: ContactInfo(name="Candidate Name"))
    summary: str = ""
    summary_variants: Dict[str, str] = Field(default_factory=dict)
    skills: List[SkillItem] = Field(default_factory=list)
    skill_categories: List[SkillCategoryLine] = Field(default_factory=list)
    bold_phrases: List[str] = Field(default_factory=list)
    experience: List[ExperienceEntry] = Field(default_factory=list)
    projects: List[ProjectEntry] = Field(default_factory=list)
    education: List[EducationEntry] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    links: List[str] = Field(default_factory=list)

    # Optional fields from Section 5.3
    target_titles: List[str] = Field(default_factory=list)
    target_locations: List[str] = Field(default_factory=list)
    remote_preference: str = "any"  # remote, hybrid, onsite, any
    minimum_salary: Optional[float] = None
    salary_currency: str = "INR"
    notice_period: str = "30 days"
    work_authorization: str = "Authorized"
    companies_to_avoid: List[str] = Field(default_factory=list)
    visa_needs: str = "None"
    bullet_bank: List[str] = Field(
        default_factory=list,
        description="Extra true achievements not on current resume that can be selected per job",
    )

    @classmethod
    def from_extracted(cls, extracted: ProfileExtractSchema) -> "MasterProfile":
        return cls(
            contact=extracted.contact,
            summary=extracted.summary,
            summary_variants={"default": extracted.summary},
            skills=extracted.skills,
            skill_categories=extracted.skill_categories,
            bold_phrases=extracted.bold_phrases,
            experience=extracted.experience,
            projects=extracted.projects,
            education=extracted.education,
            certifications=extracted.certifications,
            links=extracted.links,
        )

    def all_skill_names(self) -> List[str]:
        return [s.name for s in self.skills]


class HardFilters(BaseModel):
    locations: List[str] = Field(default_factory=list)
    allowed_remote_types: List[str] = Field(
        default_factory=lambda: ["remote", "hybrid", "onsite", "unknown"]
    )
    allowed_seniorities: List[str] = Field(
        default_factory=lambda: ["intern", "junior", "mid", "senior", "staff", "lead", "unknown"]
    )
    salary_floor: Optional[float] = None
    exclude_keywords: List[str] = Field(default_factory=list)
    exclude_companies: List[str] = Field(default_factory=list)


class SoftWeights(BaseModel):
    target_company_bonus: float = 20.0
    remote_match_bonus: float = 15.0
    location_match_bonus: float = 15.0
    seniority_match_bonus: float = 15.0
    salary_match_bonus: float = 15.0
    recency_bonus: float = 10.0
    work_auth_bonus: float = 10.0


class PreferencesConfig(BaseModel):
    """Hard filters and soft weights (`data/master/preferences.yaml`)."""

    hard_filters: HardFilters = Field(default_factory=HardFilters)
    soft_weights: SoftWeights = Field(default_factory=SoftWeights)
    disliked_companies: List[str] = Field(default_factory=list)
    disliked_title_patterns: List[str] = Field(default_factory=list)


class TargetCompanyEntry(BaseModel):
    name: str
    ats: str  # greenhouse, lever, ashby
    board_token: str
    domain: str = ""


class TargetCompaniesConfig(BaseModel):
    companies: List[TargetCompanyEntry] = Field(default_factory=list)


def get_profile_path(custom_dir: Optional[Path] = None) -> Path:
    base = custom_dir or settings.master_dir
    base.mkdir(parents=True, exist_ok=True)
    return base / "profile.yaml"


def get_preferences_path(custom_dir: Optional[Path] = None) -> Path:
    base = custom_dir or settings.master_dir
    base.mkdir(parents=True, exist_ok=True)
    return base / "preferences.yaml"


def get_target_companies_path(custom_dir: Optional[Path] = None) -> Path:
    base = custom_dir or settings.master_dir
    base.mkdir(parents=True, exist_ok=True)
    return base / "target_companies.yaml"


def save_profile(profile: MasterProfile, path: Optional[Path] = None) -> Path:
    target = path or get_profile_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        yaml.safe_dump(profile.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return target


def load_profile(path: Optional[Path] = None) -> MasterProfile:
    target = path or get_profile_path()
    if not target.exists():
        default_profile = create_default_profile()
        save_profile(default_profile, target)
        return default_profile
    data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    return MasterProfile.model_validate(data)


def save_preferences(prefs: PreferencesConfig, path: Optional[Path] = None) -> Path:
    target = path or get_preferences_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        yaml.safe_dump(prefs.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return target


def load_preferences(path: Optional[Path] = None) -> PreferencesConfig:
    target = path or get_preferences_path()
    if not target.exists():
        default_prefs = PreferencesConfig()
        save_preferences(default_prefs, target)
        return default_prefs
    data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    return PreferencesConfig.model_validate(data)


def save_target_companies(config: TargetCompaniesConfig, path: Optional[Path] = None) -> Path:
    target = path or get_target_companies_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        yaml.safe_dump(config.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return target


def load_target_companies(path: Optional[Path] = None) -> TargetCompaniesConfig:
    target = path or get_target_companies_path()
    if not target.exists():
        default_cfg = create_default_target_companies()
        save_target_companies(default_cfg, target)
        return default_cfg
    data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    return TargetCompaniesConfig.model_validate(data)


def create_default_profile() -> MasterProfile:
    """Create a realistic starter MasterProfile so the pipeline works out of the box."""
    return MasterProfile(
        contact=ContactInfo(
            name="Aarav Sharma",
            email="aarav.sharma@example.com",
            phone="+91-9876543210",
            location="Bengaluru, India",
            linkedin="https://linkedin.com/in/aaravsharma",
            github="https://github.com/aaravsharma",
            portfolio="https://aaravsharma.dev",
        ),
        summary=(
            "Senior Backend & AI Engineer with 4 years of experience designing high-throughput "
            "Python APIs, distributed data pipelines, and LLM-powered automation systems."
        ),
        summary_variants={
            "default": (
                "Senior Backend & AI Engineer with 4 years of experience designing high-throughput "
                "Python APIs, distributed data pipelines, and LLM-powered automation systems."
            ),
            "backend": (
                "Backend Software Engineer with 4 years of experience building low-latency "
                "FastAPI, PostgreSQL, and Redis microservices at scale."
            ),
            "ai": (
                "AI & Applied ML Engineer with 4 years of Python experience building RAG, "
                "semantic search, and multi-provider LLM workflows."
            ),
        },
        skills=[
            SkillItem(name="Python", years=4.0, category="language"),
            SkillItem(name="SQL", years=4.0, category="language"),
            SkillItem(name="TypeScript", years=2.0, category="language"),
            SkillItem(name="FastAPI", years=3.5, category="framework"),
            SkillItem(name="PostgreSQL", years=4.0, category="database"),
            SkillItem(name="SQLite", years=4.0, category="database"),
            SkillItem(name="Redis", years=3.0, category="database"),
            SkillItem(name="Docker", years=3.0, category="devops"),
            SkillItem(name="AWS", years=2.5, category="cloud"),
            SkillItem(name="Pytest", years=4.0, category="testing"),
            SkillItem(name="Playwright", years=2.0, category="automation"),
            SkillItem(name="LLM", years=2.0, category="ai"),
        ],
        experience=[
            ExperienceEntry(
                company="Acme Cloud Technologies",
                title="Senior Software Engineer",
                start_date="2023-01",
                end_date="Present",
                location="Bengaluru, India",
                bullets=[
                    "Architected high-concurrency FastAPI and PostgreSQL microservices handling 15,000 requests per minute with 99.95% uptime.",
                    "Reduced 99th-percentile API latency by 35% by implementing Redis caching and async SQL connection pooling.",
                    "Built an internal LLM document-extraction pipeline in Python that cut manual ops review time by 60%.",
                ],
            ),
            ExperienceEntry(
                company="NovaStack Systems",
                title="Software Engineer",
                start_date="2021-06",
                end_date="2022-12",
                location="Bengaluru, India",
                bullets=[
                    "Developed RESTful APIs in Python and SQL supporting 50,000+ daily active users.",
                    "Automated end-to-end integration tests using Pytest and Playwright, reducing regression escapes by 40%.",
                    "Containerized 8 backend services with Docker and deployed automated CI/CD workflows on AWS.",
                ],
            ),
        ],
        projects=[
            ProjectEntry(
                name="JobPilot Open-Source Tracker",
                description="Local-first job search and ATS resume tailoring platform.",
                technologies=["Python", "FastAPI", "SQLite", "HTMX", "Playwright"],
                bullets=[
                    "Implemented a deterministic guardrail validator ensuring 100% factual resume tailoring across 10+ job sources."
                ],
                link="https://github.com/aaravsharma/jobpilot",
            )
        ],
        education=[
            EducationEntry(
                institution="Indian Institute of Technology (IIT) Delhi",
                degree="B.Tech in Computer Science and Engineering",
                start_date="2017",
                end_date="2021",
                gpa_or_score="8.7/10",
            )
        ],
        certifications=["AWS Certified Developer - Associate"],
        links=["https://github.com/aaravsharma", "https://linkedin.com/in/aaravsharma"],
        target_titles=[
            "Senior Software Engineer",
            "Backend Engineer",
            "Python Engineer",
            "AI Engineer",
            "Full Stack Engineer",
        ],
        target_locations=["Bengaluru", "Bangalore", "India", "Remote"],
        remote_preference="hybrid",
        minimum_salary=2000000.0,
        salary_currency="INR",
        notice_period="30 days",
        work_authorization="Authorized to work in India; open to global remote",
        companies_to_avoid=[],
        visa_needs="No visa needed for India or Remote roles",
        bullet_bank=[
            "Implemented automated Pytest suite with 92% code coverage across 12 service repositories.",
            "Designed webhook ingestion queues processing 500,000 daily events with zero message loss.",
            "Mentored 4 junior engineers through code reviews and architecture design sessions.",
        ],
    )


def create_default_target_companies() -> TargetCompaniesConfig:
    """Provide a curated starter list of companies using Greenhouse, Lever, and Ashby."""
    return TargetCompaniesConfig(
        companies=[
            TargetCompanyEntry(
                name="Stripe", ats="greenhouse", board_token="stripe", domain="stripe.com"
            ),
            TargetCompanyEntry(
                name="Airbnb", ats="greenhouse", board_token="airbnb", domain="airbnb.com"
            ),
            TargetCompanyEntry(
                name="Cloudflare",
                ats="greenhouse",
                board_token="cloudflare",
                domain="cloudflare.com",
            ),
            TargetCompanyEntry(
                name="Databricks",
                ats="greenhouse",
                board_token="databricks",
                domain="databricks.com",
            ),
            TargetCompanyEntry(
                name="Figma", ats="greenhouse", board_token="figma", domain="figma.com"
            ),
            TargetCompanyEntry(
                name="GitLab", ats="greenhouse", board_token="gitlab", domain="gitlab.com"
            ),
            TargetCompanyEntry(
                name="Postman", ats="greenhouse", board_token="postman", domain="postman.com"
            ),
            TargetCompanyEntry(
                name="Razorpay", ats="greenhouse", board_token="razorpay", domain="razorpay.com"
            ),
            TargetCompanyEntry(
                name="Spotify", ats="lever", board_token="spotify", domain="spotify.com"
            ),
            TargetCompanyEntry(
                name="Netflix", ats="lever", board_token="netflix", domain="netflix.com"
            ),
            TargetCompanyEntry(
                name="Palantir", ats="lever", board_token="palantir", domain="palantir.com"
            ),
            TargetCompanyEntry(
                name="Linear", ats="ashby", board_token="linear", domain="linear.app"
            ),
            TargetCompanyEntry(
                name="Supabase", ats="ashby", board_token="supabase", domain="supabase.com"
            ),
            TargetCompanyEntry(
                name="LangChain", ats="ashby", board_token="langchain", domain="langchain.com"
            ),
        ]
    )


def load_answers_bank(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load deterministic screening-question answers from `data/master/answers_bank.yaml`.
    Falls back to safe generic defaults derived from `profile.yaml` if not configured yet.
    """
    bank_path = path or (settings.master_dir / "answers_bank.yaml")
    if bank_path.exists():
        try:
            raw = yaml.safe_load(bank_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
        except Exception:
            pass
    prof = load_profile()
    edu_first = prof.education[0] if prof.education else None
    return {
        "compensation": {
            "current_ctc_lpa": "",
            "current_ctc_inr": "",
            "current_ctc_text": "",
            "expected_ctc_lpa": "",
            "expected_ctc_inr": str(int(prof.minimum_salary)) if prof.minimum_salary else "",
            "expected_ctc_text": f"{int(prof.minimum_salary)} {prof.salary_currency}" if prof.minimum_salary else "",
            "currency": prof.salary_currency or "INR",
        },
        "notice_period": {
            "status": prof.notice_period or "30 days",
            "days_numeric": "30",
            "immediate_numeric": "30",
            "joining_date": "",
            "joining_date_iso": "",
            "text": prof.notice_period or "30 days",
        },
        "locations": {
            "current_city": prof.contact.location or "",
            "preferred_cities": list(prof.target_locations or []),
            "willing_to_relocate": "Yes",
        },
        "experience_years": {
            "total": str(max(1, len(prof.experience) * 2)) if prof.experience else "2",
        },
        "education": {
            "highest_degree": edu_first.degree if edu_first else "",
            "institution": edu_first.institution if edu_first else "",
            "graduation_year": edu_first.end_date if edu_first else "",
            "full_text": f"{edu_first.degree}, {edu_first.institution} ({edu_first.end_date})" if edu_first else "",
        },
        "work_authorization": {
            "india_authorized": "Yes",
            "requires_sponsorship": "No",
            "gender": "",
        },
    }


