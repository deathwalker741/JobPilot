"""CLI to parse master resume into profile.yaml and review/approve profile & preferences."""

from __future__ import annotations

import argparse
from pathlib import Path

from app.config import settings
from app.resume.parser import parse_resume_file_to_yaml
from app.resume.profile import (
    get_preferences_path,
    get_profile_path,
    get_target_companies_path,
    load_preferences,
    load_profile,
    load_target_companies,
)


def find_master_resume_file(master_dir: Path) -> Path | None:
    """Locate the first PDF, DOCX, or TXT file in data/master/."""
    for ext in ("*.pdf", "*.docx", "*.txt"):
        matches = list(master_dir.glob(ext))
        if matches:
            return matches[0]
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="JobPilot Profile & Master Resume CLI")
    parser.add_argument(
        "--parse",
        type=str,
        default="",
        help="Path to resume PDF/DOCX/TXT to parse into data/master/profile.yaml",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Use deterministic regex parser instead of LLM",
    )
    args = parser.parse_args()

    settings.ensure_dirs()

    if args.parse:
        resume_path = Path(args.parse)
        profile = parse_resume_file_to_yaml(resume_path, use_llm=not args.no_llm)
        print(f"Parsed {resume_path} -> {get_profile_path()}")
    else:
        auto_resume = find_master_resume_file(settings.master_dir)
        if auto_resume and not get_profile_path().exists():
            profile = parse_resume_file_to_yaml(auto_resume, use_llm=not args.no_llm)
            print(f"Auto-parsed {auto_resume} -> {get_profile_path()}")
        else:
            profile = load_profile()

    prefs = load_preferences()
    targets = load_target_companies()

    print("\n=== JobPilot Master Profile Summary ===")
    print(f"Name           : {profile.contact.name}")
    print(f"Email          : {profile.contact.email}")
    print(f"Location       : {profile.contact.location}")
    print(f"Summary        : {profile.summary[:100]}...")
    print(f"Skills ({len(profile.skills)})   : {', '.join(profile.all_skill_names()[:12])}")
    print(f"Experience     : {len(profile.experience)} role(s)")
    for exp in profile.experience:
        print(f"  - {exp.title} @ {exp.company} ({exp.start_date} -> {exp.end_date})")
    print(f"Bullet Bank    : {len(profile.bullet_bank)} extra bullet(s)")
    print(f"Profile Path   : {get_profile_path()}")
    print(f"Prefs Path     : {get_preferences_path()} (remote={prefs.hard_filters.allowed_remote_types})")
    print(f"Targets Path   : {get_target_companies_path()} ({len(targets.companies)} companies)")


if __name__ == "__main__":
    main()

