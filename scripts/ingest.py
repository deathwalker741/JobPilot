"""CLI script to ingest and deduplicate job postings from all enabled sources."""

from __future__ import annotations

from app.config import settings
from app.db import get_session, init_db
from app.pipeline.ingest import run_all_enabled_sources


def main() -> None:
    settings.ensure_dirs()
    init_db()
    with get_session() as session:
        counts = run_all_enabled_sources(session)
        print(f"Ingest complete: {counts}")


if __name__ == "__main__":
    main()

