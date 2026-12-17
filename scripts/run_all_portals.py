"""Unified End-to-End JobPilot Orchestrator across all career portals & job boards."""

from __future__ import annotations

import argparse
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import List

ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "data" / "jobpilot.db"
PYTHON_EXE = sys.executable


def _run_step(label: str, cmd: List[str]) -> int:
    print(f"\n[Orchestrator] === {label} ===", flush=True)
    env = {**os.environ, "PYTHONPATH": str(ROOT_DIR)}
    proc = subprocess.run(cmd, cwd=str(ROOT_DIR), env=env)
    print(f"[Orchestrator] {label} exited with code {proc.returncode}", flush=True)
    return proc.returncode


def _load_unapplied_ids(id_file: Path, limit: int) -> List[str]:
    if not id_file.exists():
        return []
    raw_ids = [x.strip() for x in id_file.read_text(encoding="utf-8").split() if x.strip().isdigit()]
    if not raw_ids:
        return []
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    placeholders = ",".join("?" for _ in raw_ids)
    applied = {
        str(r[0])
        for r in conn.execute(
            f"SELECT job_id FROM applications WHERE job_id IN ({placeholders}) AND status = 'APPLIED'",
            raw_ids,
        ).fetchall()
    }
    conn.close()
    pending = [i for i in raw_ids if i not in applied]
    return pending[:limit]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run JobPilot automation across selected portals.")
    parser.add_argument(
        "--channels",
        default="direct_portals,ats_boards,amazon,iimjobs",
        help="Comma-separated channels: direct_portals,ats_boards,amazon,iimjobs,wellfound,naukri,linkedin",
    )
    parser.add_argument("--max-jobs", type=int, default=50)
    parser.add_argument("--use-ai", action="store_true")
    parser.add_argument("--scrape-first", action="store_true", help="Refresh/scrape fresh postings before applying")
    args = parser.parse_args()

    channels = [c.strip().lower() for c in args.channels.split(",") if c.strip()]
    os.environ["JOBPILOT_AI_ENABLED"] = "1" if args.use_ai else "0"
    print(f"[Orchestrator] Starting channels={channels} | max_jobs={args.max_jobs} | ai={args.use_ai} | scrape_first={args.scrape_first}", flush=True)

    # 1. Direct Career Portals (non-Amazon)
    if "direct_portals" in channels:
        ids = _load_unapplied_ids(ROOT_DIR / "data" / "master" / "non_amazon_portal_ids.txt", args.max_jobs)
        if args.scrape_first or len(ids) < 5:
            _run_step("Scrape Direct Career Portals", [PYTHON_EXE, "-u", "scripts/scrape_direct_portals.py"])
            ids = _load_unapplied_ids(ROOT_DIR / "data" / "master" / "non_amazon_portal_ids.txt", args.max_jobs)
        if ids:
            _run_step(f"Apply Direct Career Portals ({len(ids)} jobs)", [PYTHON_EXE, "-u", "scripts/autonomous_job_pilot.py", *ids])
        else:
            print("[Orchestrator] Direct Career Portals: 0 pending unapplied IDs.", flush=True)

    # 2. ATS Boards (Greenhouse / Lever / Ashby)
    if "ats_boards" in channels:
        ids = _load_unapplied_ids(ROOT_DIR / "data" / "master" / "eligible_ats_job_ids.txt", args.max_jobs)
        if args.scrape_first or len(ids) < 5:
            _run_step("Ingest Target ATS Boards", [PYTHON_EXE, "-u", "scripts/ingest_target_portals.py"])
            _run_step("Filter Geo-Eligible ATS Jobs", [PYTHON_EXE, "-u", "scripts/filter_geo_jobs.py"])
            ids = _load_unapplied_ids(ROOT_DIR / "data" / "master" / "eligible_ats_job_ids.txt", args.max_jobs)
        if ids:
            _run_step(f"Apply ATS Boards ({len(ids)} jobs)", [PYTHON_EXE, "-u", "scripts/autonomous_job_pilot.py", *ids])
        else:
            print("[Orchestrator] ATS Boards: 0 pending unapplied IDs.", flush=True)

    # 3. Amazon Jobs
    if "amazon" in channels:
        ids = _load_unapplied_ids(ROOT_DIR / "data" / "master" / "amazon_portal_ids.txt", args.max_jobs)
        if ids:
            _run_step(f"Apply Amazon Jobs ({len(ids)} jobs)", [PYTHON_EXE, "-u", "scripts/autonomous_job_pilot.py", *ids])
        else:
            print("[Orchestrator] Amazon Jobs: 0 pending unapplied IDs.", flush=True)

    # 4. IIMJobs
    if "iimjobs" in channels:
        ids = _load_unapplied_ids(ROOT_DIR / "data" / "master" / "iimjobs_ids.txt", args.max_jobs)
        if args.scrape_first or len(ids) < 5:
            _run_step("Scrape IIMJobs", [PYTHON_EXE, "-u", "scripts/scrape_iimjobs.py"])
            ids = _load_unapplied_ids(ROOT_DIR / "data" / "master" / "iimjobs_ids.txt", args.max_jobs)
        if ids:
            _run_step(f"Apply IIMJobs ({len(ids)} jobs)", [PYTHON_EXE, "-u", "scripts/autonomous_job_pilot.py", *ids])
        else:
            print("[Orchestrator] IIMJobs: 0 pending unapplied IDs.", flush=True)

    # 5. Wellfound
    if "wellfound" in channels:
        wf_scraper = ROOT_DIR / "scripts" / "scrape_wellfound.py"
        ids = _load_unapplied_ids(ROOT_DIR / "data" / "master" / "wellfound_ids.txt", args.max_jobs)
        if (args.scrape_first or len(ids) < 5) and wf_scraper.exists():
            _run_step("Scrape Wellfound", [PYTHON_EXE, "-u", str(wf_scraper)])
            ids = _load_unapplied_ids(ROOT_DIR / "data" / "master" / "wellfound_ids.txt", args.max_jobs)
        if ids:
            _run_step(f"Apply Wellfound ({len(ids)} jobs)", [PYTHON_EXE, "-u", "scripts/autonomous_job_pilot.py", *ids])
        else:
            print("[Orchestrator] Wellfound: 0 pending unapplied IDs.", flush=True)

    # 5B. Remote Jobs (Himalayas, Remotive, RemoteOK, WWR, Jobicy)
    if "remote_jobs" in channels:
        rj_scraper = ROOT_DIR / "scripts" / "scrape_remote_jobs.py"
        ids = _load_unapplied_ids(ROOT_DIR / "data" / "master" / "remote_job_ids.txt", args.max_jobs)
        if (args.scrape_first or len(ids) < 5) and rj_scraper.exists():
            _run_step("Scrape Remote Jobs", [PYTHON_EXE, "-u", str(rj_scraper)])
            ids = _load_unapplied_ids(ROOT_DIR / "data" / "master" / "remote_job_ids.txt", args.max_jobs)
        if ids:
            _run_step(f"Apply Remote Jobs ({len(ids)} jobs)", [PYTHON_EXE, "-u", "scripts/autonomous_job_pilot.py", *ids])
        else:
            print("[Orchestrator] Remote Jobs: 0 pending unapplied IDs.", flush=True)

    # 6. Naukri
    if "naukri" in channels:
        cmd = [PYTHON_EXE, "-u", "scripts/naukri_run.py", "--headless", "--max-jobs", str(args.max_jobs), "--target-total", str(args.max_jobs)]
        if args.use_ai:
            cmd.append("--use-ai")
        _run_step("Apply Naukri.com", cmd)

    # 7. LinkedIn
    if "linkedin" in channels:
        cmd = [PYTHON_EXE, "-u", "scripts/linkedin_run.py", "--headless", "--max-jobs", str(args.max_jobs), "--target-total", str(args.max_jobs)]
        if args.use_ai:
            cmd.append("--use-ai")
        _run_step("Apply LinkedIn + Mail Outreach", cmd)

    print("\n[Orchestrator] All selected channels completed.", flush=True)


if __name__ == "__main__":
    main()

