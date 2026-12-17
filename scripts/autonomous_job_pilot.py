import sys
try:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
except Exception:
    pass
import asyncio
import os
os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost")
os.environ.setdefault("no_proxy", "127.0.0.1,localhost")
import re
import json
import base64
import glob
import sqlite3
import yaml
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple, List
from playwright.async_api import async_playwright, Page, BrowserContext
import httpx

from app.models import Job, Resume
from app.db import get_session
from app.resume.tailor import tailor_resume_and_cover_note
from app.config import settings
from app.pipeline.supervisor import is_excluded_company

PORTALS_DIR = "data/master/portals"
DB_PATH = "data/jobpilot.db"

def _build_candidate_dict() -> Dict[str, Any]:
    """Build the runtime CANDIDATE dict dynamically from `data/master/profile.yaml`,
    `data/master/answers_bank.yaml`, and `.env` (no hardcoded personal details).
    """
    from app.resume.profile import load_answers_bank, load_profile
    prof = load_profile()
    bank = load_answers_bank()
    comp = bank.get("compensation", {})
    np_b = bank.get("notice_period", {})
    loc = bank.get("locations", {})
    exp = bank.get("experience_years", {})
    edu = bank.get("education", {})
    wa = bank.get("work_authorization", {})

    parts = (prof.contact.name or "").strip().split()
    first = parts[0] if parts else ""
    last = " ".join(parts[1:]) if len(parts) > 1 else ""
    cur_comp = prof.experience[0].company if prof.experience else ""
    cur_title = prof.experience[0].title if prof.experience else ""
    phone_raw = (prof.contact.phone or "").strip()
    phone_digits = re.sub(r"\D", "", phone_raw)[-10:] if phone_raw else ""

    return {
        "first_name": first,
        "last_name": last,
        "full_name": prof.contact.name or "",
        "email": prof.contact.email or "",
        "phone": phone_digits,
        "country_code": "+91",
        "current_company": cur_comp,
        "current_title": cur_title,
        "experience_years": str(exp.get("total") or "2"),
        "current_salary_inr": str(comp.get("current_ctc_inr") or ""),
        "current_ctc_lpa": str(comp.get("current_ctc_text") or comp.get("current_ctc_lpa") or ""),
        "expected_salary_inr": str(comp.get("expected_ctc_inr") or ""),
        "expected_ctc_lpa": str(comp.get("expected_ctc_text") or comp.get("expected_ctc_lpa") or ""),
        "notice_period_days": str(np_b.get("days_numeric") or "30"),
        "notice_period_text": str(np_b.get("text") or prof.notice_period or "30 days"),
        "city": str(loc.get("current_city") or prof.contact.location or ""),
        "state": str(loc.get("state") or ""),
        "postal_code": str(loc.get("postal_code") or ""),
        "address": str(loc.get("address") or ""),
        "country": str(loc.get("country") or "India"),
        "gender": str(wa.get("gender") or ""),
        "degree": str(edu.get("highest_degree") or ""),
        "summary": prof.summary or "",
        "linkedin": prof.contact.linkedin or "",
        "work_auth": str(wa.get("india_authorized", "Yes")).lower() in ("yes", "true", "1"),
        "require_sponsorship": str(wa.get("requires_sponsorship", "No")).lower() in ("yes", "true", "1"),
        "password": settings.portal_login_password or settings.naukri_password or "",
    }


CANDIDATE = _build_candidate_dict()

_SALARY_CACHE: Dict[str, float] = {}

def estimate_role_average_salary(title: str, company: str = "") -> float:
    """Estimates benchmark market salary in LPA for a role in India when salary is undisclosed."""
    cache_key = f"{(title or '').strip().lower()}::{(company or '').strip().lower()}"
    if cache_key in _SALARY_CACHE:
        return _SALARY_CACHE[cache_key]

    t = (title or "").lower()
    
    # 1. Definite low paying keywords (< 20 LPA)
    if any(k in t for k in ['intern', 'trainee', 'fresher', 'entry level', 'telesales', 'telecaller', 'customer support', 'bpo', 'gymnastic', 'receptionist', 'clerk', 'cashier']):
        _SALARY_CACHE[cache_key] = 6.0
        return 6.0
    
    # 2. Definite high paying senior keywords (>= 25 LPA)
    if any(k in t for k in ['chief of staff', 'director', 'vp', 'vice president', 'head of', 'senior manager', 'engagement manager', 'principal', 'group product manager']):
        _SALARY_CACHE[cache_key] = 30.0
        return 30.0

    # 3. LLM estimation via Gemini Flash Lite (only when AI mode is explicitly enabled)
    if os.environ.get("JOBPILOT_AI_ENABLED", "0") == "1":
        try:
            from app.llm.client import call_gemini
            prompt = (
                f"What is the realistic average market salary in Lakhs INR per annum (LPA) for this job in India "
                f"for a candidate with 3 years experience and Tier-1 MBA?\n"
                f"Title: {title}\nCompany: {company}\n"
                f"Output ONLY a single number representing the estimated LPA (e.g. 22.0 or 14.5). Do not write words."
            )
            raw = call_gemini(prompt, timeout=8.0).strip()
            m = re.search(r"(\d+(?:\.\d+)?)", raw)
            if m:
                val = float(m.group(1))
                _SALARY_CACHE[cache_key] = val
                return val
        except Exception:
            pass

    # 4. Fallback heuristics when salary is undisclosed
    if any(k in t for k in [
        'manager', 'lead', 'consultant', 'consulting', 'founder', 'chief of staff',
        'strategy', 'strategic', 'product', 'program', 'project', 'pmo', 'operations',
        'bizops', 'revops', 'revenue', 'growth', 'category', 'commercial',
        'business analyst', 'senior', 'analytics', 'partner', 'associate', 'eir',
        'm&a', 'advisory', 'transformation', 'marketing', 'supply chain', 'monetization'
    ]):
        val = 22.0
    elif 'analyst' in t:
        val = 20.0
    else:
        val = 20.0
        
    _SALARY_CACHE[cache_key] = val
    return val

def check_salary_eligibility(text: str, title: str = "", company: str = "", min_threshold_lpa: float = 20.0) -> Tuple[bool, str]:
    """
    CRITICAL USER RULE: Do NOT apply to roles with salary less than 20 Lakhs (20 LPA).
    If there is no salary mentioned, apply based on the average market salary of the role.
    """
    # 1. If explicit salary text is present, parse it
    if text:
        range_matches = re.findall(r'(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*(?:lacs?|lakhs?|lpa)', text, re.I)
        for low, high in range_matches:
            low_f, high_f = float(low), float(high)
            if high_f < min_threshold_lpa:
                return False, f"Disclosed salary range ({low_f} - {high_f} LPA) is below {min_threshold_lpa} LPA threshold"
            else:
                return True, f"Disclosed salary range ({low_f} - {high_f} LPA) meets {min_threshold_lpa} LPA threshold"
        
        single_matches = re.findall(r'(?<![\d\.\-])(\d+(?:\.\d+)?)\s*(?:lacs?|lakhs?|lpa)', text, re.I)
        for val in single_matches:
            v = float(val)
            if 1.0 <= v < min_threshold_lpa:
                return False, f"Disclosed salary ({v} LPA) is below {min_threshold_lpa} LPA threshold"
            elif v >= min_threshold_lpa:
                return True, f"Disclosed salary ({v} LPA) meets {min_threshold_lpa} LPA threshold"

        rupee_matches = re.findall(r'(\d{1,2}(?:,\d{2,3})+)\s*(?:-|to)\s*(\d{1,2}(?:,\d{2,3})+)', text)
        for low, high in rupee_matches:
            high_num = float(high.replace(',', ''))
            if 100000 <= high_num < min_threshold_lpa * 100000:
                return False, f"Disclosed salary ({high_num:,.0f} INR) is below {min_threshold_lpa * 100000:,.0f} INR threshold"
            elif high_num >= min_threshold_lpa * 100000:
                return True, f"Disclosed salary ({high_num:,.0f} INR) meets threshold"

    # 2. If NO explicit salary is mentioned, evaluate average market salary for the role
    if title:
        avg_sal = estimate_role_average_salary(title, company)
        if avg_sal < min_threshold_lpa:
            return False, f"No salary disclosed; estimated average role salary ({avg_sal:.1f} LPA) is below {min_threshold_lpa} LPA threshold"
        else:
            return True, f"No salary disclosed; estimated average role salary ({avg_sal:.1f} LPA) meets {min_threshold_lpa} LPA threshold"

    return True, "Salary eligible"

def solve_b64_captcha(b64_data: str) -> str:
    if "base64," in b64_data:
        b64_clean = b64_data.split("base64,")[1]
    else:
        b64_clean = b64_data
    
    prompt = "Read the exact characters shown in this distorted captcha image. Output ONLY the exact alphanumeric characters without spaces, punctuation, or markdown formatting."
    for model in ("gemini-flash-lite-latest", "gemini-2.5-flash", "gemini-flash-latest"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "contents": [
                {
                    "parts": [
                        {
                            "inlineData": {
                                "mimeType": "image/png",
                                "data": b64_clean
                            }
                        },
                        {"text": prompt}
                    ]
                }
            ],
            "generationConfig": {"temperature": 0.0}
        }
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(url, params={"key": settings.gemini_api_key}, json=payload)
                resp.raise_for_status()
                data = resp.json()
                parts = data.get("candidates", [])[0].get("content", {}).get("parts", [])
                code = "".join(str(p.get("text", "")) for p in parts if not p.get("thought")).strip()
                code = "".join(c for c in code if c.isalnum())
                if code:
                    return code
        except Exception:
            pass
    return ""

def detect_platform(url: str) -> str:
    url_low = url.lower()
    if "jobs.lever.co" in url_low:
        return "lever"
    elif "greenhouse.io" in url_low:
        return "greenhouse"
    elif "ashbyhq.com" in url_low:
        return "ashby"
    elif "myworkdayjobs.com" in url_low:
        return "workday"
    elif "hr.cloud.sap" in url_low:
        return "sap_successfactors"
    elif "pyjamahr.com" in url_low:
        return "pyjamahr"
    elif "keka.com" in url_low:
        return "keka"
    elif "zohorecruit.in" in url_low or "zohorecruit.com" in url_low:
        return "zoho_recruit"
    elif "reczee.com" in url_low:
        return "reczee"
    elif "naukri.com" in url_low:
        return "naukri_direct"
    elif "iimjobs.com" in url_low:
        return "iimjobs"
    elif "amazon.jobs" in url_low:
        return "amazon_jobs"
    elif "wellfound.com" in url_low:
        return "wellfound"
    elif "linkedin.com" in url_low:
        return "linkedin_direct"
    return "unknown"

def resolve_or_create_tailored_resume(job_id: int) -> str:
    with get_session() as session:
        job = session.get(Job, job_id)
        if not job:
            return ""
        comp_clean = re.sub(r'[^a-zA-Z0-9]', '', job.company or '').lower()
        candidates = glob.glob("data/generated/*.pdf")
        for c in candidates:
            c_low = os.path.basename(c).lower()
            if comp_clean and comp_clean in c_low:
                return os.path.abspath(c)

        try:
            resume, _ = tailor_resume_and_cover_note(session, job)
            if resume and resume.file_path_pdf and os.path.exists(resume.file_path_pdf):
                return os.path.abspath(resume.file_path_pdf)
        except Exception as e:
            print(f"Tailoring fallback: {e}")
    master_pdfs = sorted(glob.glob("data/master/*.pdf"))
    return os.path.abspath(master_pdfs[0]) if master_pdfs else ""

async def extract_naukri_redirect_url(page: Page) -> Optional[str]:
    try:
        return await page.evaluate('''() => {
            const btn = document.getElementById("company-site-button") || document.getElementById("apply-button");
            if (!btn) return null;
            const key = Object.keys(btn).find(k => k.startsWith('__reactFiber'));
            let fiber = btn[key];
            while (fiber) {
                if (fiber.memoizedProps?.jobDetails?.applyRedirectUrl) {
                    return fiber.memoizedProps.jobDetails.applyRedirectUrl;
                }
                fiber = fiber.return;
            }
            return null;
        }''')
    except Exception:
        return None

# ==================== GREENHOUSE HANDLER ====================
async def handle_greenhouse_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    print("Executing Greenhouse Handler...")
    await asyncio.sleep(1.5)
    is_board_expired = await page.evaluate("() => !!document.querySelector('#keyword-filter') && !document.querySelector('#first_name, form#application_form')")
    if is_board_expired:
        return {"status": "expired", "url": page.url, "confirmed": False}

    await page.evaluate("() => { const f = document.querySelector('form#application_form, form'); if (f) f.scrollIntoView(); }")
    await asyncio.sleep(0.8)

    if resume_pdf and os.path.exists(resume_pdf):
        file_inp = await page.query_selector("input[type='file']")
        if file_inp:
            try:
                await file_inp.set_input_files(resume_pdf)
                await asyncio.sleep(2)
            except Exception:
                pass

    # Handle React-Select / combobox dropdowns FIRST (e.g. Country=India before Phone validation!)
    combo_ids = await page.evaluate("""() => {
        return Array.from(document.querySelectorAll('input[role="combobox"]'))
            .filter(i => !['keyword-filter', 'department-filter', 'office-filter'].includes(i.id))
            .map(i => {
                const lbl = i.id ? (document.querySelector(`label[for="${i.id}"]`)?.innerText || '') : '';
                const grp = (i.closest('.field, [class*="select"], div')?.innerText || '').slice(0, 150);
                return { id: i.id, label: (lbl || grp).toLowerCase() };
            });
    }""")
    for c in combo_ids:
        if not c["id"]:
            continue
        lbl = c["label"]
        choice = None
        if "country" in lbl:
            choice = "India"
        elif "location" in lbl or "city" in lbl:
            choice = "Bengaluru"
        elif any(k in lbl for k in ("sponsor", "visa", "relocate to seattle", "relocate to us", "previously", "former", "employed by", "worked for", "have you ever")):
            choice = "No"
        elif any(k in lbl for k in ("authorized", "eligible", "legally", "willing", "agree", "consent")):
            choice = "Yes"
        elif "right to work" in lbl:
            choice = "Citizen"
        elif "gender" in lbl:
            choice = "Male"
        elif "hear" in lbl or "source" in lbl:
            choice = "LinkedIn"
        try:
            el = await page.query_selector(f"#{c['id']}")
            if el and await el.is_visible():
                await el.click()
                await asyncio.sleep(0.3)
                if choice == "India":
                    await page.keyboard.type("India", delay=20)
                    await asyncio.sleep(0.8)
                    opt_india = await page.query_selector("div.select__option:has-text('India +91'), [id*='react-select'][role='option']:has-text('India +91'), [role='option']:text-is('India +91')")
                    if opt_india and await opt_india.is_visible():
                        await opt_india.click()
                    else:
                        await page.keyboard.press("ArrowDown")
                        await asyncio.sleep(0.2)
                        await page.keyboard.press("Enter")
                elif choice:
                    await page.keyboard.type(choice, delay=20)
                    await asyncio.sleep(0.7)
                    opt = await page.query_selector("div.select__option, [id*='react-select'][role='option'], [role='option']")
                    if opt and await opt.is_visible():
                        await opt.click()
                    else:
                        # Clear typed filter and pick first option if choice text didn't match dropdown options
                        for _ in range(len(choice) + 2):
                            await page.keyboard.press("Backspace")
                        await asyncio.sleep(0.4)
                        opt2 = await page.query_selector("div.select__option, [id*='react-select'][role='option'], [role='option']")
                        if opt2 and await opt2.is_visible():
                            await opt2.click()
                        else:
                            await page.keyboard.press("Enter")
                else:
                    opt = await page.query_selector("div.select__option, [id*='react-select'][role='option'], [role='option']")
                    if opt and await opt.is_visible():
                        await opt.click()
                    else:
                        await page.keyboard.press("ArrowDown")
                        await asyncio.sleep(0.3)
                        await page.keyboard.press("Enter")
                await asyncio.sleep(0.4)
        except Exception:
            pass

    for sel, val in [
        ("input#first_name, input[name*='first_name']", CANDIDATE["first_name"]),
        ("input#last_name, input[name*='last_name']", CANDIDATE["last_name"]),
        ("input#email, input[name*='email']", CANDIDATE["email"]),
        ("input#phone, input[name*='phone']", CANDIDATE["phone"]),
    ]:
        inp = await page.query_selector(sel)
        if inp and await inp.is_visible():
            try:
                await inp.fill("")
                await inp.fill(val)
            except Exception:
                pass

    await page.evaluate('''(cand) => {
        const setNative = (el, val) => {
            const proto = el.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
            const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
            if (setter) setter.call(el, val);
            else el.value = val;
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
        };
        document.querySelectorAll('input[type="text"], input[type="url"], input[type="number"], textarea').forEach(inp => {
            if (inp.getAttribute('role') === 'combobox' || (inp.value && inp.value.trim())) return;
            const lblEl = inp.id ? document.querySelector(`label[for="${inp.id}"]`) : null;
            const label = ((lblEl ? lblEl.innerText : '') + ' ' + (inp.closest('.field, [id^="question_"], div')?.innerText || '')).toLowerCase();
            if (label.includes('linkedin') && cand.linkedin) setNative(inp, cand.linkedin);
            else if (label.includes('current') && (label.includes('ctc') || label.includes('compensation') || label.includes('salary'))) setNative(inp, cand.current_ctc_lpa || '');
            else if (label.includes('expected') && (label.includes('ctc') || label.includes('compensation') || label.includes('salary'))) setNative(inp, cand.expected_ctc_lpa || '');
            else if (label.includes('notice')) setNative(inp, cand.notice_period_text || cand.notice_period_days || '');
            else if (label.includes('experience') || label.includes('years')) setNative(inp, cand.experience_years || '2');
            else if (label.includes('location') || label.includes('city')) setNative(inp, cand.city || '');
            else if (label.includes('hear') || label.includes('source')) setNative(inp, 'LinkedIn');
            else if (inp.required || inp.getAttribute('aria-required') === 'true') setNative(inp, 'Yes');
        });
        document.querySelectorAll('input[type="checkbox"]').forEach(cb => {
            const lbl = (cb.closest('label')?.innerText || cb.parentElement?.innerText || '').toLowerCase();
            if ((lbl.includes('agree') || lbl.includes('consent') || lbl.includes('acknowledge') || cb.required) && !cb.checked) {
                cb.click();
            }
        });
    }''', CANDIDATE)

    submit_btn = await page.query_selector("input#submit_app, button#submit_app, button[type='submit']")
    if submit_btn and await submit_btn.is_visible():
        await submit_btn.click()
        await asyncio.sleep(6)

    body = await page.evaluate("() => (document.body ? document.body.innerText : '')")
    url = page.url
    still_has_submit = await page.evaluate("() => !!document.querySelector('input#submit_app, button#submit_app, button[type=\"submit\"]')")
    confirmed = (
        "confirmation" in url.lower()
        or (
            not still_has_submit
            and any(w in body.lower() for w in ["thank you for applying", "application has been submitted", "we have received your application", "your application was submitted"])
        )
    )
    return {"status": "applied" if confirmed else "submitted_pending_verification", "url": url, "confirmed": confirmed}

# ==================== ASHBY HANDLER ====================
async def handle_ashby_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    print("Executing Ashby Handler...")
    if "/application" not in page.url.lower():
        apply_tab = await page.query_selector("a:has-text('Apply for this job'), button:has-text('Apply for this job'), a[href*='/application']")
        if apply_tab:
            try:
                await apply_tab.click()
                await asyncio.sleep(2)
            except Exception:
                pass

    # Upload resume to _systemfield_resume (not just Autofill box!)
    if resume_pdf and os.path.exists(resume_pdf):
        res_inp = await page.query_selector("input#_systemfield_resume[type='file']")
        if res_inp:
            try:
                await res_inp.set_input_files(resume_pdf)
                await asyncio.sleep(2.5)
            except Exception:
                pass
        else:
            file_inps = await page.query_selector_all("input[type='file']")
            for f_inp in file_inps:
                try:
                    await f_inp.set_input_files(resume_pdf)
                    await asyncio.sleep(2)
                except Exception:
                    pass

    for sel, val in [
        ("input[name='_systemfield_name']", CANDIDATE["full_name"]),
        ("input[name='_systemfield_email']", CANDIDATE["email"]),
        ("input[type='email']", CANDIDATE["email"]),
        ("input[type='tel']", f"+91 {CANDIDATE['phone']}"),
    ]:
        inp = await page.query_selector(sel)
        if inp and await inp.is_visible():
            try:
                cur_val = await inp.input_value()
                if not cur_val:
                    await inp.fill(val)
            except Exception:
                pass

    # Handle Ashby comboboxes (Location: "Start typing...", School: "Search schools...")
    combos = await page.query_selector_all("input[role='combobox']")
    for cb in combos:
        try:
            if not await cb.is_visible():
                continue
            ph = (await cb.get_attribute("placeholder") or "").lower()
            if "school" in ph:
                await cb.click()
                await page.keyboard.type("Your University", delay=20)
                await asyncio.sleep(1.2)
                await page.keyboard.press("ArrowDown")
                await asyncio.sleep(0.3)
                await page.keyboard.press("Enter")
                await asyncio.sleep(0.5)
            elif "typing" in ph or "location" in ph or "city" in ph:
                await cb.click()
                await page.keyboard.type("Bengaluru", delay=25)
                await asyncio.sleep(1.2)
                opt = await page.query_selector("[role='option']")
                if opt and await opt.is_visible():
                    await opt.click()
                else:
                    await page.keyboard.press("ArrowDown")
                    await asyncio.sleep(0.3)
                    await page.keyboard.press("Enter")
                await asyncio.sleep(0.5)
        except Exception:
            pass

    await page.evaluate('''(cand) => {
        const setNative = (el, val) => {
            const proto = el.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
            const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
            if (setter) setter.call(el, val);
            else el.value = val;
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
            el.dispatchEvent(new Event('blur', { bubbles: true }));
        };
        document.querySelectorAll('input[type="text"], input[type="url"], input[type="number"], textarea').forEach(inp => {
            if (inp.getAttribute('role') === 'combobox' || (inp.name || '').includes('recaptcha') || (inp.id || '').includes('recaptcha')) return;
            if (inp.value && inp.value.trim()) return;
            const lblEl = inp.id ? document.querySelector(`label[for="${inp.id}"]`) : null;
            const entry = inp.closest('[class*="fieldEntry"], [class*="field-entry"], div');
            const label = ((lblEl ? lblEl.innerText : '') + ' ' + (entry ? entry.innerText : '')).toLowerCase();
            if (label.includes('aadhaar') || (label.includes('name') && !label.includes('company'))) setNative(inp, cand.full_name || '');
            else if (label.includes('nationality') || label.includes('citizenship')) setNative(inp, cand.country || '');
            else if (label.includes('linkedin') || label.includes('website') || label.includes('portfolio') || label.includes('github')) setNative(inp, cand.linkedin || '');
            else if (label.includes('contractor') || label.includes('consultant') || label.includes('related') || label.includes('relationship') || label.includes('relative') || label.includes('previously worked')) setNative(inp, 'No');
            else if (label.includes('current') && (label.includes('ctc') || label.includes('salary') || label.includes('compensation'))) setNative(inp, cand.current_ctc_lpa || '');
            else if (label.includes('expected') && (label.includes('ctc') || label.includes('salary') || label.includes('compensation'))) setNative(inp, cand.expected_ctc_lpa || '');
            else if (label.includes('notice')) setNative(inp, cand.notice_period_text || cand.notice_period_days || '');
            else if (label.includes('experience') || label.includes('years')) setNative(inp, cand.experience_years || '2');
            else if (label.includes('location') || label.includes('city')) setNative(inp, cand.city || '');
            else if (label.includes('degree')) setNative(inp, cand.degree || '');
            else if (inp.required) setNative(inp, 'No');
        });
        document.querySelectorAll('[class*="ashby-application-form-field-entry"], form > div > div').forEach(f => {
            const label = (f.innerText || '').toLowerCase();
            const btns = Array.from(f.querySelectorAll('button'));
            if (btns.length >= 2 && btns.some(b => b.innerText.trim().toLowerCase() === 'yes')) {
                const wantNo = label.includes('sponsor') || label.includes('visa') || label.includes('related') || label.includes('contractor') || label.includes('former');
                const target = btns.find(b => b.innerText.trim().toLowerCase() === (wantNo ? 'no' : 'yes'));
                if (target) target.click();
            }
        });
        document.querySelectorAll('input[type="checkbox"]').forEach(cb => {
            const lbl = (cb.name || cb.closest('label')?.innerText || '').toLowerCase();
            if ((lbl.includes('i agree') || lbl.includes('consent') || lbl.includes('acknowledge')) && !cb.checked) {
                cb.click();
            }
        });
        const radioNames = new Set(Array.from(document.querySelectorAll('input[type="radio"]')).map(r => r.name).filter(Boolean));
        radioNames.forEach(name => {
            const grp = Array.from(document.querySelectorAll(`input[type="radio"][name="${name}"]`));
            if (grp.length && !grp.some(r => r.checked)) {
                const yesOpt = grp.find(r => (r.closest('label')?.innerText || '').toLowerCase().startsWith('yes'));
                (yesOpt || grp[0]).click();
            }
        });
    }''', CANDIDATE)

    submit_btn = await page.query_selector("button[type='submit'], button:has-text('Submit Application')")
    if submit_btn and await submit_btn.is_visible():
        await submit_btn.click()
        await asyncio.sleep(6)

    body = await page.evaluate("() => (document.body ? document.body.innerText : '').toLowerCase()")
    url = page.url
    confirmed = any(w in body for w in ["successfully submitted", "thank you for applying", "received your application", "application submitted", "your application has been submitted"])
    return {"status": "applied" if confirmed else "submitted_pending_verification", "url": url, "confirmed": confirmed}

# ==================== LEVER HANDLER ====================
async def handle_lever_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    print("Executing Lever Handler...")
    if "/apply" not in page.url.lower():
        apply_btn = await page.query_selector("a:has-text('Apply for this job'), button:has-text('Apply for this job')")
        if apply_btn and await apply_btn.is_visible():
            await apply_btn.click(force=True, timeout=8000)
            await asyncio.sleep(2)

    if resume_pdf and os.path.exists(resume_pdf):
        file_inp = await page.query_selector("input[type='file']")
        if file_inp:
            await file_inp.set_input_files(resume_pdf)
            for _ in range(10):
                storage_id = await page.evaluate("() => document.querySelector(\"input[name='resumeStorageId']\")?.value")
                if storage_id:
                    break
                await asyncio.sleep(1)

    for sel, val in [
        ("input[name='name']", CANDIDATE["full_name"]),
        ("input[name='email']", CANDIDATE["email"]),
        ("input[name='phone']", CANDIDATE["phone"]),
        ("input[name='org']", CANDIDATE["current_company"]),
        ("input[name='urls[LinkedIn]']", CANDIDATE["linkedin"]),
        ("input#location, input[name='location']", CANDIDATE["city"])
    ]:
        inp = await page.query_selector(sel)
        if inp:
            await inp.fill(val)

    await page.evaluate('''() => {
        document.querySelectorAll('.application-question, .custom-question').forEach(q => {
            const label = q.innerText.toLowerCase();
            const inp = q.querySelector('input[type="text"], textarea');
            if (inp) {
                if (label.includes('current') && (label.includes('ctc') || label.includes('salary'))) inp.value = '19.5 LPA';
                else if (label.includes('expected') && (label.includes('ctc') || label.includes('salary'))) inp.value = '25 LPA';
                else if (label.includes('notice')) inp.value = '15 Days';
                else if (label.includes('experience')) inp.value = '3';
                else if (label.includes('location')) inp.value = 'Bengaluru';
                inp.dispatchEvent(new Event('input', { bubbles: true }));
                inp.dispatchEvent(new Event('change', { bubbles: true }));
            }
            q.querySelectorAll('input[type="radio"]').forEach(r => {
                const rlbl = r.closest('label')?.innerText.toLowerCase() || '';
                if (rlbl.includes('0-15') || rlbl.includes('15 days') || rlbl.includes('immediate') || rlbl.includes('yes')) {
                    r.click();
                }
            });
        });
    }''')

    submit_btn = await page.query_selector("button#btn-submit, button[type='submit']")
    if submit_btn and await submit_btn.is_visible():
        await submit_btn.scroll_into_view_if_needed()
        await submit_btn.click(force=True, timeout=8000)
        await asyncio.sleep(6)

    body = await page.evaluate("() => (document.body ? document.body.innerText : '')")
    url = page.url
    confirmed = any(w in body.lower() for w in ["thank you", "thanks", "received", "submitted"]) or "thanks" in url
    return {"status": "applied" if confirmed else "submitted_pending_verification", "url": url, "confirmed": confirmed}

# ==================== KEKA HANDLER ====================
async def handle_keka_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    print("Executing Keka Handler...")
    if "/applyjob/" not in page.url:
        apply_btn = await page.query_selector("button:has-text('Apply for this job'), a:has-text('Apply Now'), button:has-text('Apply')")
        if apply_btn:
            await apply_btn.click()
            await asyncio.sleep(3)

    if resume_pdf and os.path.exists(resume_pdf):
        file_inp = await page.query_selector("input#resume-upload, input[type='file']")
        if file_inp:
            await file_inp.set_input_files(resume_pdf)
            await asyncio.sleep(2)

    await page.fill("input#firstName", CANDIDATE["first_name"])
    await page.fill("input#lastName", CANDIDATE["last_name"])
    await page.fill("input#email", CANDIDATE["email"])
    try:
        await page.select_option("select[name='mobilePhone.countryCode']", value="+91")
    except Exception:
        pass
    await page.fill("input[name='mobilePhone.number']", CANDIDATE["phone"])
    await page.fill("input#workExperience", CANDIDATE["experience_years"])
    await page.fill("input#availability", CANDIDATE["notice_period_days"])
    await page.fill("input#currentLocation", CANDIDATE["city"])

    consent = await page.query_selector("input#candidateConsent")
    if consent and not await consent.is_checked():
        await consent.check()

    b64 = await page.evaluate('''() => {
        const img = document.querySelector('img#imgCaptcha, img[src*="Captcha"], canvas');
        if (!img) return null;
        const canvas = document.createElement('canvas');
        canvas.width = img.naturalWidth || 120;
        canvas.height = img.naturalHeight || 40;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(img, 0, 0);
        return canvas.toDataURL('image/png');
    }''')
    if b64:
        solved = solve_b64_captcha(b64)
        if solved:
            await page.fill("input#captcha", solved)

    submit_btn = await page.query_selector("button#jobApplicationSubmitButton, button[type='submit']")
    if submit_btn:
        await submit_btn.click()
        await asyncio.sleep(6)

    body = await page.evaluate("() => (document.body ? document.body.innerText : '')")
    url = page.url
    confirmed = any(w in body.lower() for w in ["thank you", "success", "received", "submitted"]) or "/success/" in url
    return {"status": "applied" if confirmed else "submitted_pending_verification", "url": url, "confirmed": confirmed}

# ==================== ZOHO RECRUIT HANDLER ====================
async def handle_zoho_recruit_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    print("Executing Zoho Recruit Handler...")
    await page.evaluate('''() => {
        const btn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Accept all'));
        if (btn) btn.click();
        const freeze = document.querySelector('.cw-cookie-freeze-layer');
        if (freeze) freeze.remove();
    }''')
    await asyncio.sleep(1)

    await page.evaluate('''() => {
        const btn = Array.from(document.querySelectorAll('button, a')).find(b => b.innerText.toLowerCase().includes('interested'));
        if (btn) btn.click();
    }''')
    await asyncio.sleep(3)

    if resume_pdf and os.path.exists(resume_pdf):
        file_inps = await page.query_selector_all("input[type='file']")
        for finp in file_inps:
            try:
                await finp.set_input_files(resume_pdf)
            except Exception:
                pass
        await asyncio.sleep(3)

    fill_map = [
        ("[data-zcqa='manual_First_Name'] input", CANDIDATE["first_name"]),
        ("[data-zcqa='manual_Last_Name'] input", CANDIDATE["last_name"]),
        ("[data-zcqa='manual_Email'] input", CANDIDATE["email"]),
        ("[data-zcqa='manual_Mobile'] input", CANDIDATE["phone"]),
        ("[data-zcqa='manual_Street'] input", CANDIDATE["address"]),
        ("[data-zcqa='rec_City'] input", CANDIDATE["city"]),
        ("[data-zcqa='rec_State'] input", CANDIDATE["state"]),
        ("[data-zcqa='rec_Zip_Code'] input", CANDIDATE["postal_code"]),
        ("[data-zcqa='manual_Country'] input", CANDIDATE["country"]),
        ("[data-zcqa='manual_Current_Job_Title'] input", CANDIDATE["current_title"]),
        ("[data-zcqa='manual_LinkedIn__s'] input", CANDIDATE["linkedin"])
    ]
    for sel, val in fill_map:
        el = await page.query_selector(sel)
        if el:
            await el.fill(val)

    b64 = await page.evaluate('''() => {
        const img = document.querySelector('img[src*="GenerateCAPTCHA"]');
        if (!img) return null;
        const canvas = document.createElement('canvas');
        canvas.width = img.naturalWidth || 150;
        canvas.height = img.naturalHeight || 50;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(img, 0, 0);
        return canvas.toDataURL('image/png');
    }''')
    if b64:
        solved = solve_b64_captcha(b64)
        if solved:
            cap_inp = await page.query_selector("input[placeholder*='below image'], [data-zcqa*='Captcha'] input")
            if cap_inp:
                await cap_inp.fill(solved)

    await page.evaluate('''() => {
        const btn = document.querySelector('lyte-button#cw-submit-btn, button[type="submit"]');
        if (btn) btn.click();
    }''')
    await asyncio.sleep(6)

    confirmed = await page.evaluate('''() => {
        const wormhole = document.querySelector('lyte-wormhole');
        const text = (wormhole ? wormhole.innerText : '') + ' ' + (document.body ? document.body.innerText : '');
        return text.toLowerCase().includes('success') || text.toLowerCase().includes('thank you');
    }''')
    return {"status": "applied" if confirmed else "submitted_pending_verification", "url": page.url, "confirmed": confirmed}

# ==================== NAUKRI DIRECT HANDLER ====================
async def handle_naukri_direct_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    print("Executing Naukri Direct Handler...")
    already = await page.evaluate('''() => {
        const el = document.querySelector('.already-applied, [class*="already-applied"]');
        const btn = document.querySelector('[class*="apply-button-container"]');
        return Boolean(el) || (btn && btn.innerText.trim().toLowerCase().includes('applied')) || (document.body ? document.body.innerText : '').toLowerCase().includes('already applied');
    }''')
    if already:
        print("Job already applied on Naukri!")
        return {"status": "applied", "url": page.url, "confirmed": True, "note": "Already applied"}

    apply_btn = await page.query_selector("button#apply-button, button.apply-button")
    if not apply_btn:
        return {"status": "no_apply_button", "url": page.url}

    print("Clicking #apply-button on Naukri...")
    await apply_btn.click()
    print("Waiting for chatbot workflow to render...")
    await asyncio.sleep(6)

    # Multi-round chatbot questionnaire solver
    for round_idx in range(8):
        send_btn = await page.query_selector("div.sendMsg, .sendMsg")
        if not send_btn or not await send_btn.is_visible():
            break

        print(f"Resolving Naukri Chatbot Question Round {round_idx + 1}...")
        await page.evaluate('''() => {
            const checkboxes = Array.from(document.querySelectorAll('input.mcc__checkbox, input[type="checkbox"], input[type="radio"]'));
            const others = document.querySelector('input#Others');
            const skip = document.querySelector('input#Skip');
            if (others) {
                others.click();
            } else if (skip) {
                skip.click();
            } else if (checkboxes.length > 0) {
                checkboxes[0].click();
            }
        }''')
        await asyncio.sleep(1)

        try:
            await page.evaluate("() => { const b = document.querySelector('div.sendMsg, .sendMsg, .sendMsgbtn_container'); if (b) b.click(); }")
        except Exception:
            send_btn = await page.query_selector("div.sendMsg, .sendMsg")
            if send_btn and await send_btn.is_visible():
                try:
                    await send_btn.click(force=True)
                except Exception:
                    pass
        await asyncio.sleep(4)

    body_text = await page.evaluate("() => (document.body ? document.body.innerText : '')")
    confirmed = any(phrase in body_text.lower() for phrase in ["successfully applied", "application sent", "already applied"])
    return {"status": "applied" if confirmed else "submitted_pending_verification", "url": page.url, "confirmed": confirmed}

# ==================== PYJAMAHR HANDLER ====================
async def handle_pyjamahr_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    print("Executing PyjamaHR Handler...")
    await asyncio.sleep(2)

    # 1. Upload Tailored Resume (both inputs if present)
    if resume_pdf and os.path.exists(resume_pdf):
        for sel in ["input#resumeInput", "input#resumeInput2", "input[type='file']"]:
            f_el = await page.query_selector(sel)
            if f_el:
                try:
                    await f_el.set_input_files(resume_pdf)
                    await asyncio.sleep(2)
                except Exception as e:
                    print(f"PyjamaHR resume upload error on {sel}: {e}")

    # 2. Fill First and Last Name
    for sel, val in [
        ("input[placeholder='First Name'], input[name='first_name']", CANDIDATE["first_name"]),
        ("input[placeholder='Last Name'], input[name='last_name']", CANDIDATE["last_name"]),
        ("input[type='tel'], input[placeholder*='Phone']", CANDIDATE["phone"]),
        ("input[name*='Email'], input[placeholder*='Email']", CANDIDATE["email"]),
    ]:
        inp = await page.query_selector(sel)
        if inp:
            await inp.fill(val)

    # 3. Location
    loc_input = await page.query_selector("#react-select-2-input, input[placeholder*='City']")
    if loc_input and await loc_input.is_visible():
        try:
            await loc_input.fill("Bengaluru")
            await asyncio.sleep(0.5)
            await page.keyboard.press("Enter")
        except Exception:
            pass

    # 4. Willing to relocate: Yes
    await page.evaluate('''() => {
        const radios = Array.from(document.querySelectorAll('input[type="radio"]'));
        for (const r of radios) {
            const lbl = (r.closest('label')?.innerText || r.value || '').toLowerCase();
            if (lbl.includes('yes')) {
                r.click();
            }
        }
    }''')

    # 5. Experience Years and Months
    exp_yr = await page.query_selector("input#total_work_experience_years")
    if exp_yr:
        await exp_yr.fill("3")
    exp_mo = await page.query_selector("input#total_work_experience_months")
    if exp_mo:
        await exp_mo.fill("0")

    # 6. CTC
    c_ctc = await page.query_selector("input[name*='Current_CTC'], input[placeholder='450,000']")
    if c_ctc:
        await c_ctc.fill("19,50,000")
    e_ctc = await page.query_selector("input[name*='Expected_CTC'], input[placeholder='850,000']")
    if e_ctc:
        await e_ctc.fill("25,00,000")

    # Re-verify second resume input
    if resume_pdf and os.path.exists(resume_pdf):
        r2 = await page.query_selector("input#resumeInput2")
        if r2:
            try:
                await r2.set_input_files(resume_pdf)
            except Exception:
                pass

    await asyncio.sleep(2)

    # 7. Submit Application
    submit_btn = await page.query_selector("button:has-text('Submit Application'), button[type='submit']")
    if submit_btn:
        await submit_btn.click()
        await asyncio.sleep(5)

    body = await page.evaluate("() => (document.body ? document.body.innerText : '').toLowerCase()")
    url = page.url
    confirmed = any(w in body for w in ["thank you", "successfully", "submitted", "received", "application submitted"])
    return {"status": "applied" if confirmed else "submitted_pending_verification", "url": url, "confirmed": confirmed}

# ==================== WORKDAY HANDLER ====================
async def handle_workday_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    print("Executing Workday Handler...")
    await asyncio.sleep(2)

    apply_btn = await page.query_selector("a[data-automation-id='applyButton'], button[data-automation-id='applyButton'], a:has-text('Apply')")
    if apply_btn:
        await apply_btn.click()
        await asyncio.sleep(3)

    autofill_btn = await page.query_selector("a[data-automation-id='autofillWithResume'], button:has-text('Autofill with Resume'), a:has-text('Apply Manually'), button:has-text('Apply Manually')")
    if autofill_btn:
        await autofill_btn.click()
        await asyncio.sleep(3)

    # Sign-in or Account Creation
    email_inp = await page.query_selector("input[data-automation-id='email'], input[type='email']")
    pwd_inp = await page.query_selector("input[data-automation-id='password'], input[type='password']")
    if email_inp and pwd_inp:
        print("Handling Workday Sign-in / Account...")
        await email_inp.fill(CANDIDATE["email"])
        await pwd_inp.fill(CANDIDATE["password"])
        confirm_pwd = await page.query_selector("input[data-automation-id='confirmPassword']")
        if confirm_pwd:
            await confirm_pwd.fill(CANDIDATE["password"])
        checkbox = await page.query_selector("input[data-automation-id='createAccountCheckbox'], input[type='checkbox']")
        if checkbox and not await checkbox.is_checked():
            try:
                await checkbox.check()
            except Exception:
                pass
        sign_btn = await page.query_selector("button[data-automation-id='signInSubmitButton'], button[data-automation-id='createAccountSubmitButton'], button[type='submit']")
        if sign_btn:
            await sign_btn.click()
            await asyncio.sleep(5)

    # Multi-step Workday form navigation
    for step_idx in range(6):
        try:
            await page.keyboard.press("Escape")
            close_btn = await page.query_selector("button[aria-label='Close'], button[data-automation-id='closeButton']")
            if close_btn and await close_btn.is_visible():
                await close_btn.click()
        except Exception:
            pass

        if resume_pdf and os.path.exists(resume_pdf):
            drop_zone = await page.query_selector("input[type='file'][data-automation-id='file-upload-input-drop-zone'], input[type='file']")
            if drop_zone:
                try:
                    await drop_zone.set_input_files(resume_pdf)
                    await asyncio.sleep(3)
                except Exception as e:
                    print(f"Workday file upload: {e}")

        for auto_id, val in [
            ("legalNameSection_firstName", CANDIDATE["first_name"]),
            ("legalNameSection_lastName", CANDIDATE["last_name"]),
            ("addressSection_addressLine1", CANDIDATE["address"]),
            ("addressSection_city", CANDIDATE["city"]),
            ("addressSection_postalCode", CANDIDATE["postal_code"]),
            ("phoneNumber", CANDIDATE["phone"]),
            ("jobTitle", CANDIDATE["current_title"]),
            ("company", CANDIDATE["current_company"]),
            ("location", CANDIDATE["city"]),
            ("school", "Your University"),
        ]:
            inp = await page.query_selector(f"input[data-automation-id='{auto_id}']")
            if inp and await inp.is_visible():
                await inp.fill(val)

        submit_btn = await page.query_selector("button[data-automation-id='submitButton'], button:has-text('Submit')")
        if submit_btn and await submit_btn.is_visible():
            print("Found Workday Submit Button! Submitting...")
            await submit_btn.click()
            await asyncio.sleep(8)
            break

        next_btn = await page.query_selector("button[data-automation-id='bottom-navigation-next-button'], button:has-text('Save and Continue')")
        if next_btn and await next_btn.is_visible():
            print(f"Workday Step {step_idx + 1}: Clicking Save and Continue...")
            await next_btn.click()
            await asyncio.sleep(5)
        else:
            break

    body = await page.evaluate("() => (document.body ? document.body.innerText : '').toLowerCase()")
    url = page.url
    confirmed = any(w in body for w in ["thank you", "congratulations", "application submitted", "your application has been submitted"])
    return {"status": "applied" if confirmed else "submitted_pending_verification", "url": url, "confirmed": confirmed}

# ==================== UNIVERSAL DIRECT CAREER PORTAL HANDLER ====================
async def handle_universal_career_portal(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    """
    Universal AI-supervised career portal handler for SmartRecruiters, Eightfold, Darwinbox,
    Avature, Phenom, Oracle HCM, and custom company career portals.
    Also detects embedded Greenhouse/Lever/Ashby/Workday iframes or redirects.
    """
    print(f"Executing Universal Career Portal Handler on: {page.url}")
    await asyncio.sleep(2)

    # 0. Dismiss / remove blocking cookie & privacy overlays (OneTrust, TrustArc, etc.)
    try:
        for sel in (
            "#onetrust-accept-btn-handler",
            "button:has-text('Accept All Cookies')",
            "button:has-text('Accept All')",
            "button:has-text('Accept Cookies')",
            "a.call:has-text('Accept')",
        ):
            btn = await page.query_selector(sel)
            if btn and await btn.is_visible():
                await btn.click(timeout=2000)
                await asyncio.sleep(0.6)
                break
        await page.evaluate("""() => {
            ['#onetrust-consent-sdk', '.onetrust-pc-dark-filter', '.truste_overlay', '.truste_box_overlay'].forEach(s => {
                document.querySelectorAll(s).forEach(el => el.remove());
            });
        }""")
    except Exception:
        pass

    # 1. Check if an embedded ATS iframe or redirect URL exists (including ?gh_jid= embeds)
    if "gh_jid=" in page.url.lower():
        await asyncio.sleep(2)
    for frame in page.frames:
        f_url = (frame.url or "").lower()
        p_type = detect_platform(f_url)
        if p_type in ("greenhouse", "lever", "ashby", "keka", "zoho_recruit", "pyjamahr", "workday"):
            print(f"Detected embedded {p_type.upper()} frame: {frame.url}")
            await page.goto(frame.url, wait_until="domcontentloaded", timeout=20000)
            await asyncio.sleep(2)
            if p_type == "greenhouse":
                return await handle_greenhouse_application(page, resume_pdf, job_title)
            elif p_type == "lever":
                return await handle_lever_application(page, resume_pdf, job_title)
            elif p_type == "ashby":
                return await handle_ashby_application(page, resume_pdf, job_title)
            elif p_type == "workday":
                return await handle_workday_application(page, resume_pdf, job_title)

    # 2. Click "Apply" / "Apply Now" / "Apply for this job" if on description page
    apply_trigger = await page.query_selector(
        "a:has-text('Apply Now'), button:has-text('Apply Now'), "
        "a:has-text('Apply for this job'), button:has-text('Apply for this job'), "
        "a:has-text('Apply'), button:has-text('Apply')"
    )
    if apply_trigger and await apply_trigger.is_visible():
        try:
            href = await apply_trigger.get_attribute("href")
            if href and href.startswith("http") and detect_platform(href) != "unknown":
                await page.goto(href, wait_until="domcontentloaded", timeout=20000)
                await asyncio.sleep(2)
                p_type = detect_platform(page.url)
                if p_type == "greenhouse":
                    return await handle_greenhouse_application(page, resume_pdf, job_title)
                elif p_type == "lever":
                    return await handle_lever_application(page, resume_pdf, job_title)
                elif p_type == "ashby":
                    return await handle_ashby_application(page, resume_pdf, job_title)
                elif p_type == "workday":
                    return await handle_workday_application(page, resume_pdf, job_title)
            else:
                try:
                    await apply_trigger.click(timeout=5000)
                except Exception:
                    await page.evaluate("el => el.click()", apply_trigger)
                await asyncio.sleep(3)
                p_after = detect_platform(page.url)
                if p_after == "greenhouse":
                    return await handle_greenhouse_application(page, resume_pdf, job_title)
                elif p_after == "lever":
                    return await handle_lever_application(page, resume_pdf, job_title)
                elif p_after == "ashby":
                    return await handle_ashby_application(page, resume_pdf, job_title)
                elif p_after == "workday":
                    return await handle_workday_application(page, resume_pdf, job_title)
        except Exception as e:
            print(f"Apply trigger click warning: {e}")

    # 3. Check for Sign-in / Account gate
    pwd_inp = await page.query_selector("input[type='password']")
    email_inp = await page.query_selector("input[type='email'], input[name*='email' i], input[id*='email' i]")
    if pwd_inp and email_inp and await pwd_inp.is_visible():
        print("Career portal login/signup gate detected; attempting candidate credentials...")
        try:
            await email_inp.fill(CANDIDATE["email"])
            await pwd_inp.fill(CANDIDATE["password"])
            sign_btn = await page.query_selector("button[type='submit'], button:has-text('Sign In'), button:has-text('Log In'), button:has-text('Continue')")
            if sign_btn:
                await sign_btn.click()
                await asyncio.sleep(4)
        except Exception:
            pass

    # 4. Upload tailored PDF resume to any visible/hidden file input
    if resume_pdf and os.path.exists(resume_pdf):
        file_inps = await page.query_selector_all("input[type='file']")
        for f_inp in file_inps[:2]:
            try:
                await f_inp.set_input_files(resume_pdf)
                await asyncio.sleep(2)
            except Exception:
                pass

    # 5. Deterministic + AI-assisted form field population
    await page.evaluate('''(cand) => {
        const setNative = (el, val) => {
            const proto = el.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
            const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
            if (setter) setter.call(el, val);
            else el.value = val;
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
        };
        document.querySelectorAll('input, textarea').forEach(el => {
            if (el.type === 'hidden' || el.type === 'file' || el.type === 'submit' || el.type === 'button' || el.type === 'password') return;
            if (el.value && el.value.trim().length > 0) return;
            const ctx = (
                (el.getAttribute('aria-label') || '') + ' ' +
                (el.getAttribute('placeholder') || '') + ' ' +
                (el.name || '') + ' ' +
                (el.id || '') + ' ' +
                (el.closest('div, label, li, tr')?.innerText || '')
            ).toLowerCase();

            if (ctx.includes('first') && ctx.includes('name')) setNative(el, cand.first_name || '');
            else if (ctx.includes('last') && ctx.includes('name')) setNative(el, cand.last_name || '');
            else if (ctx.includes('full') && ctx.includes('name') || ctx.includes('your name')) setNative(el, cand.full_name || '');
            else if (ctx.includes('email')) setNative(el, cand.email || '');
            else if (ctx.includes('phone') || ctx.includes('mobile') || ctx.includes('contact')) setNative(el, cand.phone || '');
            else if (ctx.includes('linkedin')) setNative(el, cand.linkedin || '');
            else if (ctx.includes('current') && (ctx.includes('ctc') || ctx.includes('salary') || ctx.includes('compensation'))) setNative(el, cand.current_ctc_lpa || '');
            else if (ctx.includes('expected') && (ctx.includes('ctc') || ctx.includes('salary') || ctx.includes('compensation'))) setNative(el, cand.expected_ctc_lpa || '');
            else if (ctx.includes('notice')) setNative(el, cand.notice_period_text || cand.notice_period_days || '');
            else if (ctx.includes('experience') || ctx.includes('years')) setNative(el, cand.experience_years || '2');
            else if (ctx.includes('city') || ctx.includes('location')) setNative(el, cand.city || '');
            else if (ctx.includes('postal') || ctx.includes('zip') || ctx.includes('pin')) setNative(el, cand.postal_code || '');
            else if (ctx.includes('company') || ctx.includes('employer')) setNative(el, cand.current_company || '');
            else if (ctx.includes('title') || ctx.includes('designation')) setNative(el, cand.current_title || '');
        });
    }''', CANDIDATE)

    # 6. Check for submit button
    submit_btn = await page.query_selector(
        "button[type='submit']:has-text('Submit'), button:has-text('Submit Application'), "
        "input[type='submit'][value*='Submit' i], button:has-text('Complete Application')"
    )
    if submit_btn and await submit_btn.is_visible():
        try:
            await submit_btn.click()
            await asyncio.sleep(5)
        except Exception:
            pass

    body = await page.evaluate("() => (document.body ? document.body.innerText : '').toLowerCase()")
    url = page.url
    confirmed = any(w in body for w in ["thank you for applying", "application submitted", "successfully applied", "application received", "we have received your application"])
    return {"status": "applied" if confirmed else "career_portal_prepared", "url": url, "confirmed": confirmed}

_AMAZON_AUTH_FAILED = False
_AMAZON_LIMIT_REACHED = False

async def handle_amazon_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    """Dedicated multi-step wizard handler for logged-in amazon.jobs applications."""
    global _AMAZON_AUTH_FAILED, _AMAZON_LIMIT_REACHED
    print(f"Executing Amazon Jobs Handler on: {page.url}")
    if _AMAZON_AUTH_FAILED:
        return {"status": "login_required", "url": page.url, "confirmed": False}
    if _AMAZON_LIMIT_REACHED:
        print("Amazon Jobs application limit already reached in this run; skipping.")
        return {"status": "amazon_limit_reached", "url": page.url, "confirmed": False}
    m = re.search(r"/jobs/(\d+)", page.url)
    if m and "/applicant/jobs/" not in page.url:
        apply_url = f"https://www.amazon.jobs/en-US/applicant/jobs/{m.group(1)}/apply"
        await page.goto(apply_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(4)
    else:
        await asyncio.sleep(3)

    if "passport.amazon.jobs" in page.url or "idprism-auth.amazon.com" in page.url:
        print("Amazon Jobs session expired; attempting automatic sign-in...")
        try:
            if "passport.amazon.jobs" in page.url:
                em = await page.query_selector("input[type='email'], input[name='email'], input#email")
                if em and await em.is_visible() and (settings.portal_login_email or CANDIDATE["email"]):
                    await em.fill(settings.portal_login_email or CANDIDATE["email"])
                    btn = await page.query_selector("button[type='submit'], button:has-text('Continue'), button:has-text('Log in')")
                    if btn:
                        await btn.click()
                        await asyncio.sleep(5)
            if "idprism-auth.amazon.com" in page.url:
                await asyncio.sleep(2.5)
                pw = await page.query_selector("input[type='password']")
                if pw and await pw.is_visible() and CANDIDATE["password"]:
                    await pw.fill(CANDIDATE["password"])
                    sub = await page.query_selector("button[type='submit'], button:has-text('Continue'), button:has-text('Log in'), button:has-text('Sign in')")
                    if sub:
                        await sub.click()
                        await asyncio.sleep(6)
                # Check if Gmail 6-digit verification code is requested
                body_auth = (await page.evaluate("() => (document.body ? document.body.innerText : '')")).lower()
                if "verification code" in body_auth or "verify your email" in body_auth:
                    print("Amazon requested Gmail 2FA OTP; fetching latest code from Gmail...")
                    await asyncio.sleep(7)
                    g_page = await page.context.new_page()
                    otp_code = None
                    try:
                        await g_page.goto("https://mail.google.com/mail/u/0/#inbox", wait_until="domcontentloaded", timeout=25000)
                        await asyncio.sleep(5)
                        row = await g_page.query_selector("tr.zA:has-text('amazon'), tr.zA:has-text('verification'), tr.zA:has-text('Verify')")
                        if row:
                            await row.click()
                            await asyncio.sleep(3)
                            mail_txt = await g_page.evaluate("() => (document.body ? document.body.innerText : '')")
                            m_otp = re.findall(r"\b(\d{6})\b", mail_txt)
                            if m_otp:
                                otp_code = m_otp[0]
                    except Exception as ge:
                        print("Gmail OTP fetch warning:", ge)
                    finally:
                        try:
                            await g_page.close()
                        except Exception:
                            pass
                    if otp_code:
                        print(f"Entering Amazon OTP code: {otp_code}")
                        code_inp = await page.query_selector("input[type='text'], input[type='number'], input:not([type='hidden'])")
                        if code_inp and await code_inp.is_visible():
                            await code_inp.click()
                            await page.keyboard.type(otp_code, delay=60)
                            await asyncio.sleep(1)
                            v_btn = await page.query_selector("button:has-text('Verify'), button[type='submit']")
                            if v_btn and await v_btn.is_visible() and await v_btn.is_enabled():
                                await v_btn.click(timeout=8000)
                                await asyncio.sleep(6)
            if m and ("passport.amazon.jobs" not in page.url and "idprism-auth.amazon.com" not in page.url):
                await page.goto(f"https://www.amazon.jobs/en-US/applicant/jobs/{m.group(1)}/apply", wait_until="domcontentloaded", timeout=30000)
                await asyncio.sleep(4)
        except Exception as ae:
            print(f"Amazon auto-login error: {ae}")

    if "passport.amazon.jobs" in page.url or "idprism-auth.amazon.com" in page.url:
        _AMAZON_AUTH_FAILED = True
        print("Amazon Jobs session still not authenticated; skipping remaining Amazon jobs to avoid blocking.")
        return {"status": "login_required", "url": page.url, "confirmed": False}

    for step in range(15):
        url_low = page.url.lower()
        body_now = (await page.evaluate("() => (document.body ? document.body.innerText : '')")).lower()
        if any(
            lim in body_now
            for lim in [
                "application limit",
                "maximum number of applications",
                "limit of applications",
                "reached the limit",
                "cannot apply to more",
                "you have reached your",
            ]
        ):
            _AMAZON_LIMIT_REACHED = True
            print("Amazon Jobs application limit reached; skipping all remaining Amazon jobs.")
            return {"status": "amazon_limit_reached", "url": page.url, "confirmed": False}
        if "result=success" in url_low or any(
            w in body_now
            for w in [
                "application submitted",
                "thank you for applying",
                "we have received your application",
                "you have already applied",
                "already applied to this job",
            ]
        ):
            print(f"Amazon step {step}: Confirmed submission / already applied!")
            return {"status": "applied", "url": page.url, "confirmed": True}

        await page.evaluate("""() => {
            document.querySelectorAll('main select').forEach(sel => {
                const rect = sel.getBoundingClientRect();
                if (rect.width === 0 || rect.height === 0) return;
                if (sel.value && sel.value.trim() !== '') return;
                const qText = (sel.closest('div, fieldset, section, form')?.innerText || '').toLowerCase();
                const opts = Array.from(sel.options).map(o => ({v: o.value, t: o.text.trim(), l: o.text.trim().toLowerCase()}));
                let chosen = null;
                if (opts.some(o => o.l.includes('3 years to less than 4'))) {
                    chosen = opts.find(o => o.l.includes('3 years to less than 4'));
                } else if (opts.some(o => o.l.includes('less than 4 years'))) {
                    chosen = opts.find(o => o.l.includes('less than 4 years'));
                } else if (opts.some(o => o.l.includes('master'))) {
                    chosen = opts.find(o => o.l.includes('master'));
                } else if (opts.some(o => o.l === 'yes') && opts.some(o => o.l === 'no')) {
                    if (qText.includes('sponsor') || qText.includes('visa') || qText.includes('non-compete') || qText.includes('restrictive') || qText.includes('government')) {
                        chosen = opts.find(o => o.l === 'no');
                    } else {
                        chosen = opts.find(o => o.l === 'yes');
                    }
                } else if (opts.some(o => o.l.includes('decline') || o.l.includes('prefer not') || o.l.includes('i do not wish'))) {
                    chosen = opts.find(o => o.l.includes('decline') || o.l.includes('prefer not') || o.l.includes('i do not wish'));
                } else {
                    chosen = opts.find(o => o.v && o.v.trim() !== '');
                }
                if (chosen) {
                    sel.value = chosen.v;
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                }
            });

            const groups = {};
            document.querySelectorAll('main input[type="radio"]').forEach(r => {
                const rect = r.getBoundingClientRect();
                if (rect.width === 0 || rect.height === 0) return;
                const nm = r.name || r.id;
                if (!groups[nm]) groups[nm] = [];
                groups[nm].push(r);
            });
            Object.entries(groups).forEach(([nm, radios]) => {
                if (radios.some(r => r.checked)) return;
                const nmL = nm.toLowerCase();
                let target = null;
                if (nmL.includes('consent')) {
                    target = radios.find(r => (r.id || '').includes('yes')) || radios[0];
                } else if (nmL.includes('government')) {
                    target = radios.find(r => (r.value || '').toUpperCase() === 'NEVER') || radios[0];
                } else if (nmL.includes('military') || nmL.includes('veteran') || nmL.includes('eeo') || nmL.includes('disability')) {
                    target = radios.find(r => (r.value || '').toLowerCase().includes('decline') || (r.value || '').toLowerCase().includes('no') || (r.closest('label')?.innerText || '').toLowerCase().includes('do not wish')) || radios[radios.length - 1];
                } else {
                    target = radios.find(r => (r.value || '').toUpperCase() === 'NO') || radios[0];
                }
                if (target) target.click();
            });

            document.querySelectorAll('main input[type="checkbox"]').forEach(cb => {
                const rect = cb.getBoundingClientRect();
                if (rect.width > 0 && rect.height > 0 && !cb.checked) {
                    cb.click();
                }
            });
        }""")
        await asyncio.sleep(1)

        if resume_pdf and os.path.exists(resume_pdf):
            file_inps = await page.query_selector_all("main input[type='file']")
            for fi in file_inps:
                try:
                    if await fi.is_visible():
                        await fi.set_input_files(resume_pdf)
                        await asyncio.sleep(2)
                        break
                except Exception:
                    pass

        sub_btn = await page.query_selector(
            "main button:has-text('Submit application'):visible, main a:has-text('Submit application'):visible, "
            "main button:has-text('Submit'):visible, main input[type='submit'][value*='Submit' i]:visible"
        )
        if sub_btn and await sub_btn.is_visible():
            txt = (await sub_btn.inner_text() or "").strip()
            if "sign out" not in txt.lower():
                await sub_btn.click()
                await asyncio.sleep(6)
                continue

        conts = await page.query_selector_all(
            "main a.btn-primary:has-text('Save & continue'):visible, "
            "main button.btn-primary:has-text('Save & continue'):visible, "
            "main a.btn-primary:has-text('Continue'):visible, "
            "main button.btn-primary:has-text('Continue'):visible"
        )
        if conts:
            await conts[0].click()
            await asyncio.sleep(3)
        else:
            break

    url_low = page.url.lower()
    body_final = (await page.evaluate("() => (document.body ? document.body.innerText : '')")).lower()
    confirmed = "result=success" in url_low or any(
        w in body_final
        for w in [
            "application submitted",
            "thank you for applying",
            "we have received your application",
            "you have already applied",
            "already applied to this job",
        ]
    )
    return {"status": "applied" if confirmed else "amazon_incomplete", "url": page.url, "confirmed": confirmed}

# ==================== IIMJOBS HANDLER ====================
async def ensure_iimjobs_login(page: Page) -> None:
    if "/login" in page.url or await page.query_selector("button:has-text('Use Password to Login'), input#email-input"):
        login_email = settings.portal_login_email or settings.naukri_email or CANDIDATE["email"]
        login_pass = CANDIDATE["password"]
        if not login_email or not login_pass:
            print("IIMJobs login required — please sign in manually or set PORTAL_LOGIN_EMAIL/PORTAL_LOGIN_PASSWORD in .env")
            return
        print("Logging into IIMJobs using credentials from .env...")
        if "/login" not in page.url:
            await page.goto("https://www.iimjobs.com/login", wait_until="domcontentloaded", timeout=20000)
            await asyncio.sleep(2)
        pwd_mode_btn = await page.query_selector("button:has-text('Use Password to Login')")
        if pwd_mode_btn:
            await pwd_mode_btn.click()
            await asyncio.sleep(1)
        email_inp = await page.query_selector("input#email-input, input[name='email']")
        pwd_inp = await page.query_selector("input#password-input, input[name='password']")
        if email_inp and pwd_inp:
            await email_inp.fill(login_email)
            await pwd_inp.fill(login_pass)
            sub = await page.query_selector("button[type='submit'], button:has-text('Login')")
            if sub:
                await sub.click()
                await asyncio.sleep(4)

async def handle_iimjobs_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    print("Executing IIMJobs Handler...")
    await ensure_iimjobs_login(page)
    if "/j/" not in page.url:
        return {"status": "invalid_iimjobs_url", "url": page.url}

    already = await page.evaluate('''() => {
        const btns = Array.from(document.querySelectorAll('button'));
        return btns.some(b => /^applied$/i.test((b.innerText || '').trim()));
    }''')
    if already:
        print("Job already applied on IIMJobs!")
        return {"status": "applied", "url": page.url, "confirmed": True, "note": "Already applied"}

    body_check = (await page.evaluate("() => (document.body ? document.body.innerText : '')")).lower()
    if "let us know you’re human" in body_check or "let us know you're human" in body_check or "verify you are human" in body_check:
        print("IIMJobs human verification / rate-limit gate encountered; pausing IIMJobs channel without skipping job.")
        return {"status": "rate_limited_gate", "url": page.url, "confirmed": False}

    apply_btn = await page.query_selector("button.MuiButton-containedPrimary:has-text('Apply'):visible, button:has-text('Apply'):visible")
    if not apply_btn:
        return {"status": "no_apply_button", "url": page.url}

    # Check if clicking Apply opens a new tab (external career portal) or navigates to /screening / opens modal
    context = page.context
    pages_before = len(context.pages)
    await apply_btn.click()
    await asyncio.sleep(4)

    if len(context.pages) > pages_before:
        new_page = context.pages[-1]
        await new_page.wait_for_load_state("domcontentloaded", timeout=20000)
        await asyncio.sleep(2)
        ext_url = new_page.url
        ext_plat = detect_platform(ext_url)
        print(f"IIMJobs opened external portal ({ext_plat}): {ext_url}")
        if ext_plat == "greenhouse":
            res = await handle_greenhouse_application(new_page, resume_pdf, job_title)
        elif ext_plat == "lever":
            res = await handle_lever_application(new_page, resume_pdf, job_title)
        elif ext_plat == "ashby":
            res = await handle_ashby_application(new_page, resume_pdf, job_title)
        elif ext_plat == "workday":
            res = await handle_workday_application(new_page, resume_pdf, job_title)
        elif ext_plat == "keka":
            res = await handle_keka_application(new_page, resume_pdf, job_title)
        elif ext_plat == "zoho_recruit":
            res = await handle_zoho_recruit_application(new_page, resume_pdf, job_title)
        elif ext_plat == "pyjamahr":
            res = await handle_pyjamahr_application(new_page, resume_pdf, job_title)
        else:
            res = await handle_universal_career_portal(new_page, resume_pdf, job_title)
        try:
            await new_page.close()
        except Exception:
            pass
        return res

    # Handle IIMJobs /screening full-page form, Audio/Video skip, or modal dialog (up to 4 steps)
    for _step in range(4):
        if "/job/applied" in page.url.lower():
            break
        dialog = await page.query_selector("div[role='dialog']")
        is_screening = "/screening" in page.url.lower()
        if not dialog and not is_screening:
            break

        print(f"Handling IIMJobs screening ({'page' if is_screening else 'modal'}) step {_step + 1}...")

        # Handle "Add Audio/Video Profile" optional step (and any MuiDialog confirmation modal)
        modal_confirm = await page.query_selector(
            "div.MuiDialog-root button:has-text('Skip'):visible, "
            "div.MuiDialog-root button:has-text('Continue'):visible, "
            "div.MuiDialog-root button:has-text('Yes'):visible, "
            "div[role='dialog'] button:has-text('Skip'):visible"
        )
        if modal_confirm and await modal_confirm.is_enabled():
            print("  Confirming Audio/Video skip inside modal dialog...")
            await modal_confirm.click(force=True, timeout=5000)
            await asyncio.sleep(3)
            continue

        skip_av = await page.query_selector("button:has-text('Skip this step'):visible, a:has-text('Skip this step'):visible")
        if skip_av and await skip_av.is_enabled():
            has_mui_overlay = await page.query_selector("div.MuiDialog-root:visible")
            if not has_mui_overlay:
                print("  Skipping optional Audio/Video Profile step...")
                await skip_av.click(timeout=5000)
                await asyncio.sleep(3)
                continue

        if resume_pdf and os.path.exists(resume_pdf):
            f_inp = await (dialog or page).query_selector("input[type='file']")
            if f_inp:
                try:
                    await f_inp.set_input_files(resume_pdf)
                    await asyncio.sleep(2)
                except Exception:
                    pass

        await page.evaluate('''() => {
            const root = document.querySelector('div[role="dialog"]') || document.body;
            const setNative = (el, val) => {
                const proto = el.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
                const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
                if (setter) setter.call(el, val);
                else el.value = val;
                el.dispatchEvent(new Event('input', { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
                el.dispatchEvent(new Event('blur', { bubbles: true }));
            };

            const answerForQuestion = (qText, isNumeric) => {
                const q = (qText || '').toLowerCase();
                if (q.includes('current') && (q.includes('ctc') || q.includes('salary') || q.includes('compensation'))) {
                    return isNumeric ? '19.5' : '19.5 LPA';
                }
                if (q.includes('expected') || q.includes('expecting')) {
                    if (q.includes('ctc') || q.includes('salary') || q.includes('compensation')) {
                        return isNumeric ? '25' : '25 LPA';
                    }
                }
                if (q.includes('notice')) {
                    return isNumeric ? '15' : 'Immediately Available / 15 Days';
                }
                if (q.includes('location') || q.includes('city')) {
                    return isNumeric ? '3' : 'Bengaluru, India (Open to relocate)';
                }
                // Experience questions: pure numbers for <input type="number">
                if (
                    q.includes('strategy') || q.includes('consulting') || q.includes('product') ||
                    q.includes('analytics') || q.includes('sql') || q.includes('python') ||
                    q.includes('operations') || q.includes('growth') || q.includes('program') ||
                    q.includes('project') || q.includes('pricing') || q.includes('gtm') ||
                    q.includes('ecommerce') || q.includes('e-commerce') || q.includes('ai') || q.includes('genai')
                ) {
                    return isNumeric ? '3' : '3 years';
                }
                if (
                    q.includes('m&a') || q.includes('merger') || q.includes('due diligence') ||
                    q.includes('finance') || q.includes('accounting') || q.includes('gaap') ||
                    q.includes('marketing') || q.includes('sales') || q.includes('b2c') || q.includes('b2b')
                ) {
                    return isNumeric ? '2' : '2 years';
                }
                if (q.includes('years') || q.includes('experience')) {
                    return isNumeric ? '2' : '2 years';
                }
                return isNumeric ? '2' : '3 years of relevant strategy, product, analytics, and operations experience.';
            };

            root.querySelectorAll('textarea, input[type="text"], input[type="number"], input:not([type])').forEach(el => {
                const r = el.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) return;
                if (el.disabled || el.readOnly) return;
                if (el.value && el.value.trim()) return;
                const isNum = (el.getAttribute('type') || '').toLowerCase() === 'number';
                const qBlock = el.closest('div')?.parentElement?.innerText || el.placeholder || '';
                const ans = answerForQuestion(qBlock, isNum);
                setNative(el, ans);
            });

            // Click notice-period button if present (prefer Immediately Available -> 0-15 days -> 15 days -> 1 month)
            const noticePriority = ['immediately available', '0-15 days', '7-15 days', '15 days', '1 month'];
            const allBtns = Array.from(root.querySelectorAll('button')).filter(b => {
                const r = b.getBoundingClientRect();
                return r.width > 0 && r.height > 0 && !b.disabled;
            });
            for (const targetTxt of noticePriority) {
                const matchBtn = allBtns.find(b => (b.innerText || '').trim().toLowerCase() === targetTxt);
                if (matchBtn) {
                    matchBtn.click();
                    break;
                }
            }

            // Handle Yes/No question buttons inside question blocks (never click Cancel/Submit here)
            const blocks = Array.from(root.querySelectorAll('div, li, fieldset')).filter(b => {
                const t = (b.innerText || '').trim();
                return t.length > 10 && t.length < 400 && (t.includes('?') || t.includes('*'));
            });
            for (const blk of blocks) {
                const blkTxt = (blk.innerText || '').toLowerCase();
                const ynBtns = Array.from(blk.querySelectorAll('button, label, div[role="radio"]')).filter(el => {
                    const txt = (el.innerText || '').trim().toLowerCase();
                    return txt === 'yes' || txt === 'no';
                });
                if (ynBtns.length >= 2) {
                    const isLivingIn = blkTxt.includes('currently living in');
                    const inBlr = blkTxt.includes('bengaluru') || blkTxt.includes('bangalore');
                    const want = (isLivingIn && !inBlr) ? 'no' : 'yes';
                    const targetBtn = ynBtns.find(el => (el.innerText || '').trim().toLowerCase() === want);
                    if (targetBtn) targetBtn.click();
                }
            }

            // Ensure any unanswered radio group or MUI radiogroup gets a default choice
            const radioNames = new Set(Array.from(root.querySelectorAll('input[type="radio"]')).map(r => r.name).filter(Boolean));
            radioNames.forEach(name => {
                const group = Array.from(root.querySelectorAll(`input[type="radio"][name="${name}"]`));
                if (group.length && !group.some(r => r.checked)) {
                    const lbl = group[0].closest('label') || group[0];
                    lbl.click();
                }
            });
            root.querySelectorAll('[role="radiogroup"]').forEach(rg => {
                const checked = rg.querySelector('[aria-checked="true"], input:checked');
                if (!checked) {
                    const firstOpt = rg.querySelector('label, [role="radio"], input[type="radio"]');
                    if (firstOpt) firstOpt.click();
                }
            });
            root.querySelectorAll('select').forEach(sel => {
                if (!sel.value && sel.options && sel.options.length > 1) {
                    sel.selectedIndex = 1;
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                }
            });
        }''')
        await asyncio.sleep(1.2)
        scope = dialog or page
        # IMPORTANT: Never match "Cancel" (which also has type="submit" on IIMJobs!)
        sub_btn = await scope.query_selector(
            "button:has-text('Submit Application'):visible, "
            "button:has-text('Save & Apply'):visible, "
            "button:has-text('Next'):visible, "
            "button:has-text('Continue'):visible, "
            "button:has-text('Submit'):visible"
        )
        if sub_btn and await sub_btn.is_visible() and await sub_btn.is_enabled():
            await sub_btn.click(timeout=8000)
            await asyncio.sleep(4)
        else:
            break

    confirmed = await page.evaluate('''() => {
        const url = window.location.href.toLowerCase();
        const body = (document.body ? document.body.innerText : '').toLowerCase();
        const btns = Array.from(document.querySelectorAll('button'));
        return url.includes('/job/applied') ||
               btns.some(b => /^applied$/i.test((b.innerText || '').trim())) ||
               body.includes('your application has been submitted') ||
               body.includes('successfully applied') ||
               body.includes('application submitted');
    }''')
    return {"status": "applied" if confirmed else "submitted_pending_verification", "url": page.url, "confirmed": confirmed}

# ==================== WELLFOUND HANDLER ====================
async def handle_wellfound_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    print("Executing Wellfound Handler...")
    await asyncio.sleep(2)
    body_text = await page.evaluate("() => (document.body ? document.body.innerText : '').toLowerCase()")
    if "you've applied" in body_text or "application sent" in body_text or "applied on " in body_text:
        return {"status": "applied", "url": page.url, "confirmed": True, "note": "Already applied"}

    # Check if already has disabled "Applied" button inside main job card (never match sidebar nav span)
    applied_btn = await page.query_selector("main button:has-text('Applied'):disabled")
    if applied_btn and await applied_btn.is_visible():
        btn_txt = (await applied_btn.inner_text()).strip().lower()
        if btn_txt == "applied":
            return {"status": "applied", "url": page.url, "confirmed": True, "note": "Already applied"}

    # Check for external company website apply link
    ext_link = await page.query_selector("a:has-text('Apply on company'), a:has-text('Apply externally')")
    if ext_link and await ext_link.is_visible():
        href = await ext_link.get_attribute("href")
        if href and href.startswith("http") and "wellfound.com" not in href:
            print(f"Wellfound external apply link: {href}")
            await page.goto(href, wait_until="domcontentloaded", timeout=25000)
            await asyncio.sleep(2.5)
            ext_plat = detect_platform(page.url)
            if ext_plat == "greenhouse":
                return await handle_greenhouse_application(page, resume_pdf, job_title)
            elif ext_plat == "ashby":
                return await handle_ashby_application(page, resume_pdf, job_title)
            elif ext_plat == "lever":
                return await handle_lever_application(page, resume_pdf, job_title)
            elif ext_plat == "keka":
                return await handle_keka_application(page, resume_pdf, job_title)
            elif ext_plat == "zoho_recruit":
                return await handle_zoho_recruit_application(page, resume_pdf, job_title)
            elif ext_plat == "pyjamahr":
                return await handle_pyjamahr_application(page, resume_pdf, job_title)
            elif ext_plat == "workday":
                return await handle_workday_application(page, resume_pdf, job_title)
            return await handle_universal_career_portal(page, resume_pdf, job_title)

    # Click Apply / Apply now
    apply_btn = await page.query_selector("button:has-text('Apply now'), button:has-text('Apply')")
    if not apply_btn or not await apply_btn.is_visible():
        return {"status": "no_apply_button", "url": page.url, "confirmed": False}

    await apply_btn.click()
    await asyncio.sleep(2.5)

    # Fill JobApplicationModal form (handling multiple ReactModalPortal roots + location qualification radio/select)
    sub_sel = "[data-test='JobApplicationModal--SubmitButton'], .ReactModalPortal button[type='submit']:has-text('Send application'), .ReactModalPortal button:has-text('Send application')"
    has_modal = await page.query_selector(sub_sel)
    submitted_click = False
    if has_modal:
        # Only click 'relocate_to' (NEVER 'living_in', which overwrites profile current location!) and only for India roles
        modal_txt_low = await page.evaluate("""() => {
            const sub = document.querySelector("[data-test='JobApplicationModal--SubmitButton']");
            const p = (sub && (sub.closest('[role="dialog"]') || sub.closest('.ReactModalPortal'))) || document.body;
            return (p.innerText || '').toLowerCase();
        }""")
        india_cities = ["india", "bengaluru", "bangalore", "mumbai", "delhi", "ncr", "hyderabad", "pune", "gurugram", "gurgaon", "chennai", "noida", "kolkata", "ahmedabad"]
        if any(c in modal_txt_low for c in india_cities):
            reloc_radio = await page.query_selector("input[id*='qualification.location.action--relocate_to']")
            if reloc_radio:
                try:
                    await page.evaluate("el => el.click()", reloc_radio)
                    await asyncio.sleep(0.4)
                except Exception:
                    pass

            loc_inp = await page.query_selector("input[id*='qualification.location.locationId']")
            if loc_inp:
                try:
                    await loc_inp.focus()
                    await asyncio.sleep(0.3)
                    await page.keyboard.press("ArrowDown")
                    await asyncio.sleep(0.4)
                    await page.keyboard.press("Enter")
                    await asyncio.sleep(0.5)
                except Exception:
                    pass

        await page.evaluate("""([jobTitle, cand]) => {
            const sub = document.querySelector("[data-test='JobApplicationModal--SubmitButton']");
            const portal = (sub && (sub.closest('[role="dialog"]') || sub.closest('.ReactModalPortal'))) ||
                           Array.from(document.querySelectorAll('.ReactModalPortal')).find(p => p.innerText && p.innerText.trim().length > 0) ||
                           document.body;
            const setNative = (el, val) => {
                const proto = el.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
                const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
                if (setter) setter.call(el, val);
                else el.value = val;
                el.dispatchEvent(new Event('input', { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
                el.dispatchEvent(new Event('blur', { bubbles: true }));
            };
            const pitch = `Hi team, I am ${cand.full_name} (${cand.current_title} at ${cand.current_company}). ${cand.summary || ''} Excited to contribute to ${jobTitle}.`.trim();
            portal.querySelectorAll('textarea').forEach((ta) => {
                if (ta.value && ta.value.trim().length > 5) return;
                const containerText = (ta.closest('div')?.parentElement?.innerText || '').toLowerCase();
                let ans = pitch;
                if (containerText.includes('salary') || containerText.includes('ctc') || containerText.includes('compensation')) {
                    ans = `Current CTC: ${cand.current_ctc_lpa}; Expected CTC: ${cand.expected_ctc_lpa} (negotiable).`;
                } else if (containerText.includes('notice') || containerText.includes('join') || containerText.includes('when can you start')) {
                    ans = cand.notice_period_text || `${cand.notice_period_days} days notice period.`;
                } else if (containerText.includes('location') || containerText.includes('relocat')) {
                    ans = `Based in ${cand.city || 'India'}; open to onsite, hybrid, or remote.`;
                }
                setNative(ta, ans);
            });
            portal.querySelectorAll('input:not([type]), input[type="text"], input[type="tel"], input[type="email"], input[type="number"], input[type="url"]').forEach(inp => {
                if (inp.disabled || inp.readOnly) return;
                if (inp.id && inp.id.includes('react-select')) return;
                const inpType = (inp.getAttribute('type') || 'text').toLowerCase();
                const labelEl = inp.id ? portal.querySelector(`label[for="${CSS.escape(inp.id)}"]`) : null;
                const container = inp.closest('[class*="field"], [class*="form"], [data-test], fieldset') || inp.closest('div')?.parentElement || inp.closest('div');
                const lbl = [
                    inp.labels?.[0]?.innerText || '',
                    labelEl?.innerText || '',
                    inp.getAttribute('aria-label') || '',
                    inp.closest('label')?.innerText || '',
                    inp.placeholder || '',
                    inp.name || '',
                    inp.id || '',
                    container?.innerText || ''
                ].join(' ').toLowerCase();
                const curVal = (inp.value || '').trim();
                const isPhone = inpType === 'tel' || lbl.includes('phone') || lbl.includes('mobile') || lbl.includes('whatsapp') || lbl.includes('contact number');
                const isLinkedIn = lbl.includes('linkedin');
                const isEmail = inpType === 'email' || lbl.includes('email');

                if (isPhone) {
                    if (!curVal || curVal.length < 7) {
                        const phoneVal = (inp.maxLength === 10 || lbl.includes('10 digit')) ? cand.phone : `${cand.country_code} ${cand.phone}`;
                        setNative(inp, phoneVal);
                    }
                    return;
                }
                if (isLinkedIn) {
                    if (!curVal || !curVal.startsWith('http') || curVal.length < 15) {
                        setNative(inp, cand.linkedin || '');
                    }
                    return;
                }
                if (isEmail) {
                    if (!curVal || !curVal.includes('@')) setNative(inp, cand.email || '');
                    return;
                }
                if (curVal) return;

                if (lbl.includes('website') || lbl.includes('portfolio') || lbl.includes('github') || lbl.includes('url')) setNative(inp, cand.linkedin || '');
                else if (lbl.includes('full name') || lbl.includes('your name')) setNative(inp, cand.full_name || '');
                else if (lbl.includes('first name')) setNative(inp, cand.first_name || '');
                else if (lbl.includes('last name')) setNative(inp, cand.last_name || '');
                else if (lbl.includes('experience') || lbl.includes('years')) setNative(inp, cand.experience_years || '2');
                else if (lbl.includes('notice')) setNative(inp, cand.notice_period_days || '30');
                else if (lbl.includes('salary') || lbl.includes('ctc') || lbl.includes('compensation')) setNative(inp, cand.expected_salary_inr || '');
                else if (lbl.includes('location') || lbl.includes('city')) setNative(inp, cand.city || '');
                else if (inpType === 'number') setNative(inp, cand.experience_years || '2');
            });
            const radioNames = new Set(Array.from(portal.querySelectorAll('input[type="radio"]')).map(r => r.name).filter(Boolean));
            radioNames.forEach(name => {
                const grp = Array.from(portal.querySelectorAll(`input[type="radio"][name="${name}"]`));
                if (grp.length && !grp.some(r => r.checked)) {
                    grp[0].click();
                }
            });
        }""", [job_title, CANDIDATE])
        await asyncio.sleep(0.8)

        submit_btn = await page.query_selector(sub_sel)
        if submit_btn and await submit_btn.is_visible() and await submit_btn.is_enabled():
            await submit_btn.click()
            submitted_click = True
            await asyncio.sleep(3.5)
        elif submit_btn and await submit_btn.is_visible() and not await submit_btn.is_enabled():
            print("Wellfound submit button remained disabled (likely US-only/location qualification gate); marking skipped.")
            return {"status": "no_apply_button", "url": page.url, "confirmed": False, "note": "Wellfound submit disabled"}

    modal_still_open = await page.evaluate("() => !!document.querySelector(\"[data-test='JobApplicationModal--SubmitButton']\")")
    post_text = await page.evaluate("() => (document.body ? document.body.innerText : '').toLowerCase()")
    confirmed = bool(
        submitted_click
        and (
            not modal_still_open
            or any(k in post_text for k in ["application sent", "you've applied", "applied on", "thank you for applying", "undo"])
        )
    )
    return {"status": "applied" if confirmed else "submitted_pending_verification", "url": page.url, "confirmed": confirmed}

# ==================== LINKEDIN DIRECT / EASY APPLY HANDLER ====================
async def handle_linkedin_application(page: Page, resume_pdf: str, job_title: str) -> Dict[str, Any]:
    print("Executing LinkedIn Handler...")
    body_text = await page.evaluate("() => (document.body ? document.body.innerText : '').toLowerCase()")
    if "already applied" in body_text:
        return {"status": "applied", "url": page.url, "confirmed": True, "note": "Already applied"}

    # Check for external apply button or easy apply
    ext_btn = await page.query_selector("a.apply-button, a[data-tracking-control-name*='apply'], button:has-text('Apply on company website')")
    if ext_btn:
        ext_url = await ext_btn.get_attribute("href")
        if ext_url:
            print(f"LinkedIn external redirect URL: {ext_url}")
            await page.goto(ext_url, wait_until="domcontentloaded", timeout=35000)
            await asyncio.sleep(3)
            platform = detect_platform(page.url)
            if platform == "greenhouse":
                return await handle_greenhouse_application(page, resume_pdf, job_title)
            elif platform == "lever":
                return await handle_lever_application(page, resume_pdf, job_title)
            elif platform == "keka":
                return await handle_keka_application(page, resume_pdf, job_title)
            elif platform == "zoho_recruit":
                return await handle_zoho_recruit_application(page, resume_pdf, job_title)
            elif platform == "pyjamahr":
                return await handle_pyjamahr_application(page, resume_pdf, job_title)
            elif platform == "workday":
                return await handle_workday_application(page, resume_pdf, job_title)

    # Check for Easy Apply button
    easy_apply = await page.query_selector("button.jobs-apply-button, button:has-text('Easy Apply')")
    if easy_apply:
        print("Clicking LinkedIn Easy Apply...")
        await easy_apply.click()
        await asyncio.sleep(3)

        # Multi-step modal loop
        for step in range(8):
            # Fill inputs in current modal step
            await page.evaluate('''(cand) => {
                document.querySelectorAll('input, select, textarea').forEach(el => {
                    const label = (el.closest('div.fb-dash-form-element, div')?.querySelector('label')?.innerText || '').toLowerCase();
                    if (el.tagName === 'INPUT' && el.type === 'text') {
                        if (label.includes('phone') || label.includes('mobile')) el.value = cand.phone || '';
                        else if (label.includes('experience') || label.includes('years')) el.value = cand.experience_years || '2';
                        else if (label.includes('notice') || label.includes('days')) el.value = cand.notice_period_days || '30';
                        else if (label.includes('current') && (label.includes('ctc') || label.includes('salary'))) el.value = cand.current_ctc_lpa || '';
                        else if (label.includes('expected') && (label.includes('ctc') || label.includes('salary'))) el.value = cand.expected_ctc_lpa || '';
                        else if (label.includes('city') || label.includes('location')) el.value = cand.city || '';
                        el.dispatchEvent(new Event('input', { bubbles: true }));
                        el.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                });
            }''', CANDIDATE)

            # Upload resume if file input is present
            if resume_pdf and os.path.exists(resume_pdf):
                f_inp = await page.query_selector("input[type='file']")
                if f_inp:
                    try:
                        await f_inp.set_input_files(resume_pdf)
                        await asyncio.sleep(2)
                    except Exception:
                        pass

            # Check next or review or submit
            submit_btn = await page.query_selector("button:has-text('Submit application')")
            if submit_btn:
                print("Clicking Submit application on LinkedIn...")
                await submit_btn.click()
                await asyncio.sleep(5)
                break

            next_btn = await page.query_selector("button:has-text('Next'), button:has-text('Review')")
            if next_btn:
                await next_btn.click()
                await asyncio.sleep(2)
            else:
                break

    body = await page.evaluate("() => (document.body ? document.body.innerText : '').toLowerCase()")
    confirmed = "application sent" in body or "already applied" in body
    return {"status": "applied" if confirmed else "submitted_pending_verification", "url": page.url, "confirmed": confirmed}

# ==================== UNIFIED SINGLE JOB RUNNER ====================
async def run_single_job(job_id: int, browser_context: BrowserContext) -> Dict[str, Any]:
    with get_session() as session:
        job = session.get(Job, job_id)
        if not job:
            return {"error": f"Job {job_id} not found"}
        company = job.company
        title = job.title
        apply_url = job.apply_url or job.url
        desc_text = job.description_text or ""
        sal_max = job.salary_max
        sal_curr = job.salary_currency or ""

    print(f"\n=======================================================")
    print(f"PROCESSING JOB ID {job_id}: {company} — {title}")
    print(f"Initial URL: {apply_url}")

    def _record_skip(reason_str: str):
        try:
            c_conn = sqlite3.connect(DB_PATH, timeout=30.0)
            c_cur = c_conn.cursor()
            c_cur.execute("UPDATE jobs SET status = 'SKIPPED' WHERE id = ?", (job_id,))
            c_conn.commit()
            c_conn.close()
        except Exception as e:
            print(f"Error recording skip for job {job_id}: {e}")

    # 0. Excluded company guard (configured in preferences.yaml / profile.yaml)
    if is_excluded_company(company=company, url=apply_url, title=title):
        reason = f"Excluded company policy ({company})"
        print(f"⛔ SKIPPING JOB {job_id} ({company} - {title}): {reason}")
        _record_skip(reason)
        return {"status": "skipped_excluded_company", "reason": reason}

    # 1. Database level salary filter
    if sal_max and sal_curr and sal_curr.upper() == "INR" and sal_max < 2000000:
        reason = f"Database salary max ({sal_max:,.0f} INR) < 20 Lakhs"
        print(f"⛔ SKIPPING JOB {job_id} ({company} - {title}): {reason}")
        _record_skip(reason)
        return {"status": "skipped_salary_below_20l", "reason": reason}

    if desc_text:
        is_ok, reason = check_salary_eligibility(desc_text, title=title, company=company)
        if not is_ok:
            print(f"⛔ SKIPPING JOB {job_id} ({company} - {title}): Description {reason}")
            _record_skip(reason)
            return {"status": "skipped_salary_below_20l", "reason": reason}

    resume_pdf = resolve_or_create_tailored_resume(job_id)
    print(f"Tailored Resume: {os.path.basename(resume_pdf) if resume_pdf else 'NONE'}")

    page = await browser_context.new_page()
    try:
        try:
            await page.goto(apply_url, wait_until="domcontentloaded", timeout=20000)
            await asyncio.sleep(2)
        except Exception as e:
            print(f"Warning: navigation to {apply_url} error: {e}")

        # 2. Live page DOM excluded company & salary filter
        live_company_hint = await page.evaluate('''() => {
            const compEl = document.querySelector('h1, h2, [class*="company"], [class*="Company"], [data-test="company-name"], .jd-header-comp-name');
            return compEl ? compEl.innerText.slice(0, 200) : '';
        }''')
        if is_excluded_company(company=live_company_hint, url=page.url, title=title):
            reason = f"Excluded company detected on live page ({live_company_hint.strip() or page.url})"
            print(f"⛔ SKIPPING JOB {job_id} ({company} - {title}): {reason}")
            _record_skip(reason)
            return {"status": "skipped_excluded_company", "reason": reason}

        # 2B. Live page DOM salary filter (e.g. Naukri 3.5-4.5 Lacs P.A. in exp-salary-container)
        page_salary_snippet = await page.evaluate('''() => {
            const sal = document.querySelector('[class*="exp-salary-container"], [class*="salary"], [class*="Salary"], .styles_jhc__exp-salary-container__NXsVd, .salary, [class*="compensation"]');
            return sal ? sal.innerText : ((document.body ? document.body.innerText : '').substring(0, 1500));
        }''')
        is_ok, reason = check_salary_eligibility(page_salary_snippet, title=title, company=company)
        if not is_ok:
            print(f"⛔ SKIPPING JOB {job_id} ({company} - {title}): Live Page {reason}")
            _record_skip(reason)
            return {"status": "skipped_salary_below_20l", "reason": reason}

        current_url = page.url
        platform = detect_platform(current_url)

        if platform == "naukri_direct":
            ext_url = await extract_naukri_redirect_url(page)
            if ext_url:
                ext_url = re.sub(r'^http://https?://', 'https://', ext_url)
                print(f"Found external ATS redirect on Naukri: {ext_url}")
                try:
                    await page.goto(ext_url, wait_until="domcontentloaded", timeout=20000)
                    await asyncio.sleep(2)
                    current_url = page.url
                    platform = detect_platform(current_url)
                except Exception as e:
                    print(f"Warning: redirect navigation to {ext_url} error: {e}")

        if any(h in current_url.lower() for h in ("remoteok.com", "jobicy.com", "remotive.com", "weworkremotely.com", "himalayas.app")):
            if "jobicy.com" in current_url.lower():
                jv_btn = await page.query_selector("button.jv-apply-primary, button:has-text('Apply Now')")
                if jv_btn and await jv_btn.is_visible():
                    try:
                        async with page.context.expect_page(timeout=8000) as new_p_info:
                            await jv_btn.click(force=True)
                        new_pg = await new_p_info.value
                        await new_pg.wait_for_load_state("domcontentloaded", timeout=15000)
                        await asyncio.sleep(2)
                        await page.close()
                        page = new_pg
                    except Exception:
                        await asyncio.sleep(3)
                    current_url = page.url
                    platform = detect_platform(current_url)
            else:
                ext_url = await page.evaluate("""() => {
                    const bad = /apps\\.apple\\.com|play\\.google\\.com|twitter\\.com|linkedin\\.com/i;
                    const sels = [
                        "a.action-apply[href*='/l/']", "a[href*='/l/'].button",
                        "a[href*='greenhouse.io']", "a[href*='lever.co']", "a[href*='ashbyhq.com']",
                        "a[href*='myworkdayjobs.com']", "a.apply_button", "a.action-apply",
                        "a[data-test='apply-button']"
                    ];
                    for (const s of sels) {
                        const a = document.querySelector(s);
                        if (a && a.href && !bad.test(a.href)) {
                            return a.href;
                        }
                    }
                    const btns = Array.from(document.querySelectorAll('a'));
                    for (const a of btns) {
                        const t = (a.innerText || '').trim().toLowerCase();
                        if ((t === 'apply' || t.startsWith('apply now') || t.startsWith('apply for')) && a.href && a.href.startsWith('http')) {
                            if (!bad.test(a.href) && a.href !== window.location.href) {
                                return a.href;
                            }
                        }
                    }
                    return null;
                }""")
                if ext_url:
                    print(f"Following Remote Aggregator Apply URL: {ext_url}")
                    try:
                        await page.goto(ext_url, wait_until="domcontentloaded", timeout=20000)
                        await asyncio.sleep(2.5)
                        current_url = page.url
                        if "account/register" in current_url.lower() or "weworkremotely.com/job-seekers/" in current_url.lower():
                            print(f"Remote aggregator login/register wall detected ({current_url}); marking skipped.")
                            conn = sqlite3.connect(DB_PATH, timeout=30.0)
                            conn.execute("UPDATE jobs SET status = 'SKIPPED' WHERE id = ?", (job_id,))
                            conn.commit()
                            conn.close()
                            return {"status": "no_apply_button", "url": current_url, "confirmed": False}
                        platform = detect_platform(current_url)
                    except Exception as e:
                        print(f"Warning: remote redirect navigation error: {e}")

        print(f"Detected Platform: {platform.upper()} (URL: {current_url})")

        result = {}
        if platform == "greenhouse":
            result = await handle_greenhouse_application(page, resume_pdf, title)
        elif platform == "ashby":
            result = await handle_ashby_application(page, resume_pdf, title)
        elif platform == "lever":
            result = await handle_lever_application(page, resume_pdf, title)
        elif platform == "keka":
            result = await handle_keka_application(page, resume_pdf, title)
        elif platform == "zoho_recruit":
            result = await handle_zoho_recruit_application(page, resume_pdf, title)
        elif platform == "pyjamahr":
            result = await handle_pyjamahr_application(page, resume_pdf, title)
        elif platform == "workday":
            result = await handle_workday_application(page, resume_pdf, title)
        elif platform == "naukri_direct":
            result = await handle_naukri_direct_application(page, resume_pdf, title)
        elif platform == "iimjobs":
            result = await handle_iimjobs_application(page, resume_pdf, title)
        elif platform == "amazon_jobs":
            result = await handle_amazon_application(page, resume_pdf, title)
        elif platform == "wellfound":
            result = await handle_wellfound_application(page, resume_pdf, title)
        elif platform == "linkedin_direct":
            result = await handle_linkedin_application(page, resume_pdf, title)
        elif platform == "reczee":
            body = await page.evaluate("() => (document.body ? document.body.innerText : '')")
            if "video" in body.lower():
                print("Reczee has mandatory video gate. Flagging for user.")
                result = {"status": "manual_action_required_video", "url": current_url}
            else:
                result = {"status": "unsupported_reczee_form", "url": current_url}
        else:
            result = await handle_universal_career_portal(page, resume_pdf, title)

        if result.get("confirmed"):
            now_iso = datetime.now(timezone.utc).isoformat()
            conn = sqlite3.connect(DB_PATH, timeout=30.0)
            cur = conn.cursor()
            cur.execute("SELECT id FROM applications WHERE job_id = ?", (job_id,))
            existing = cur.fetchone()
            note_txt = f"Applied via autonomous_{platform}_cdp. Resume: {resume_pdf}"
            if existing:
                cur.execute("""
                    UPDATE applications
                    SET status = 'APPLIED', applied_at = ?, method = 'PORTAL', notes = ?
                    WHERE job_id = ?
                """, (now_iso, note_txt, job_id))
            else:
                cur.execute("""
                    INSERT INTO applications (job_id, method, applied_at, status, notes)
                    VALUES (?, 'PORTAL', ?, 'APPLIED', ?)
                """, (job_id, now_iso, note_txt))
            cur.execute("UPDATE jobs SET status = 'SHORTLISTED' WHERE id = ?", (job_id,))
            conn.commit()
            conn.close()
            print(f"DATABASE UPDATED: Job {job_id} ({company}) marked as APPLIED!")
        elif result.get("status") in ("no_apply_button", "skipped_salary_below_20l", "expired", "skipped_excluded_company"):
            conn = sqlite3.connect(DB_PATH, timeout=30.0)
            conn.execute("UPDATE jobs SET status = 'SKIPPED' WHERE id = ?", (job_id,))
            conn.commit()
            conn.close()

        return result
    except Exception as e:
        print(f"Error processing job {job_id}: {e}")
        try:
            from app.llm.error_recovery import diagnose_and_decide_recovery
            decision = await asyncio.wait_for(
                asyncio.to_thread(
                    diagnose_and_decide_recovery,
                    f"single_job:{job_id}",
                    str(e),
                    "",
                    page.url if page else "",
                    {"job_id": job_id},
                ),
                timeout=22.0,
            )
            print(f"[Gemini Job Error Decision] action={decision.get('action')} | reason={decision.get('reason')}")
            return {"error": str(e), "gemini_decision": decision}
        except Exception:
            return {"error": str(e)}
    finally:
        try:
            await asyncio.wait_for(page.close(), timeout=15.0)
        except Exception:
            pass

async def run_batch(job_ids: List[int]) -> int:
    print(f"Starting Autonomous Batch Run for {len(job_ids)} priority jobs: {job_ids}")
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]

        for idx, job_id in enumerate(job_ids, 1):
            print(f"\n>>> [{idx}/{len(job_ids)}] Running Job {job_id}...")
            res = await run_single_job(job_id, context)
            status = res.get('status')
            print(f"Result for Job {job_id}: {status}")
            if status == "rate_limited_gate":
                print("[IIMJobs Circuit-Breaker] Human verification / rate-limit gate hit — stopping batch immediately.")
                return 43
            if "iimjobs.com" in str(res.get("url", "")).lower():
                await asyncio.sleep(8)
            else:
                await asyncio.sleep(2)
    return 0

if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--all":
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        rows = c.execute("""
            SELECT j.id FROM jobs j
            LEFT JOIN applications a ON j.id = a.job_id
            WHERE (a.status IS NULL OR a.status NOT IN ('applied', 'APPLIED', 'skipped'))
              AND (j.status IS NULL OR j.status NOT IN ('skipped', 'applied', 'APPLIED'))
            ORDER BY j.id DESC
        """).fetchall()
        conn.close()
        all_ids = [r[0] for r in rows]
        print(f"Fetched {len(all_ids)} unapplied jobs from database.")
        sys.exit(asyncio.run(run_batch(all_ids)))
    elif len(sys.argv) > 1:
        ids = [int(x) for x in sys.argv[1:]]
        sys.exit(asyncio.run(run_batch(ids)))
    else:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        rows = c.execute("""
            SELECT j.id FROM jobs j
            LEFT JOIN applications a ON j.id = a.job_id
            WHERE (a.status IS NULL OR a.status NOT IN ('applied', 'APPLIED', 'skipped'))
              AND (j.status IS NULL OR j.status NOT IN ('skipped', 'applied', 'APPLIED'))
            ORDER BY j.id DESC
            LIMIT 15
        """).fetchall()
        conn.close()
        ids = [r[0] for r in rows]
        sys.exit(asyncio.run(run_batch(ids)))
