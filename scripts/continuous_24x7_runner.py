"""24/7 Continuous Supervised Job Application Runner (Day & Night).

Priority Order:
  1. LinkedIn Homepage Feed scrolling + Feed Mail Outreach + Feed Form Filling + LinkedIn Easy Apply
  2. Naukri.com Applies
  3. IIMJobs Applies
  4. Company Career Sites / ATS Boards (Greenhouse, Lever, Ashby, Direct Portals) — respecting your excluded companies list
  5. Remote & International Visa-Sponsoring Jobs + Wellfound

Strict Rules:
  - Never comment on any LinkedIn or social post.
  - Never apply to companies listed in your `companies_to_avoid` / `preferences.yaml`.
  - Per-step watchdog timeouts prevent any single hung page from stalling the loop.
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.llm.error_recovery import analyze_cycle_batch_results, diagnose_and_decide_recovery

PYTHON_EXE = sys.executable
DB_PATH = ROOT_DIR / "data" / "jobpilot.db"
LOG_PATH = ROOT_DIR / "data" / "automation_live.log"
CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
CHROME_USER_DATA = str(Path.home() / "JobPilotChrome")

MAX_LOG_BYTES = 5 * 1024 * 1024
CYCLE_SLEEP_SECONDS = 900  # 15 minutes between full cycles
LINKEDIN_COOLDOWN_SECONDS = 18000  # 5 hours between LinkedIn runs (max 3-4/day)
LINKEDIN_RESTRICTION_PAUSE_SECONDS = 86400  # 24 hours auto-pause if LinkedIn warns/restricts
LINKEDIN_STATE_PATH = ROOT_DIR / "data" / "linkedin_cooldown.json"
IIMJOBS_COOLDOWN_SECONDS = 7200  # 2 hours auto-pause if IIMJobs hits human-verification gate
IIMJOBS_STATE_PATH = ROOT_DIR / "data" / "iimjobs_cooldown.json"

# Ensure local Chrome CDP (127.0.0.1:9222) is never routed through HTTP_PROXY
for _np_key in ("NO_PROXY", "no_proxy"):
    _cur_np = os.environ.get(_np_key, "")
    _parts = [p.strip() for p in _cur_np.split(",") if p.strip()]
    for _host in ("127.0.0.1", "localhost"):
        if _host not in _parts:
            _parts.append(_host)
    os.environ[_np_key] = ",".join(_parts)


def ensure_chrome_cdp() -> None:
    """Verify Chrome CDP on 127.0.0.1:9222 is reachable; relaunch JobPilotChrome if down."""
    for _ in range(2):
        try:
            with urllib.request.urlopen("http://127.0.0.1:9222/json/version", timeout=3) as resp:
                if resp.status == 200:
                    return
        except Exception:
            pass
        _log("Chrome CDP 127.0.0.1:9222 unreachable — launching JobPilotChrome with --remote-debugging-port=9222...")
        try:
            subprocess.Popen(
                [
                    CHROME_EXE,
                    "--remote-debugging-port=9222",
                    "--remote-allow-origins=*",
                    f"--user-data-dir={CHROME_USER_DATA}",
                    "--no-first-run",
                    "--no-default-browser-check",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(5)
        except Exception as exc:
            _log(f"Failed to launch Chrome CDP: {exc}")
            break


def _log(msg: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] [24x7] {msg}"
    print(line, flush=True)
    try:
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > MAX_LOG_BYTES:
            backup = LOG_PATH.with_suffix(".log.bak")
            if backup.exists():
                backup.unlink()
            LOG_PATH.rename(backup)
        with open(LOG_PATH, "a", encoding="utf-8", errors="replace") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _iimjobs_cooldown_remaining() -> int:
    if not IIMJOBS_STATE_PATH.exists():
        return 0
    try:
        state = json.loads(IIMJOBS_STATE_PATH.read_text(encoding="utf-8"))
        blocked_until = float(state.get("blocked_until_ts", 0.0) or 0.0)
        now = time.time()
        return int(blocked_until - now) if blocked_until > now else 0
    except Exception:
        return 0


def _record_iimjobs_pause() -> None:
    now = time.time()
    state = {
        "blocked_until_ts": now + IIMJOBS_COOLDOWN_SECONDS,
        "blocked_reason": "IIMJobs human verification / rate-limit gate",
        "recorded_iso": datetime.now().isoformat(timespec="seconds"),
    }
    try:
        IIMJOBS_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        IIMJOBS_STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except Exception:
        pass


def _linkedin_cooldown_remaining() -> tuple[int, str]:
    """Return (remaining_seconds, reason) before LinkedIn is allowed to run again."""
    if not LINKEDIN_STATE_PATH.exists():
        return 0, ""
    try:
        state = json.loads(LINKEDIN_STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return 0, ""
    now = time.time()
    blocked_until = float(state.get("blocked_until_ts", 0.0) or 0.0)
    if blocked_until > now:
        return int(blocked_until - now), "restriction circuit-breaker"
    last_run = float(state.get("last_run_ts", 0.0) or 0.0)
    elapsed = now - last_run
    if last_run > 0 and elapsed < LINKEDIN_COOLDOWN_SECONDS:
        return int(LINKEDIN_COOLDOWN_SECONDS - elapsed), "5h LinkedIn cooldown"
    return 0, ""


def _record_linkedin_run(restricted: bool = False) -> None:
    now = time.time()
    state = {"last_run_ts": now, "last_run_iso": datetime.now().isoformat(timespec="seconds")}
    if restricted:
        state["blocked_until_ts"] = now + LINKEDIN_RESTRICTION_PAUSE_SECONDS
        state["blocked_reason"] = "LinkedIn restriction/verification detected"
    try:
        LINKEDIN_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        LINKEDIN_STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except Exception:
        pass


def _iimjobs_cooldown_remaining() -> int:
    if not IIMJOBS_STATE_PATH.exists():
        return 0
    try:
        state = json.loads(IIMJOBS_STATE_PATH.read_text(encoding="utf-8"))
        blocked_until = float(state.get("blocked_until_ts", 0.0) or 0.0)
        now = time.time()
        return int(blocked_until - now) if blocked_until > now else 0
    except Exception:
        return 0


def _record_iimjobs_pause() -> None:
    now = time.time()
    state = {
        "blocked_until_ts": now + IIMJOBS_COOLDOWN_SECONDS,
        "blocked_reason": "IIMJobs human verification / rate-limit gate",
        "recorded_iso": datetime.now().isoformat(timespec="seconds"),
    }
    try:
        IIMJOBS_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        IIMJOBS_STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except Exception:
        pass


def _run_step(name: str, cmd: List[str], timeout_sec: int = 1800) -> int:
    _log(f"=== START: {name} ===")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT_DIR)
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("JOBPILOT_AI_ENABLED", "0")
    env["NO_PROXY"] = os.environ.get("NO_PROXY", "127.0.0.1,localhost")
    env["no_proxy"] = os.environ.get("no_proxy", "127.0.0.1,localhost")

    proc = subprocess.Popen(
        cmd,
        cwd=str(ROOT_DIR),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    start_t = time.monotonic()
    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.rstrip("\r\n")
            print(line, flush=True)
            try:
                with open(LOG_PATH, "a", encoding="utf-8", errors="replace") as f:
                    f.write(line + "\n")
            except Exception:
                pass
            if time.monotonic() - start_t > timeout_sec:
                _log(f"WATCHDOG TIMEOUT ({timeout_sec}s) on '{name}' — terminating subprocess cleanly.")
                proc.kill()
                break
        rc = proc.wait(timeout=15)
    except Exception as exc:
        _log(f"Step '{name}' error: {exc}")
        try:
            proc.kill()
        except Exception:
            pass
        rc = -1
    _log(f"=== END: {name} (exit={rc}) ===")
    return rc


def _tail_live_log(lines: int = 30) -> str:
    try:
        if not LOG_PATH.exists():
            return ""
        content = LOG_PATH.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(content[-lines:])
    except Exception:
        return ""


def _run_step_with_gemini(name: str, cmd: List[str], timeout_sec: int = 1800) -> int:
    rc = _run_step(name, cmd, timeout_sec=timeout_sec)
    if rc in (0, 42, 43):
        return rc

    _log(f"[Gemini Error Recovery] Step '{name}' failed with exit={rc}. Consulting Gemini...")
    decision = diagnose_and_decide_recovery(
        context_name=f"24x7_step:{name}",
        error_text=f"Subprocess '{name}' exited with code {rc}",
        recent_logs=_tail_live_log(35),
        extra={"cmd": cmd, "exit_code": rc},
    )
    action = decision.get("action", "skip_and_continue")
    sleep_sec = int(decision.get("sleep_seconds", 10) or 10)
    _log(
        f"[Gemini Decision] action={action} | gemini_used={decision.get('gemini_used')} "
        f"| reason={decision.get('reason')}"
    )
    if decision.get("fix_hint"):
        _log(f"[Gemini Fix Hint] {decision['fix_hint']}")

    if action == "pause_linkedin_24h":
        _record_linkedin_run(restricted=True)
        return rc
    if action == "restart_chrome_cdp":
        ensure_chrome_cdp()
        time.sleep(min(max(sleep_sec, 5), 60))
        return _run_step(f"{name} (Gemini Retry)", cmd, timeout_sec=timeout_sec)
    if action == "retry_step":
        time.sleep(min(max(sleep_sec, 5), 60))
        return _run_step(f"{name} (Gemini Retry)", cmd, timeout_sec=timeout_sec)
    if action == "sleep_and_retry":
        time.sleep(min(max(sleep_sec, 5), 300))
        return _run_step(f"{name} (Gemini Delayed Retry)", cmd, timeout_sec=timeout_sec)
    return rc


def _load_non_amazon_unapplied(path: Path, limit: int) -> List[str]:
    if not path.exists():
        return []
    raw_ids = [int(x) for x in path.read_text(encoding="utf-8", errors="ignore").split() if x.isdigit()]
    if not raw_ids:
        return []
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    cur = conn.cursor()
    cur.execute("SELECT job_id FROM applications WHERE status IN ('APPLIED', 'applied') AND job_id IS NOT NULL")
    applied = {r[0] for r in cur.fetchall()}
    cur.execute("SELECT id FROM jobs WHERE status = 'SKIPPED' OR source = 'career_portal_amazon' OR LOWER(COALESCE(url,'')) LIKE '%amazon.jobs%'")
    excluded = {r[0] for r in cur.fetchall()}
    conn.close()

    out: List[str] = []
    seen = set()
    for jid in raw_ids:
        if jid in seen or jid in applied or jid in excluded:
            continue
        seen.add(jid)
        out.append(str(jid))
        if len(out) >= limit:
            break
    return out


def _applied_count() -> int:
    try:
        conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
        cnt = conn.execute("SELECT COUNT(*) FROM applications WHERE status IN ('APPLIED', 'applied')").fetchone()[0]
        conn.close()
        return int(cnt)
    except Exception:
        return -1


def run_cycle(cycle_num: int) -> None:
    ensure_chrome_cdp()
    start_applied = _applied_count()
    log_start_offset = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
    _log(f"================ CYCLE {cycle_num} START | Confirmed APPLIED={start_applied} ================")

    # 1. PRIORITY 1: LinkedIn Homepage Feed + Feed Mail Outreach + Feed Form Filling + Very-Relevant Easy Apply
    # Enforce 5-hour cooldown (max 3-4 runs/day) to prevent LinkedIn job-access restrictions.
    li_wait, li_reason = _linkedin_cooldown_remaining()
    if li_wait > 0:
        hrs, rem = divmod(li_wait, 3600)
        mins = rem // 60
        _log(f"Skipping LinkedIn ({li_reason}: {hrs}h {mins}m remaining) — continuing with other portals.")
    else:
        _record_linkedin_run(restricted=False)
        li_rc = _run_step_with_gemini(
            "1. LinkedIn Feed Mail (Max) + Relevant Easy Apply (Capped)",
            [
                PYTHON_EXE,
                "-u",
                "scripts/linkedin_run.py",
                "--headless",
                "--max-posts",
                "150",
                "--feed-passes",
                "40",
                "--max-jobs",
                "10",
                "--min-easy-apply-score",
                "70",
                "--target-total",
                "150",
            ],
            timeout_sec=1800,
        )
        if li_rc == 42:
            _log("LinkedIn restriction/verification signal detected — activating 24h LinkedIn circuit-breaker.")
            _record_linkedin_run(restricted=True)

    # 2. PRIORITY 2: Naukri Applies
    _run_step_with_gemini(
        "2. Naukri.com Applies",
        [PYTHON_EXE, "-u", "scripts/naukri_run.py", "--headless", "--max-jobs", "100", "--target-total", "100"],
        timeout_sec=1200,
    )

    # 3. PRIORITY 3: IIMJobs (with early-stop + 2h cooldown on human-verification gate)
    iim_wait = _iimjobs_cooldown_remaining()
    if iim_wait > 0:
        hrs, rem = divmod(iim_wait, 3600)
        mins = rem // 60
        _log(f"Skipping IIMJobs (human-verification cooldown: {hrs}h {mins}m remaining) — continuing with other portals.")
    else:
        _run_step_with_gemini("3A. Scrape IIMJobs", [PYTHON_EXE, "-u", "scripts/scrape_iimjobs.py"], timeout_sec=900)
        iim_ids = _load_non_amazon_unapplied(ROOT_DIR / "data" / "master" / "iimjobs_ids.txt", 35)
        if iim_ids:
            iim_rc = _run_step_with_gemini(f"3B. Apply IIMJobs ({len(iim_ids)} jobs)", [PYTHON_EXE, "-u", "scripts/autonomous_job_pilot.py", *iim_ids], timeout_sec=1800)
            if iim_rc == 43:
                _log("IIMJobs human-verification gate hit — activating 2h IIMJobs cooldown.")
                _record_iimjobs_pause()

    # 4. PRIORITY 4: Company Career Sites & ATS Boards (Except Amazon, PwC, CurrentEmployer, EI, Stripe)
    _run_step_with_gemini("4A. Ingest Target ATS Boards", [PYTHON_EXE, "-u", "scripts/ingest_target_portals.py"], timeout_sec=600)
    _run_step_with_gemini("4B. Filter Geo & Visa-Sponsored ATS Jobs", [PYTHON_EXE, "-u", "scripts/filter_geo_jobs.py"], timeout_sec=120)
    ats_ids = _load_non_amazon_unapplied(ROOT_DIR / "data" / "master" / "eligible_ats_job_ids.txt", 80)
    if ats_ids:
        _run_step_with_gemini(f"4C. Apply Target ATS Boards ({len(ats_ids)} jobs)", [PYTHON_EXE, "-u", "scripts/autonomous_job_pilot.py", *ats_ids], timeout_sec=1800)

    _run_step_with_gemini("4D. Scrape Direct Career Portals", [PYTHON_EXE, "-u", "scripts/scrape_direct_portals.py"], timeout_sec=600)
    direct_ids = _load_non_amazon_unapplied(ROOT_DIR / "data" / "master" / "non_amazon_portal_ids.txt", 50)
    if direct_ids:
        _run_step_with_gemini(f"4E. Apply Direct Career Portals ({len(direct_ids)} jobs)", [PYTHON_EXE, "-u", "scripts/autonomous_job_pilot.py", *direct_ids], timeout_sec=1500)

    # 5. PRIORITY 5: Remote & International Visa-Sponsoring Jobs + Wellfound
    _run_step_with_gemini("5A. Scrape Remote & Visa-Sponsoring Jobs", [PYTHON_EXE, "-u", "scripts/scrape_remote_jobs.py"], timeout_sec=300)
    remote_ids = _load_non_amazon_unapplied(ROOT_DIR / "data" / "master" / "remote_job_ids.txt", 60)
    if remote_ids:
        _run_step_with_gemini(f"5B. Apply Remote & Visa-Sponsoring Jobs ({len(remote_ids)} jobs)", [PYTHON_EXE, "-u", "scripts/autonomous_job_pilot.py", *remote_ids], timeout_sec=1500)

    _run_step_with_gemini("5C. Scrape Wellfound", [PYTHON_EXE, "-u", "scripts/scrape_wellfound.py"], timeout_sec=900)
    wf_ids = _load_non_amazon_unapplied(ROOT_DIR / "data" / "master" / "wellfound_ids.txt", 100)
    if wf_ids:
        _run_step_with_gemini(f"5D. Apply Wellfound ({len(wf_ids)} jobs)", [PYTHON_EXE, "-u", "scripts/autonomous_job_pilot.py", *wf_ids], timeout_sec=1800)

    end_applied = _applied_count()
    applied_delta = (end_applied - start_applied) if (end_applied >= 0 and start_applied >= 0) else 0
    _log(f"================ CYCLE {cycle_num} COMPLETE | Confirmed APPLIED={end_applied} (+{applied_delta}) ================")

    # Automatic Post-Batch Error & Failure Analysis (Gemini-powered)
    try:
        cycle_lines: List[str] = []
        if LOG_PATH.exists():
            with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as lf:
                if log_start_offset <= LOG_PATH.stat().st_size:
                    lf.seek(log_start_offset)
                cycle_lines = lf.read().splitlines()
        report = analyze_cycle_batch_results(cycle_num, cycle_lines, applied_delta)
        an = report.get("analysis", {})
        _log(f"[Post-Batch Analysis] gemini={an.get('gemini_used')} | summary={an.get('summary')}")
        if an.get("top_root_causes"):
            _log(f"[Post-Batch Root Causes] {' | '.join(an['top_root_causes'])}")
        if an.get("recommended_fixes"):
            _log(f"[Post-Batch Fixes] {' | '.join(an['recommended_fixes'])}")
        if an.get("immediate_action") == "restart_chrome_cdp":
            ensure_chrome_cdp()
        elif an.get("immediate_action") == "pause_linkedin_24h":
            _record_linkedin_run(restricted=True)
    except Exception as batch_exc:
        _log(f"[Post-Batch Analysis Error] {batch_exc}")


if __name__ == "__main__":
    cycle = 1
    while True:
        try:
            run_cycle(cycle)
        except Exception as top_exc:
            _log(f"Cycle {cycle} recovered from error: {top_exc}")
            decision = diagnose_and_decide_recovery(
                context_name=f"24x7_cycle_{cycle}",
                error_text=str(top_exc),
                recent_logs=_tail_live_log(35),
            )
            _log(f"[Gemini Cycle Decision] action={decision.get('action')} | reason={decision.get('reason')}")
            if decision.get("action") == "restart_chrome_cdp":
                ensure_chrome_cdp()
        cycle += 1
        _log(f"Sleeping {CYCLE_SLEEP_SECONDS // 60} minutes before next cycle...")
        time.sleep(CYCLE_SLEEP_SECONDS)

