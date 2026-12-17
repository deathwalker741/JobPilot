"""Interactive first-time onboarding wizard for JobPilot.

Prompts the user for their personal details, resume file, job preferences,
screening-question answers, and optional free API keys, then generates:
  - .env
  - data/master/profile.yaml
  - data/master/answers_bank.yaml
  - data/master/preferences.yaml
  - data/master/target_companies.yaml

All personal data stays strictly local (gitignored).
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import List

import yaml

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.db import init_db
from app.resume.parser import parse_resume_to_profile
from app.resume.profile import (
    ContactInfo,
    EducationEntry,
    ExperienceEntry,
    HardFilters,
    MasterProfile,
    PreferencesConfig,
    create_default_target_companies,
    save_preferences,
    save_profile,
    save_target_companies,
)


def _ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        val = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        return default
    return val if val else default


def _ask_list(prompt: str, default: List[str]) -> List[str]:
    default_str = ", ".join(default)
    raw = _ask(prompt, default_str)
    return [item.strip() for item in raw.split(",") if item.strip()]


def _write_env(gemini_key: str, groq_key: str) -> None:
    env_example = ROOT_DIR / ".env.example"
    env_file = ROOT_DIR / ".env"
    if env_example.exists():
        content = env_example.read_text(encoding="utf-8")
    else:
        content = (
            "DATABASE_URL=sqlite:///data/jobpilot.db\n"
            "DATA_DIR=data\n"
            "LLM_PROVIDER_ORDER=gemini,groq,openrouter,ollama\n"
            "GEMINI_API_KEY=\n"
            "GROQ_API_KEY=\n"
        )
    if gemini_key:
        content = content.replace("GEMINI_API_KEY=", f"GEMINI_API_KEY={gemini_key}", 1)
    if groq_key:
        content = content.replace("GROQ_API_KEY=", f"GROQ_API_KEY={groq_key}", 1)
    env_file.write_text(content, encoding="utf-8")
    print(f"  [OK] Wrote {env_file}")


def main() -> None:
    print("=" * 68)
    print("  Welcome to JobPilot — Personal AI Job Search & Application Setup")
    print("=" * 68)
    print("This wizard configures your local profile, preferences, and .env.")
    print("Press Enter to accept any [default] value. All data stays local.\n")

    master_dir = ROOT_DIR / "data" / "master"
    generated_dir = ROOT_DIR / "data" / "generated"
    master_dir.mkdir(parents=True, exist_ok=True)
    generated_dir.mkdir(parents=True, exist_ok=True)

    # 1. Personal & Contact Details
    print("--- Step 1 of 5: Personal & Contact Details ---")
    full_name = _ask("Full Name", "Alex Morgan")
    email = _ask("Email Address", "alex.morgan@example.com")
    phone = _ask("Phone Number (e.g. +91-9876543210)", "+91-9876543210")
    city = _ask("Current City", "Bengaluru")
    country = _ask("Country", "India")
    linkedin = _ask("LinkedIn Profile URL", "https://www.linkedin.com/in/your-profile")
    github = _ask("GitHub / Portfolio URL (optional)", "")

    # 2. Resume Import
    print("\n--- Step 2 of 5: Master Resume ---")
    print("Provide the path to your current resume (.pdf or .docx) to auto-parse it.")
    resume_input = _ask("Path to resume PDF/DOCX (leave blank to create a starter template)", "")
    resume_input = resume_input.strip().strip('"').strip("'")

    profile: MasterProfile | None = None
    if resume_input and Path(resume_input).exists():
        src_path = Path(resume_input)
        dest_resume = master_dir / src_path.name
        if src_path.resolve() != dest_resume.resolve():
            shutil.copy2(src_path, dest_resume)
        print(f"  [OK] Copied master resume to {dest_resume}")
        try:
            profile = parse_resume_to_profile(dest_resume, use_llm=False)
            print("  [OK] Parsed resume into structured profile.")
        except Exception as exc:
            print(f"  [WARN] Could not auto-parse resume ({exc}); creating editable template.")

    # 3. Career, Compensation & Notice Period
    print("\n--- Step 3 of 5: Career & Screening Question Defaults ---")
    cur_company = _ask("Current Company", "Acme Corp")
    cur_title = _ask("Current Job Title", "Product Manager")
    exp_years = _ask("Total Years of Experience (number)", "3")
    degree = _ask("Highest Degree (e.g. B.Tech, MBA, MS)", "B.Tech")
    university = _ask("University / Institution", "Your University")
    grad_year = _ask("Graduation Year", "2023")
    cur_ctc_lpa = _ask("Current CTC in LPA (e.g. 15, or leave blank)", "15")
    exp_ctc_lpa = _ask("Expected CTC in LPA (e.g. 22, or leave blank)", "22")
    notice_days = _ask("Notice Period in days (0 for immediate)", "30")
    notice_text = _ask(
        "Notice Period description",
        "Immediate joiner" if notice_days == "0" else f"{notice_days} days",
    )

    # 4. Target Roles, Locations & Excluded Companies
    print("\n--- Step 4 of 5: Target Roles & Filters ---")
    target_titles = _ask_list(
        "Target Job Titles (comma-separated)",
        [cur_title, "Senior " + cur_title],
    )
    preferred_cities = _ask_list(
        "Preferred Locations (comma-separated)",
        [city, "Remote"],
    )
    remote_pref = _ask("Remote Preference (remote / hybrid / onsite / any)", "hybrid").lower()
    companies_to_avoid = _ask_list(
        "Companies to NEVER apply to (e.g. your current employer, comma-separated)",
        [cur_company] if cur_company and cur_company != "Acme Corp" else [],
    )

    # 5. Optional Free API Keys
    print("\n--- Step 5 of 5: Optional Free AI API Keys ---")
    print("JobPilot runs in Zero-AI mode out of the box. For AI resume tailoring & emails,")
    print("you can optionally add a free Gemini API key (https://aistudio.google.com/apikey).")
    gemini_key = _ask("GEMINI_API_KEY (optional, press Enter to skip)", "")
    groq_key = _ask("GROQ_API_KEY (optional, press Enter to skip)", "")

    # Build & Save profile.yaml
    if profile is None:
        profile = MasterProfile(
            contact=ContactInfo(
                name=full_name,
                email=email,
                phone=phone,
                location=f"{city}, {country}",
                linkedin=linkedin,
                github=github,
            ),
            summary=f"{degree} graduate with {exp_years}+ years of experience as {cur_title} at {cur_company}.",
            experience=[
                ExperienceEntry(
                    company=cur_company,
                    title=cur_title,
                    location=city,
                    start_date="2023-01",
                    end_date="Present",
                    bullets=[
                        "Replace this bullet with your top quantified achievement from your resume."
                    ],
                )
            ],
            education=[
                EducationEntry(
                    institution=university,
                    degree=degree,
                    start_date="",
                    end_date=grad_year,
                )
            ],
        )
    else:
        profile.contact.name = full_name
        profile.contact.email = email
        profile.contact.phone = phone
        profile.contact.location = f"{city}, {country}"
        if linkedin:
            profile.contact.linkedin = linkedin
        if github:
            profile.contact.github = github

    profile.target_titles = target_titles
    profile.target_locations = preferred_cities
    profile.remote_preference = remote_pref
    profile.notice_period = notice_text
    profile.companies_to_avoid = companies_to_avoid
    if exp_ctc_lpa.replace(".", "", 1).isdigit():
        profile.minimum_salary = float(exp_ctc_lpa) * 100000.0
    save_profile(profile)
    print(f"  [OK] Saved {master_dir / 'profile.yaml'}")

    # Save answers_bank.yaml
    cur_inr = str(int(float(cur_ctc_lpa) * 100000)) if cur_ctc_lpa.replace(".", "", 1).isdigit() else ""
    exp_inr = str(int(float(exp_ctc_lpa) * 100000)) if exp_ctc_lpa.replace(".", "", 1).isdigit() else ""
    answers_bank = {
        "compensation": {
            "current_ctc_lpa": cur_ctc_lpa,
            "current_ctc_inr": cur_inr,
            "current_ctc_text": f"{cur_ctc_lpa} LPA" if cur_ctc_lpa else "",
            "expected_ctc_lpa": exp_ctc_lpa,
            "expected_ctc_inr": exp_inr,
            "expected_ctc_text": f"{exp_ctc_lpa} LPA (Negotiable)" if exp_ctc_lpa else "",
            "currency": "INR",
        },
        "notice_period": {
            "status": notice_text,
            "days_numeric": notice_days,
            "immediate_numeric": "0" if notice_days == "0" else notice_days,
            "joining_date": "",
            "joining_date_iso": "",
            "text": notice_text,
        },
        "locations": {
            "current_city": city,
            "country": country,
            "preferred_cities": preferred_cities,
            "willing_to_relocate": "Yes",
        },
        "experience_years": {
            "total": exp_years,
        },
        "education": {
            "highest_degree": degree,
            "institution": university,
            "graduation_year": grad_year,
            "full_text": f"{degree}, {university} ({grad_year})".strip(),
        },
        "work_authorization": {
            "india_authorized": "Yes",
            "requires_sponsorship": "No",
            "gender": "",
        },
    }
    answers_path = master_dir / "answers_bank.yaml"
    answers_path.write_text(yaml.safe_dump(answers_bank, sort_keys=False), encoding="utf-8")
    print(f"  [OK] Saved {answers_path}")

    # Save preferences.yaml
    prefs = PreferencesConfig(
        hard_filters=HardFilters(
            locations=[],
            exclude_companies=companies_to_avoid,
        ),
        disliked_companies=companies_to_avoid,
    )
    save_preferences(prefs)
    print(f"  [OK] Saved {master_dir / 'preferences.yaml'}")

    # Save starter target_companies.yaml if missing
    tc_path = master_dir / "target_companies.yaml"
    if not tc_path.exists():
        save_target_companies(create_default_target_companies())
        print(f"  [OK] Saved starter {tc_path}")

    # Write .env & initialize SQLite DB
    _write_env(gemini_key, groq_key)
    init_db()
    print("  [OK] Initialized local SQLite database (data/jobpilot.db)")

    print("\n" + "=" * 68)
    print("  Setup complete! Next steps:")
    print("  1. Review/edit data/master/profile.yaml to verify your resume bullets.")
    print("  2. Start the web dashboard:  start_portal.bat")
    print("     (or: .\\.venv\\Scripts\\uvicorn app.main:app --reload --port 8000)")
    print("  3. Open http://localhost:8000 in your browser.")
    print("  4. For LinkedIn/Naukri/Gmail automation, run launch_chrome_debug.bat")
    print("     and log in once in that Chrome window.")
    print("=" * 68)


if __name__ == "__main__":
    main()
