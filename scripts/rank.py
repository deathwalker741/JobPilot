"""CLI script to score and rank all ingested jobs to the Top 50."""

from __future__ import annotations

from app.config import settings
from app.db import get_session, init_db
from app.pipeline.rank import rank_jobs_to_top_50


def main() -> None:
    settings.ensure_dirs()
    init_db()
    with get_session() as session:
        top_50 = rank_jobs_to_top_50(session, use_llm=False, top_n=50)
        print(f"Ranked Top {len(top_50)} jobs:")
        for idx, (job, score) in enumerate(top_50[:10], start=1):
            print(f"  {idx:2d}. [{score.final_score:5.1f}] {job.title} @ {job.company} ({job.location})")


if __name__ == "__main__":
    main()

