"""Gemini-powered error diagnosis and automated recovery decision maker.

Normal job tailoring and portal execution stay in Zero-AI mode to conserve tokens,
while any runtime error, watchdog timeout, or unexpected exception invokes Gemini
to diagnose the root cause and choose the best recovery action.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from app.llm.client import call_gemini

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DECISIONS_LOG = ROOT_DIR / "data" / "gemini_error_decisions.jsonl"
BATCH_REPORTS_LOG = ROOT_DIR / "data" / "batch_error_reports.jsonl"

VALID_ACTIONS = {
    "retry_step",
    "restart_chrome_cdp",
    "pause_linkedin_24h",
    "sleep_and_retry",
    "skip_and_continue",
}

SYSTEM_PROMPT = (
    "You are the autonomous reliability engineer for JobPilot, a 24/7 Playwright/Chrome CDP "
    "job application runner. When an error occurs, diagnose the root cause concisely and "
    "decide the safest recovery action. Respond ONLY with valid JSON containing keys: "
    "'action' (one of: retry_step, restart_chrome_cdp, pause_linkedin_24h, sleep_and_retry, skip_and_continue), "
    "'sleep_seconds' (integer 0-300), 'reason' (short 1-sentence diagnosis), and "
    "'fix_hint' (optional short engineering note)."
)


def _extract_json(raw: str) -> Dict[str, Any]:
    txt = raw.strip()
    try:
        return json.loads(txt)
    except Exception:
        m = re.search(r"\{.*\}", txt, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
    return {}


def diagnose_and_decide_recovery(
    context_name: str,
    error_text: str,
    recent_logs: str = "",
    url: str = "",
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Ask Gemini to diagnose an error and return a structured recovery decision."""
    prompt = (
        f"Context: {context_name}\n"
        f"URL: {url or 'N/A'}\n"
        f"Error: {error_text[:1500]}\n"
        f"Extra: {json.dumps(extra or {}, ensure_ascii=False)[:500]}\n"
        f"Recent Logs (tail):\n{recent_logs[-2000:]}\n\n"
        "Decide the best recovery action right now."
    )

    decision: Dict[str, Any] = {
        "action": "skip_and_continue",
        "sleep_seconds": 5,
        "reason": "Fallback decision (Gemini unavailable or invalid JSON).",
        "fix_hint": "",
        "gemini_used": False,
    }

    try:
        raw = call_gemini(prompt=prompt, system_prompt=SYSTEM_PROMPT, json_mode=True, timeout=20.0)
        parsed = _extract_json(raw)
        action = str(parsed.get("action", "")).strip()
        if action in VALID_ACTIONS:
            decision["action"] = action
            decision["sleep_seconds"] = max(0, min(int(parsed.get("sleep_seconds", 10) or 10), 300))
            decision["reason"] = str(parsed.get("reason", ""))[:400] or "Diagnosed by Gemini."
            decision["fix_hint"] = str(parsed.get("fix_hint", ""))[:400]
            decision["gemini_used"] = True
    except Exception as exc:
        decision["reason"] = f"Gemini call failed ({exc}); using safe skip_and_continue fallback."

    record = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "context": context_name,
        "url": url,
        "error": error_text[:500],
        **decision,
    }
    try:
        DECISIONS_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(DECISIONS_LOG, "a", encoding="utf-8", errors="replace") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass

    return decision


def analyze_cycle_batch_results(
    cycle_num: int,
    cycle_log_lines: list[str],
    applied_delta: int,
) -> Dict[str, Any]:
    """Analyze every completed 24/7 cycle for failed applications, Gmail send errors,
    and platform errors, then ask Gemini to identify root causes and fixes.
    """
    from collections import Counter

    result_counts: Counter[str] = Counter()
    pending_by_plat: Counter[str] = Counter()
    submitted_false: Counter[str] = Counter()
    watchdogs: Counter[str] = Counter()
    gmail_errors: list[str] = []
    other_errors: list[str] = []

    cur_plat = "UNKNOWN"
    for ln in cycle_log_lines:
        m_p = re.search(r"Detected Platform:\s*([A-Z0-9_]+)", ln)
        if m_p:
            cur_plat = m_p.group(1)
        m_r = re.search(r"Result for Job \d+:\s*(.+)", ln)
        if m_r:
            st = m_r.group(1).strip()
            result_counts[st] += 1
            if st == "submitted_pending_verification":
                pending_by_plat[cur_plat] += 1
        if "Submitted: False" in ln:
            if "Emailed" in ln:
                submitted_false["gmail_email"] += 1
                gmail_errors.append(ln.strip()[:160])
            elif "Form Autofilled" in ln:
                submitted_false["linkedin_form"] += 1
            elif "LinkedIn Apply" in ln:
                submitted_false["linkedin_easy_apply"] += 1
            elif "Naukri" in ln:
                submitted_false["naukri"] += 1
        if "WATCHDOG TIMEOUT" in ln:
            m_w = re.search(r"on '([^']+)'", ln)
            watchdogs[m_w.group(1) if m_w else "unknown"] += 1
        if any(k in ln for k in ("Error processing job", "IntegrityError", "Traceback", "unable to send")):
            if "gmail" in ln.lower() or "IntegrityError" in ln or "unable to send" in ln.lower():
                gmail_errors.append(ln.strip()[:160])
            else:
                other_errors.append(ln.strip()[:160])

    metrics = {
        "cycle": cycle_num,
        "applied_delta": applied_delta,
        "result_counts": dict(result_counts.most_common(12)),
        "pending_by_platform": dict(pending_by_plat.most_common(10)),
        "submitted_false": dict(submitted_false),
        "watchdog_timeouts": dict(watchdogs),
        "gmail_errors_sample": gmail_errors[-6:],
        "other_errors_sample": other_errors[-6:],
    }

    analysis: Dict[str, Any] = {
        "summary": "No major failures detected." if not (submitted_false or watchdogs or gmail_errors or other_errors) else "Failures logged.",
        "top_root_causes": [],
        "recommended_fixes": [],
        "immediate_action": "none",
        "gemini_used": False,
    }

    has_issues = bool(
        submitted_false
        or watchdogs
        or gmail_errors
        or other_errors
        or result_counts.get("submitted_pending_verification", 0) >= 5
        or result_counts.get("career_portal_prepared", 0) >= 10
    )

    if has_issues:
        batch_prompt = (
            "Analyze this completed JobPilot automation batch summary and diagnose failed applications, "
            "Gmail send errors, and platform errors. Respond ONLY with JSON keys: "
            "'summary' (1-2 sentences), 'top_root_causes' (list of up to 3 short strings), "
            "'recommended_fixes' (list of up to 3 concrete engineering fixes), and "
            "'immediate_action' (one of: none, restart_chrome_cdp, pause_linkedin_24h).\n\n"
            f"Batch Metrics:\n{json.dumps(metrics, indent=2, ensure_ascii=False)}"
        )
        try:
            raw = call_gemini(prompt=batch_prompt, system_prompt=SYSTEM_PROMPT, json_mode=True, timeout=25.0)
            parsed = _extract_json(raw)
            if parsed:
                analysis["summary"] = str(parsed.get("summary", analysis["summary"]))[:400]
                analysis["top_root_causes"] = [str(x)[:200] for x in (parsed.get("top_root_causes") or [])][:3]
                analysis["recommended_fixes"] = [str(x)[:200] for x in (parsed.get("recommended_fixes") or [])][:3]
                act = str(parsed.get("immediate_action", "none")).strip()
                analysis["immediate_action"] = act if act in ("none", "restart_chrome_cdp", "pause_linkedin_24h") else "none"
                analysis["gemini_used"] = True
        except Exception as exc:
            analysis["summary"] = f"Post-batch Gemini analysis failed ({exc}); raw metrics recorded."

    report = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        **metrics,
        "analysis": analysis,
    }
    try:
        BATCH_REPORTS_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(BATCH_REPORTS_LOG, "a", encoding="utf-8", errors="replace") as f:
            f.write(json.dumps(report, ensure_ascii=False) + "\n")
    except Exception:
        pass

    return report


