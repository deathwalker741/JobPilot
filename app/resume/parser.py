"""Resume text extraction (PDF/DOCX/TXT) and structured MasterProfile parser (Section 5)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

import docx
import pdfplumber

from app.config import logger
from app.llm import LLMError, llm
from app.llm.prompts import profile_extract
from app.llm.prompts.profile_extract import (
    ContactInfo,
    EducationEntry,
    ExperienceEntry,
    ProfileExtractSchema,
    SkillCategoryLine,
    SkillItem,
)
from app.resume.profile import MasterProfile, save_profile


def extract_text_from_file(file_path: Path) -> str:
    """Extract plain text from a PDF, DOCX, or TXT/MD resume file."""
    if not file_path.exists():
        raise FileNotFoundError(f"Resume file not found: {file_path}")

    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        pages_text: List[str] = []
        with pdfplumber.open(str(file_path)) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if text.strip():
                    pages_text.append(text)
        return "\n\n".join(pages_text).strip()

    if suffix == ".docx":
        doc = docx.Document(str(file_path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        return "\n".join(paragraphs).strip()

    if suffix in (".txt", ".md"):
        return file_path.read_text(encoding="utf-8").strip()

    raise ValueError(f"Unsupported resume file format: {suffix}")


COMMON_SKILLS = [
    "Python",
    "SQL",
    "Excel",
    "Power BI",
    "Tableau",
    "Financial Modeling",
    "Market Access",
    "Pricing Strategy",
    "Profitability Analysis",
    "Real-World Data",
    "RWD",
    "Variance Analysis",
    "Market Sizing",
    "Feasibility Analysis",
    "Competitive Landscape",
    "KPI Dashboarding",
    "Google Analytics",
    "GenAI",
    "ChatGPT API",
    "PowerPoint",
    "JIRA",
    "Bitbucket",
    "Java",
    "JavaScript",
    "TypeScript",
    "Go",
    "Rust",
    "C++",
    "FastAPI",
    "Django",
    "Flask",
    "React",
    "Next.js",
    "Node.js",
    "PostgreSQL",
    "MySQL",
    "SQLite",
    "MongoDB",
    "Redis",
    "Docker",
    "Kubernetes",
    "AWS",
    "GCP",
    "Azure",
    "Git",
    "Pytest",
    "Playwright",
    "Linux",
    "Tailwind",
    "HTMX",
    "Machine Learning",
    "LLM",
    "Pandas",
    "Spark",
]


def fallback_regex_parse_resume(resume_text: str) -> ProfileExtractSchema:
    """Deterministic regex fallback parser so resume parsing works even when offline."""
    lines = [line.strip() for line in resume_text.splitlines() if line.strip()]
    name = lines[0].split("|")[0].strip().title() if lines else "Candidate Name"

    email_match = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", resume_text)
    email = email_match.group(0) if email_match else ""

    phone_match = re.search(r"(\(\+?\d{1,3}\)\s*\d[\d\s\-]{7,13}\d|\+?\d[\d\s\-]{8,14}\d)", resume_text)
    phone = phone_match.group(1).strip() if phone_match else ""

    linkedin_match = re.search(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w\-]+", resume_text)
    github_match = re.search(r"(?:https?://)?(?:www\.)?github\.com/[\w\-]+", resume_text)

    loc = "Bengaluru, India" if "bengaluru" in resume_text.lower() else ""

    # Extract skills mentioned in the resume text
    found_skills: List[SkillItem] = []
    for skill in COMMON_SKILLS:
        pattern = r"(?<![A-Za-z0-9])" + re.escape(skill) + r"(?![A-Za-z0-9])"
        if re.search(pattern, resume_text, re.IGNORECASE):
            found_skills.append(SkillItem(name=skill))

    # Extract structured experience blocks:
    # Supports both "Title | Company   Date - Date" and "Title at Company (Date - Date)"
    experiences: List[ExperienceEntry] = []
    pipe_exp_pattern = re.compile(
        r"^(?P<title>[A-Za-z][A-Za-z0-9\s()'’/&,-]{2,50}?)\s*\|\s*"
        r"(?P<company>[A-Za-z0-9][A-Za-z0-9\s.&,-]{2,50}?)\s+"
        r"(?P<start>(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4}|\d{4}(?:-\d{2})?)\s*"
        r"(?:to|-|–)\s*"
        r"(?P<end>Present|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4}|\d{4}(?:-\d{2})?)$",
        re.IGNORECASE,
    )
    at_exp_pattern = re.compile(
        r"(?P<title>[A-Za-z][A-Za-z0-9\s/&,-]{2,45}?)\s+at\s+"
        r"(?P<company>[A-Za-z0-9][A-Za-z0-9\s.&,-]{1,45}?)\s*"
        r"\((?P<start>\d{4}(?:-\d{2})?)\s*(?:to|-|–)\s*(?P<end>Present|\d{4}(?:-\d{2})?)\)",
        re.IGNORECASE,
    )

    current_exp: Optional[ExperienceEntry] = None
    in_education = False
    in_core_skills = False
    educations: List[EducationEntry] = []
    skill_categories: List[SkillCategoryLine] = []

    for line in lines:
        upper = line.upper()
        if upper in ("EDUCATION", "CORE SKILLS", "SKILLS", "PROJECTS"):
            if current_exp and current_exp.bullets:
                experiences.append(current_exp)
                current_exp = None
            in_education = upper == "EDUCATION"
            in_core_skills = upper in ("CORE SKILLS", "SKILLS")
            continue

        if in_core_skills:
            if ":" in line:
                cat, items_str = line.split(":", 1)
                skill_categories.append(
                    SkillCategoryLine(category=cat.strip(), items=items_str.strip())
                )
            elif skill_categories:
                skill_categories[-1].items = f"{skill_categories[-1].items} {line}".strip()
            continue

        if in_education:
            if re.search(
                r"\b(MBA|B\.?Tech|B\.?E\.?|B\.?Sc|M\.?Tech|M\.?S\.?|Bachelor|Master)\b",
                line,
                re.I,
            ):
                if "|" in line:
                    deg_part, rest = line.split("|", 1)
                    date_m = re.search(
                        r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4})\s*(?:-|–|to)\s*((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4}|Present)",
                        rest,
                    )
                    inst = rest[: date_m.start()].strip() if date_m else rest.strip()
                    educations.append(
                        EducationEntry(
                            institution=inst,
                            degree=deg_part.strip(),
                            start_date=date_m.group(1) if date_m else "",
                            end_date=date_m.group(2) if date_m else "",
                            bullets=[],
                        )
                    )
                elif "," in line:
                    parts = [p.strip() for p in line.split(",")]
                    degree = parts[0].replace("Education:", "").strip()
                    institution = parts[1] if len(parts) > 1 else "University"
                    educations.append(
                        EducationEntry(institution=institution, degree=degree, bullets=[])
                    )
            elif educations and line.startswith(("-", "*", "•")):
                educations[-1].bullets.append(line.lstrip("-*• ").strip())
            elif educations and educations[-1].bullets:
                educations[-1].bullets[-1] = f"{educations[-1].bullets[-1]} {line}".strip()
            continue

        m_pipe = pipe_exp_pattern.match(line)
        if m_pipe and "MBA" not in m_pipe.group("title").upper():
            if current_exp:
                experiences.append(current_exp)
            current_exp = ExperienceEntry(
                company=m_pipe.group("company").strip(),
                title=m_pipe.group("title").strip(),
                start_date=m_pipe.group("start").strip(),
                end_date=m_pipe.group("end").strip(),
                location="",
                bullets=[],
            )
            continue

        if current_exp is not None:
            if not current_exp.bullets and re.match(r"^[A-Z][a-z]+,\s+[A-Z]", line):
                current_exp.location = line.strip()
            elif line.startswith(("-", "*", "•")):
                current_exp.bullets.append(line.lstrip("-*• ").strip())
            elif (
                current_exp.bullets
                and not re.match(r"^[A-Z][a-z]+,\s+[A-Z]", line)
                and (len(line) > 10 or line.endswith("."))
            ):
                # Continuation of wrapped PDF bullet line
                current_exp.bullets[-1] = f"{current_exp.bullets[-1]} {line}".strip()

    if current_exp:
        experiences.append(current_exp)

    if not experiences:
        all_bullets = [
            l.lstrip("-*• ").strip() for l in lines if l.startswith(("-", "*", "•"))
        ]
        for match in at_exp_pattern.finditer(resume_text):
            experiences.append(
                ExperienceEntry(
                    company=match.group("company").strip(),
                    title=match.group("title").strip(),
                    start_date=match.group("start").strip(),
                    end_date=match.group("end").strip(),
                    bullets=all_bullets[:4] if all_bullets else ["Delivered key milestones."],
                )
            )

    if not educations:
        for line in lines:
            if re.search(
                r"\b(MBA|B\.?Tech|B\.?E\.?|B\.?Sc|M\.?Tech|M\.?S\.?|Bachelor|Master)\b",
                line,
                re.I,
            ) and "," in line:
                parts = [p.strip() for p in line.split(",")]
                degree = parts[0].replace("Education:", "").strip()
                institution = parts[1] if len(parts) > 1 else "University"
                educations.append(EducationEntry(institution=institution, degree=degree))

    # Extract summary section
    summary_parts: List[str] = []
    in_summary = False
    for line in lines:
        if line.upper() in ("PROFESSIONAL SUMMARY", "SUMMARY"):
            in_summary = True
            continue
        if line.upper() in ("WORK EXPERIENCE", "EXPERIENCE", "EDUCATION"):
            break
        if in_summary:
            summary_parts.append(line)

    if not summary_parts:
        summary_parts = [
            line.replace("Summary:", "").strip()
            for line in lines[1:4]
            if not line.startswith(("-", "*", "•", "Experience", "Education"))
        ]
    summary = " ".join(summary_parts).strip() or "Experienced professional."

    default_bold_phrases = [
        "Market access",
        "pricing strategy",
        "pricing and profitability analysis",
        "financial modeling",
        "Power BI",
        "Tableau",
        "SQL",
        "Python",
        "market-access strategy",
        "real-world-data (RWD)",
        "pricing and competitive-benchmarking frameworks",
        "pricing and profitability insights",
        "Excel",
        "financial and market data",
        "variance analysis",
        "cross-functional and cross-geography",
        "pharmaceutical",
        "pricing and business-development",
        "RWD Feasibility Reports",
        "pharma market-access",
    ]
    present_bold = [p for p in default_bold_phrases if p.lower() in resume_text.lower()]

    return ProfileExtractSchema(
        contact=ContactInfo(
            name=name,
            email=email,
            phone=phone,
            location=loc,
            linkedin=linkedin_match.group(0) if linkedin_match else "",
            github=github_match.group(0) if github_match else "",
        ),
        summary=summary,
        skills=found_skills,
        skill_categories=skill_categories,
        bold_phrases=present_bold,
        experience=experiences,
        education=educations,
    )


def parse_resume_text_to_profile(
    resume_text: str,
    use_llm: bool = True,
) -> MasterProfile:
    """Convert raw resume text into a structured MasterProfile using LLM with regex fallback."""
    if use_llm:
        try:
            prompt = profile_extract.build_prompt(resume_text)
            extracted = llm(
                prompt,
                schema=ProfileExtractSchema,
                task="profile_extract",
                system_prompt=profile_extract.SYSTEM_PROMPT,
            )
            return MasterProfile.from_extracted(extracted)
        except LLMError as exc:
            logger.warning("LLM profile_extract failed (%s); using deterministic fallback.", exc)

    extracted = fallback_regex_parse_resume(resume_text)
    return MasterProfile.from_extracted(extracted)


def parse_resume_file_to_yaml(
    resume_file: Path,
    output_yaml: Optional[Path] = None,
    use_llm: bool = True,
) -> MasterProfile:
    """Extract text from a resume file (PDF/DOCX/TXT), convert to MasterProfile, and save YAML."""
    raw_text = extract_text_from_file(resume_file)
    profile = parse_resume_text_to_profile(raw_text, use_llm=use_llm)
    save_profile(profile, output_yaml)
    return profile

