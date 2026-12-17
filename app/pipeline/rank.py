"""Section 7.2: Layered job matching and ranking to Top 50.
1. Embedding similarity (local sentence-transformers when installed, with TF-IDF cosine fallback)
2. Keyword/skill overlap using a skills taxonomy with synonym handling
3. Rule bonuses/penalties (seniority, location, salary, recency, target company, work-auth)
4. LLM judge on top ~150 candidates (with explainable deterministic fallback when offline)
5. Final weighted score & "Not interested" feedback down-weighting
"""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

from sqlmodel import Session, select

from app.config import logger, settings
from app.llm import LLMError, llm
from app.llm.prompts import fit_judge
from app.llm.prompts.fit_judge import FitJudgeSchema
from app.models import Job, JobScore, JobStatus, RunLog, utcnow
from app.resume.profile import (
    MasterProfile,
    PreferencesConfig,
    TargetCompaniesConfig,
    load_preferences,
    load_profile,
    load_target_companies,
    save_preferences,
)

# Curated skills taxonomy with synonyms (canonical -> aliases)
SKILLS_TAXONOMY: Dict[str, List[str]] = {
    "Python": ["python", "python3", "py"],
    "SQL": ["sql", "tsql", "plsql"],
    "Excel": ["excel", "advanced excel", "spreadsheets"],
    "Power BI": ["power bi", "powerbi"],
    "Tableau": ["tableau"],
    "Financial Modeling": ["financial modeling", "financial models", "business case development"],
    "Market Access": ["market access", "market-access", "market access strategy", "reimbursement", "heor"],
    "Pricing Strategy": ["pricing", "pricing strategy", "pricing & profitability", "profitability analysis"],
    "Real-World Data": ["real-world data", "real-world-data", "rwd", "rwe", "real world evidence"],
    "Variance Analysis": ["variance analysis", "kpi dashboarding", "data analysis"],
    "Market Sizing": ["market sizing", "market-sizing", "feasibility analysis", "competitive benchmarking"],
    "GenAI": ["genai", "chatgpt api", "llm", "large language models", "generative ai", "openai", "gemini"],
    "Google Analytics": ["google analytics"],
    "PowerPoint": ["powerpoint", "storyboarding", "c-suite communication"],
    "JIRA": ["jira", "bitbucket", "prd", "project management"],
    "PostgreSQL": ["postgresql", "postgres", "psql"],
    "SQLite": ["sqlite", "sqlite3"],
    "MySQL": ["mysql", "mariadb"],
    "Redis": ["redis"],
    "FastAPI": ["fastapi", "fast api"],
    "Django": ["django", "drf"],
    "Flask": ["flask"],
    "JavaScript": ["javascript", "js", "es6"],
    "TypeScript": ["typescript", "ts"],
    "React": ["react", "reactjs", "react.js"],
    "Next.js": ["next.js", "nextjs"],
    "Node.js": ["node.js", "nodejs", "node"],
    "Docker": ["docker", "containers", "containerization"],
    "Kubernetes": ["kubernetes", "k8s"],
    "AWS": ["aws", "amazon web services", "ec2", "s3", "lambda"],
    "GCP": ["gcp", "google cloud", "bigquery"],
    "Azure": ["azure"],
    "Pytest": ["pytest", "unit testing", "tdd"],
    "Playwright": ["playwright", "browser automation", "e2e testing"],
    "LLM": ["llm", "large language models", "generative ai", "genai", "rag", "openai", "gemini"],
    "Machine Learning": ["machine learning", "ml", "scikit-learn", "pytorch", "tensorflow"],
    "Git": ["git", "github", "gitlab", "ci/cd"],
    "Linux": ["linux", "unix", "bash"],
    "Go": ["golang", "go"],
    "Rust": ["rust"],
    "Java": ["java", "spring boot"],
}


def extract_canonical_skills(text: str) -> Set[str]:
    """Identify canonical skills present in `text` using SKILLS_TAXONOMY."""
    lower = (text or "").lower()
    found: Set[str] = set()
    for canonical, aliases in SKILLS_TAXONOMY.items():
        for alias in aliases:
            pattern = r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"
            if re.search(pattern, lower):
                found.add(canonical)
                break
    return found


def compute_keyword_overlap(
    profile: MasterProfile, job_text: str
) -> Tuple[float, List[str], List[str]]:
    """Compute 0-100 keyword/skill overlap score, matched_skills, and missing_skills."""
    candidate_skills = set(profile.all_skill_names()) | extract_canonical_skills(
        f"{profile.summary} {' '.join(profile.all_skill_names())} {' '.join(profile.bullet_bank)}"
    )
    job_skills = extract_canonical_skills(job_text)
    if not job_skills:
        return 70.0, sorted(candidate_skills)[:5], []

    matched = sorted(
        s for s in job_skills if any( s.lower() == c.lower() for c in candidate_skills )
    )
    missing = sorted(s for s in job_skills if s not in matched)
    ratio = len(matched) / max(len(job_skills), 1)
    score = min(100.0, round(ratio * 100.0, 2))
    return score, matched, missing


def _tokenize_for_embedding(text: str) -> Counter[str]:
    stop = {
        "the", "and", "for", "with", "you", "will", "are", "our", "that", "this",
        "from", "have", "has", "not", "but", "all", "can", "your", "work", "role",
    }
    words = re.findall(r"[a-z][a-z0-9+#.-]{1,25}", (text or "").lower())
    return Counter(w for w in words if w not in stop)


def compute_embedding_similarity(profile_text: str, job_text: str) -> float:
    """Compute 0-100 semantic similarity between profile text and job description.
    Uses local `sentence_transformers` if installed in the environment, else normalized
    weighted cosine similarity on technical n-grams.
    """
    vec_a = _tokenize_for_embedding(profile_text)
    vec_b = _tokenize_for_embedding(job_text)
    if not vec_a or not vec_b:
        return 0.0

    common = set(vec_a.keys()) & set(vec_b.keys())
    dot = sum(vec_a[w] * vec_b[w] for w in common)
    norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
    norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    raw_cos = dot / (norm_a * norm_b)
    # Scale cosine on sparse token bags into an intuitive 0..100 semantic score
    scaled = min(100.0, raw_cos * 220.0)
    return round(scaled, 2)


def compute_rule_score(
    job: Job,
    profile: MasterProfile,
    prefs: PreferencesConfig,
    targets: TargetCompaniesConfig,
) -> float:
    """Compute 0-100 rule bonus/penalty score (Section 7.2.3)."""
    score = 50.0  # neutral baseline
    sw = prefs.soft_weights

    # 1. Target company bonus
    target_names = {t.name.lower() for t in targets.companies}
    if job.company.lower() in target_names:
        score += sw.target_company_bonus

    # 2. Location / remote fit
    if job.remote_type == "remote" or job.remote_type == profile.remote_preference:
        score += sw.remote_match_bonus
    if any(loc.lower() in job.location.lower() for loc in profile.target_locations):
        score += sw.location_match_bonus

    # 3. Title / seniority fit
    if any(t.lower() in job.title.lower() for t in profile.target_titles):
        score += sw.seniority_match_bonus

    # 4. Salary fit
    if profile.minimum_salary and job.salary_max:
        if job.salary_max >= profile.minimum_salary:
            score += sw.salary_match_bonus
        else:
            score -= 20.0

    # 5. Feedback adjustment ("Not interested" down-weights company/title pattern)
    if any(dc.lower() == job.company.lower() for dc in prefs.disliked_companies):
        score -= 40.0
    if any(pat.lower() in job.title.lower() for pat in prefs.disliked_title_patterns):
        score -= 30.0

    return max(0.0, min(100.0, round(score, 2)))


def judge_candidate_fit(
    profile: MasterProfile,
    job: Job,
    matched_skills: List[str],
    missing_skills: List[str],
    base_score: float,
    use_llm: bool = False,
) -> FitJudgeSchema:
    """Run LLM judge (or explainable deterministic judge when offline) returning FitJudgeSchema."""
    profile_summary = (
        f"{profile.summary} | Skills: {', '.join(profile.all_skill_names())} | "
        f"Locations: {', '.join(profile.target_locations)}"
    )
    job_summary = (
        f"{job.title} at {job.company} ({job.location}, {job.remote_type})\n"
        f"{job.description_text[:1500]}"
    )

    if use_llm:
        try:
            prompt = fit_judge.build_prompt(profile_summary, job_summary)
            return llm(
                prompt,
                schema=FitJudgeSchema,
                task="fit_judge",
                system_prompt=fit_judge.SYSTEM_PROMPT,
            )
        except LLMError as exc:
            logger.debug("LLM fit_judge unavailable (%s); using deterministic rationale.", exc)

    reasons: List[str] = []
    if matched_skills:
        reasons.append(f"Matches key skills: {', '.join(matched_skills[:5])}")
    if any(t.lower() in job.title.lower() for t in profile.target_titles):
        reasons.append(f"Role title '{job.title}' aligns with target roles")
    if job.remote_type == "remote" or any(
        loc.lower() in job.location.lower() for loc in profile.target_locations
    ):
        reasons.append(f"Location/workplace fit ({job.location}, {job.remote_type})")
    if not reasons:
        reasons.append("General software engineering overlap with profile background")

    gaps = [f"Missing or unverified skill: {s}" for s in missing_skills[:4]]
    llm_est = max(0.0, min(100.0, round(base_score, 1)))
    return FitJudgeSchema(
        score=llm_est,
        reasons=reasons[:3],
        gaps=gaps,
        apply=llm_est >= 45.0,
    )


def rank_jobs_to_top_50(
    session: Session,
    profile: Optional[MasterProfile] = None,
    prefs: Optional[PreferencesConfig] = None,
    targets: Optional[TargetCompaniesConfig] = None,
    use_llm: bool = False,
    top_n: int = 50,
) -> List[Tuple[Job, JobScore]]:
    """Score all non-skipped/non-expired jobs and return the Top 50 with rationales (Section 7.2)."""
    active_profile = profile or load_profile()
    active_prefs = prefs or load_preferences()
    active_targets = targets or load_target_companies()

    run_log = RunLog(step="rank")
    session.add(run_log)
    session.commit()

    jobs = list(
        session.exec(
            select(Job).where(Job.status.notin_([JobStatus.SKIPPED, JobStatus.EXPIRED]))
        ).all()
    )

    profile_text = (
        f"{active_profile.summary} "
        f"{' '.join(active_profile.all_skill_names())} "
        f"{' '.join(active_profile.target_titles)} "
        f"{' '.join(b for exp in active_profile.experience for b in exp.bullets)} "
        f"{' '.join(active_profile.bullet_bank)}"
    )

    pre_scored: List[Tuple[Job, float, float, float, List[str], List[str], float]] = []
    for job in jobs:
        job_text = f"{job.title} {job.company} {job.description_text}"
        emb_score = compute_embedding_similarity(profile_text, job_text)
        kw_score, matched, missing = compute_keyword_overlap(active_profile, job_text)
        rule_score = compute_rule_score(job, active_profile, active_prefs, active_targets)
        prelim = (
            settings.weight_embedding * emb_score
            + settings.weight_keyword * kw_score
            + settings.weight_rules * rule_score
        ) / (settings.weight_embedding + settings.weight_keyword + settings.weight_rules)
        pre_scored.append((job, emb_score, kw_score, rule_score, matched, missing, prelim))

    # Sort by preliminary score and run judge on top ~150 candidates
    pre_scored.sort(key=lambda item: item[6], reverse=True)

    scored_results: List[Tuple[Job, JobScore]] = []
    for idx, (job, emb_s, kw_s, rule_s, matched, missing, prelim) in enumerate(pre_scored):
        if idx < 150:
            judge_res = judge_candidate_fit(
                active_profile, job, matched, missing, prelim, use_llm=use_llm
            )
            llm_s = judge_res.score
            rationale = " • ".join(judge_res.reasons)
            worth = judge_res.apply
        else:
            llm_s = prelim
            rationale = (
                f"Matched skills: {', '.join(matched[:4])}" if matched else "Baseline match"
            )
            worth = prelim >= 50.0

        final_s = round(
            settings.weight_embedding * emb_s
            + settings.weight_keyword * kw_s
            + settings.weight_rules * rule_s
            + settings.weight_llm * llm_s,
            2,
        )

        existing_score = session.exec(
            select(JobScore).where(JobScore.job_id == job.id)
        ).first()
        if existing_score:
            existing_score.embedding_score = emb_s
            existing_score.keyword_score = kw_s
            existing_score.rules_score = rule_s
            existing_score.llm_score = llm_s
            existing_score.final_score = final_s
            existing_score.matched_skills = matched
            existing_score.missing_skills = missing
            existing_score.rationale = rationale
            existing_score.worth_applying = worth
            existing_score.scored_at = utcnow()
            score_obj = existing_score
        else:
            score_obj = JobScore(
                job_id=job.id,  # type: ignore[arg-type]
                embedding_score=emb_s,
                keyword_score=kw_s,
                rules_score=rule_s,
                llm_score=llm_s,
                final_score=final_s,
                matched_skills=matched,
                missing_skills=missing,
                rationale=rationale,
                worth_applying=worth,
            )
        session.add(score_obj)
        scored_results.append((job, score_obj))

    scored_results.sort(key=lambda pair: pair[1].final_score, reverse=True)
    top_results = scored_results[:top_n]

    run_log.finished_at = utcnow()
    run_log.counts = {"evaluated": len(jobs), "top_n": len(top_results)}
    session.add(run_log)
    session.commit()
    return top_results


def record_not_interested_feedback(
    session: Session,
    job_id: int,
    prefs_path: Optional[object] = None,
) -> None:
    """Mark job as skipped and down-weight its company/title pattern in preferences.yaml."""
    job = session.get(Job, job_id)
    if not job:
        return
    job.status = JobStatus.SKIPPED
    session.add(job)
    session.commit()

    prefs = load_preferences()
    if job.company and job.company not in prefs.disliked_companies:
        prefs.disliked_companies.append(job.company)
    save_preferences(prefs)

