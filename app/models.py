"""SQLModel database models and common data shapes for JobPilot (Section 6)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field as PydanticField
from sqlalchemy import Column, JSON
from sqlmodel import Field, SQLModel

IST_TIMEZONE = timezone(timedelta(hours=5, minutes=30), name="IST")


def utcnow() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


def now_ist() -> datetime:
    """Return current datetime in Indian Standard Time (IST, UTC+05:30)."""
    return datetime.now(IST_TIMEZONE)


def to_ist(dt: Optional[datetime]) -> Optional[datetime]:
    """Convert any UTC or naive datetime to Indian Standard Time (IST)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST_TIMEZONE)


def format_ist(dt: Optional[datetime], fmt: str = "%d %b %Y, %I:%M %p IST") -> str:
    """Format a datetime into a clean Indian Standard Time (IST) string."""
    ist_dt = to_ist(dt)
    if not ist_dt:
        return ""
    return ist_dt.strftime(fmt)


class JobStatus(str, Enum):
    NEW = "new"
    SHORTLISTED = "shortlisted"
    SKIPPED = "skipped"
    EXPIRED = "expired"


class ApplicationMethod(str, Enum):
    PORTAL = "portal"
    EMAIL = "email"
    FORM = "form"
    REFERRAL = "referral"


class ApplicationStatus(str, Enum):
    PREPARED = "prepared"
    APPLIED = "applied"
    ACKNOWLEDGED = "acknowledged"
    SCREENING = "screening"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    GHOSTED = "ghosted"


class MessageClassification(str, Enum):
    ACKNOWLEDGEMENT = "acknowledgement"
    INTERVIEW_REQUEST = "interview_request"
    ASSESSMENT = "assessment"
    REJECTION = "rejection"
    OFFER = "offer"
    RECRUITER_OUTREACH = "recruiter_outreach"
    OTHER = "other"


class JobPosting(BaseModel):
    """Common schema returned by every job source plugin before DB persistence."""

    source: str
    source_id: str
    url: str
    apply_url: Optional[str] = None
    title: str
    company: str
    location: str = "Unknown"
    remote_type: str = "unknown"  # remote, hybrid, onsite, unknown
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    description_text: str = ""
    posted_at: Optional[datetime] = None
    fetched_at: datetime = PydanticField(default_factory=utcnow)


class Job(SQLModel, table=True):
    """jobs: id, source, source_id, url, apply_url, title, company, location, remote_type,
    salary_min/max/currency, description_text, posted_at, fetched_at, hash, status
    """

    __tablename__ = "jobs"

    id: Optional[int] = Field(default=None, primary_key=True)
    source: str = Field(index=True)
    source_id: str = Field(index=True)
    url: str
    apply_url: Optional[str] = Field(default=None)
    title: str = Field(index=True)
    company: str = Field(index=True)
    location: str = Field(default="Unknown")
    remote_type: str = Field(default="unknown")
    salary_min: Optional[float] = Field(default=None)
    salary_max: Optional[float] = Field(default=None)
    salary_currency: Optional[str] = Field(default=None)
    description_text: str = Field(default="")
    posted_at: Optional[datetime] = Field(default=None)
    fetched_at: datetime = Field(default_factory=utcnow)
    hash: str = Field(index=True, unique=True)
    status: JobStatus = Field(default=JobStatus.NEW, index=True)
    extra_sources: List[str] = Field(default_factory=list, sa_column=Column(JSON))


class JobScore(SQLModel, table=True):
    """job_scores: job_id, embedding_score, keyword_score, llm_score, final_score,
    matched_skills, missing_skills, rationale, scored_at
    """

    __tablename__ = "job_scores"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="jobs.id", unique=True, index=True)
    embedding_score: float = Field(default=0.0)
    keyword_score: float = Field(default=0.0)
    rules_score: float = Field(default=0.0)
    llm_score: float = Field(default=0.0)
    final_score: float = Field(default=0.0, index=True)
    matched_skills: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    missing_skills: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    rationale: str = Field(default="")
    worth_applying: bool = Field(default=True)
    scored_at: datetime = Field(default_factory=utcnow)


class Resume(SQLModel, table=True):
    """resumes: id, job_id, version, file_path_pdf, file_path_docx, keywords_used,
    ats_score, diff_vs_master, created_at, approved
    """

    __tablename__ = "resumes"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="jobs.id", index=True)
    version: int = Field(default=1)
    file_path_pdf: str = Field(default="")
    file_path_docx: str = Field(default="")
    keywords_used: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    missing_keywords: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    ats_score: float = Field(default=0.0)
    diff_vs_master: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utcnow)
    approved: bool = Field(default=False)


class CoverNote(SQLModel, table=True):
    """cover_notes: id, job_id, text, created_at, approved"""

    __tablename__ = "cover_notes"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="jobs.id", index=True)
    text: str = Field(default="")
    created_at: datetime = Field(default_factory=utcnow)
    approved: bool = Field(default=False)


class Application(SQLModel, table=True):
    """applications: id, job_id, resume_id, method, applied_at, status, follow_up_at, notes"""

    __tablename__ = "applications"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="jobs.id", index=True)
    resume_id: Optional[int] = Field(default=None, foreign_key="resumes.id")
    method: ApplicationMethod = Field(default=ApplicationMethod.PORTAL)
    applied_at: Optional[datetime] = Field(default=None)
    status: ApplicationStatus = Field(default=ApplicationStatus.PREPARED, index=True)
    follow_up_at: Optional[datetime] = Field(default=None)
    notes: str = Field(default="")


class Message(SQLModel, table=True):
    """messages: id, application_id, direction, from, subject, snippet, received_at,
    classification, gmail_message_id
    """

    __tablename__ = "messages"

    id: Optional[int] = Field(default=None, primary_key=True)
    application_id: Optional[int] = Field(default=None, foreign_key="applications.id", index=True)
    direction: str = Field(default="inbound")  # inbound or outbound
    sender: str = Field(default="", alias="from")
    subject: str = Field(default="")
    snippet: str = Field(default="")
    received_at: datetime = Field(default_factory=utcnow)
    classification: MessageClassification = Field(default=MessageClassification.OTHER)
    gmail_message_id: Optional[str] = Field(default=None, index=True, unique=True)


class Event(SQLModel, table=True):
    """events: id, application_id, type, timestamp, detail (full audit trail)"""

    __tablename__ = "events"

    id: Optional[int] = Field(default=None, primary_key=True)
    application_id: int = Field(foreign_key="applications.id", index=True)
    type: str = Field(index=True)
    timestamp: datetime = Field(default_factory=utcnow)
    detail: str = Field(default="")


class AnswerBank(SQLModel, table=True):
    """answers_bank: question_pattern, answer, last_used"""

    __tablename__ = "answers_bank"

    id: Optional[int] = Field(default=None, primary_key=True)
    question_pattern: str = Field(index=True, unique=True)
    answer: str
    approved: bool = Field(default=True)
    last_used: Optional[datetime] = Field(default=None)


class RunLog(SQLModel, table=True):
    """runs: id, step, started_at, finished_at, counts, errors"""

    __tablename__ = "runs"

    id: Optional[int] = Field(default=None, primary_key=True)
    step: str = Field(index=True)
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: Optional[datetime] = Field(default=None)
    counts: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    errors: List[str] = Field(default_factory=list, sa_column=Column(JSON))


class LLMCache(SQLModel, table=True):
    """SQLite cache for LLM outputs by (task, input_hash) so re-runs cost nothing (Section 9)."""

    __tablename__ = "llm_cache"

    id: Optional[int] = Field(default=None, primary_key=True)
    task: str = Field(index=True)
    input_hash: str = Field(index=True, unique=True)
    provider: str
    response_text: str
    created_at: datetime = Field(default_factory=utcnow)

