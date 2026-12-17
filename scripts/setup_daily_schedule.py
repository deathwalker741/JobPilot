"""Register a Windows Scheduled Task (`JobPilot_Daily_AutoApply`) so the Zero-AI
LinkedIn + ATS scrape, exact-format resume tailoring, and direct application pipeline
runs automatically every day on your always-on laptop.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PYTHON_EXE = ROOT_DIR / ".venv" / "Scripts" / "python.exe"
BATCH_FILE = ROOT_DIR / "scripts" / "run_daily_autonomous.bat"


def create_daily_batch_runner() -> Path:
    """Create the `.bat` script invoked by Windows Task Scheduler every day."""
    content = (
        f'@echo off\r\n'
        f'cd /d "{ROOT_DIR}"\r\n'
        f'"{PYTHON_EXE}" scripts\\linkedin_run.py --max-posts 100 --max-jobs 200 --headless\r\n'
    )
    BATCH_FILE.write_text(content, encoding="utf-8")
    return BATCH_FILE


def register_windows_scheduled_tasks() -> None:
    bat_path = create_daily_batch_runner()
    for task_name, start_time in [
        ("JobPilot_Morning_AutoApply", "09:30"),
        ("JobPilot_Evening_AutoApply", "18:30"),
    ]:
        cmd = [
            "schtasks",
            "/Create",
            "/F",
            "/SC",
            "DAILY",
            "/TN",
            task_name,
            "/TR",
            f'"{bat_path}"',
            "/ST",
            start_time,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            print(f"Registered Windows Scheduled Task '{task_name}' at {start_time} daily.")
        else:
            print(f"Note for '{task_name}': {res.stderr.strip() or res.stdout.strip()}")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass
    register_windows_scheduled_tasks()

