"""Background Process Manager for LinkedIn + Mail Automation."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import settings


class AutomationRunnerManager:
    def __init__(self) -> None:
        self.process: Optional[subprocess.Popen] = None
        self.lock = threading.Lock()
        self.log_file = settings.data_dir / "automation_live.log"
        self._last_cmd: List[str] = []
        self._last_params: Dict[str, Any] = {
            "ai_mode": "without_ai",
            "supervision": True,
            "direct_portals": True,
            "ats_boards": True,
            "amazon_jobs": False,
            "iimjobs": True,
            "wellfound": False,
            "naukri_apply": False,
            "easy_apply": False,
            "home_posts": False,
            "mail_outreach": False,
            "similar_jobs": False,
            "scrape_first": False,
            "max_jobs": 50,
        }

    def is_running(self) -> bool:
        with self.lock:
            if self.process is None:
                return False
            poll = self.process.poll()
            if poll is None:
                return True
            self.process = None
            return False

    def start(
        self,
        ai_mode: str = "without_ai",
        supervision: bool = True,
        direct_portals: bool = True,
        ats_boards: bool = True,
        amazon_jobs: bool = False,
        iimjobs: bool = True,
        wellfound: bool = False,
        remote_jobs: bool = False,
        easy_apply: bool = False,
        home_posts: bool = False,
        mail_outreach: bool = False,
        similar_jobs: bool = False,
        naukri_apply: bool = False,
        scrape_first: bool = True,
        max_jobs: int = 50,
    ) -> bool:
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                return False  # Already running

            self._last_params = {
                "ai_mode": ai_mode,
                "supervision": supervision,
                "direct_portals": direct_portals,
                "ats_boards": ats_boards,
                "amazon_jobs": amazon_jobs,
                "iimjobs": iimjobs,
                "wellfound": wellfound,
                "remote_jobs": remote_jobs,
                "easy_apply": easy_apply,
                "home_posts": home_posts,
                "mail_outreach": mail_outreach,
                "similar_jobs": similar_jobs,
                "naukri_apply": naukri_apply,
                "scrape_first": scrape_first,
                "max_jobs": max_jobs,
            }

            settings.set_ai_enabled(ai_mode == "with_ai")

            root_dir = Path(__file__).resolve().parent.parent.parent
            venv_python = Path(sys.prefix) / "Scripts" / "python.exe"
            python_exe = str(venv_python) if venv_python.exists() else sys.executable

            has_portal_channels = any([direct_portals, ats_boards, amazon_jobs, iimjobs, wellfound, remote_jobs])
            has_linkedin = any([easy_apply, home_posts, mail_outreach])

            if has_portal_channels:
                selected = []
                if direct_portals:
                    selected.append("direct_portals")
                if ats_boards:
                    selected.append("ats_boards")
                if amazon_jobs:
                    selected.append("amazon")
                if iimjobs:
                    selected.append("iimjobs")
                if wellfound:
                    selected.append("wellfound")
                if remote_jobs:
                    selected.append("remote_jobs")
                if naukri_apply:
                    selected.append("naukri")
                if has_linkedin:
                    selected.append("linkedin")

                script_path = root_dir / "scripts" / "run_all_portals.py"
                cmd = [
                    python_exe,
                    "-u",
                    str(script_path),
                    "--channels",
                    ",".join(selected),
                    "--max-jobs",
                    str(max_jobs),
                ]
                if ai_mode == "with_ai":
                    cmd.append("--use-ai")
                if scrape_first:
                    cmd.append("--scrape-first")
                platform_title = f"Multi-Portal Orchestrator ({', '.join(selected)})"
            elif naukri_apply and not has_linkedin:
                script_path = root_dir / "scripts" / "naukri_run.py"
                cmd = [
                    python_exe,
                    str(script_path),
                    "--headless",
                    "--max-jobs",
                    str(max_jobs),
                    "--target-total",
                    str(max_jobs),
                ]
                if ai_mode == "with_ai":
                    cmd.append("--use-ai")
                if not similar_jobs:
                    cmd.append("--no-similar-jobs")
                platform_title = "Naukri.com (1-Click & Recruiter Chatbot Solver)"
            else:
                script_path = root_dir / "scripts" / "linkedin_run.py"
                cmd = [
                    python_exe,
                    str(script_path),
                    "--headless",
                    "--max-jobs",
                    str(max_jobs),
                    "--max-posts",
                    str(max(max_jobs * 2, 80)),
                    "--target-total",
                    str(max_jobs),
                ]
                if ai_mode == "with_ai":
                    cmd.append("--use-ai")
                if not easy_apply:
                    cmd.append("--no-easy-apply")
                if not home_posts:
                    cmd.append("--no-home-posts")
                if not mail_outreach:
                    cmd.append("--no-mail-outreach")
                if not similar_jobs:
                    cmd.append("--no-similar-jobs")
                if not supervision:
                    cmd.append("--no-supervision")
                platform_title = "LinkedIn + Mail Outreach"

            self._last_cmd = cmd
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            mode_str = "AI-Powered (Gemini Flash-Lite)" if ai_mode == "with_ai" else "Non-AI Rule Engine (0 AI Credits)"
            init_header = (
                f"[JobPilot] Launching {platform_title}...\n"
                f"[JobPilot] Mode: {mode_str} | Target: {max_jobs} applications/channel | Floor: >= 20 LPA\n"
                f"[JobPilot] Supervision & Safety Filter: {'ACTIVE' if supervision else 'OFF'}\n"
                f"[JobPilot] Spawning background worker process...\n"
            )
            self.log_file.write_text(init_header, encoding="utf-8")
            log_fp = open(self.log_file, "a", encoding="utf-8", buffering=1)

            # Environment with unbuffered UTF-8 python output
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            env["PYTHONPATH"] = str(root_dir)

            self.process = subprocess.Popen(
                cmd,
                stdout=log_fp,
                stderr=subprocess.STDOUT,
                cwd=str(root_dir),
                env=env,
            )
            return True

    def stop(self) -> bool:
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                try:
                    self.process.terminate()
                    self.process.wait(timeout=3)
                except Exception:
                    try:
                        self.process.kill()
                    except Exception:
                        pass
                try:
                    with open(self.log_file, "a", encoding="utf-8") as f:
                        f.write("\n[JobPilot] Automation stopped by user.\n")
                except Exception:
                    pass
                self.process = None
                return True
            self.process = None
            return False

    def get_recent_logs(self, max_lines: int = 15) -> List[str]:
        if not self.log_file.exists():
            return []
        try:
            content = self.log_file.read_text(encoding="utf-8", errors="ignore")
            lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
            return lines[-max_lines:]
        except Exception:
            return []

    def get_params(self) -> Dict[str, Any]:
        return dict(self._last_params)


automation_runner = AutomationRunnerManager()

