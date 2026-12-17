import sys
sys.stdout.reconfigure(encoding="utf-8")
import base64
from pathlib import Path
from playwright.sync_api import sync_playwright
import httpx
from sqlmodel import Session, select
from app.db import get_engine
from app.models import Application, ApplicationMethod, ApplicationStatus, Job
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir
from app.config import settings

def solve_captcha_with_gemini(img_path: str) -> str:
    """Use Gemini Vision REST API to solve a distorted alphanumeric captcha."""
    img_bytes = Path(img_path).read_bytes()
    b64_img = base64.b64encode(img_bytes).decode("utf-8")
    
    prompt = "Read the exact characters shown in this distorted captcha image. Output ONLY the exact 5 or 6 alphanumeric characters without spaces, punctuation, or markdown formatting."
    for model in ("gemini-flash-lite-latest", "gemini-3.1-flash-lite-preview", "gemini-flash-latest"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "contents": [
                {
                    "parts": [
                        {
                            "inlineData": {
                                "mimeType": "image/png",
                                "data": b64_img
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
                    print(f"  Gemini Vision Captcha Solution ({model}): '{code}'")
                    return code
        except Exception as e:
            pass
    return ""

def apply_keka_url(page, url: str, company: str, title: str):
    pdf_path = Path("data/master/Your_Resume.pdf").resolve()
    print(f"\nNavigating to {company} Application Form ({url})...")
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3500)
    
    # Upload Resume
    file_inp = page.locator("input[name='resume-upload'], input[type='file']").first
    if file_inp.count() > 0:
        file_inp.set_input_files(str(pdf_path))
        print("  Uploaded Resume PDF.")
        page.wait_for_timeout(3000)
        
    # Basic details
    if page.locator("input[name='firstName']").count() > 0:
        page.locator("input[name='firstName']").fill("FirstName")
    if page.locator("input[name='lastName']").count() > 0:
        page.locator("input[name='lastName']").fill("LastName")
    if page.locator("input[name='email']").count() > 0:
        page.locator("input[name='email']").fill("your.email@example.com")
    
    try:
        page.locator("select[name='mobilePhone.countryCode']").select_option(value="+91")
    except Exception:
        pass
    if page.locator("input[name='mobilePhone.number']").count() > 0:
        page.locator("input[name='mobilePhone.number']").fill("9876543210")
    
    try:
        page.locator("select[name='gender']").select_option(label="Male")
    except Exception:
        pass

    if page.locator("input[name='workExperience.years']").count() > 0:
        page.locator("input[name='workExperience.years']").fill("3")
    if page.locator("input[name='standardFields.availability.answer']").count() > 0:
        page.locator("input[name='standardFields.availability.answer']").fill("15")
    if page.locator("input[name='standardFields.currentLocation.answer']").count() > 0:
        page.locator("input[name='standardFields.currentLocation.answer']").fill("Bengaluru")

    if page.locator("input[name='currentSalary.amount'], input#currentSalary").count() > 0:
        page.locator("input[name='currentSalary.amount'], input#currentSalary").fill("1950000")
        print("  Filled Current Salary: 1950000")
    if page.locator("input[name='expectedSalary.amount'], input#expectedSalary").count() > 0:
        page.locator("input[name='expectedSalary.amount'], input#expectedSalary").fill("2500000")
        print("  Filled Expected Salary: 2500000")
        
    # Standard / custom fields
    sf_inputs = page.locator("input[name^='standardFields.'], select[name^='standardFields.'], input[name='experience'], input[name='expectedSalary'], select[name='currentSalary']").all()
    for inp in sf_inputs:
        name = inp.get_attribute("name") or ""
        parent = inp.locator("xpath=../..").first
        ltxt = (parent.inner_text() if parent.count() > 0 else "").lower()
            
        if "prefer" in ltxt and "location" in ltxt:
            inp.fill("Bengaluru")
        elif "current" in ltxt and ("compensation" in ltxt or "salary" in ltxt):
            if inp.evaluate("el => el.tagName") == "SELECT":
                try:
                    inp.select_option(label="INR")
                except Exception:
                    pass
            else:
                inp.fill("1950000")
        elif "expected" in ltxt and ("compensation" in ltxt or "salary" in ltxt):
            inp.fill("2500000")
        elif "education" in ltxt:
            inp.fill("MBA, Your University")
        elif "linkedin" in ltxt:
            inp.fill("https://www.linkedin.com/in/your-linkedin-handle/")
        elif "skills" in ltxt:
            inp.fill("Strategy, Consulting, Product Management, Power BI, SQL, Python")

    # Consent
    consent = page.locator("input[name='candidateConsent'], input[type='checkbox']").first
    if consent.count() > 0 and not consent.is_checked():
        consent.check(force=True)

    # Solve Captcha
    captcha_img = page.locator("img[src*='Captcha'], img[src*='captcha']").first
    if captcha_img.count() > 0:
        c_path = f"data/generated/{company.lower()}_captcha_raw.png"
        captcha_img.screenshot(path=c_path)
        code = solve_captcha_with_gemini(c_path)
        if code:
            page.locator("input[name='captcha']").fill(code)
            page.wait_for_timeout(1000)

    # Click Submit
    sub_btn = page.locator("button#jobApplicationSubmitButton, button[type='submit']:has-text('Apply Now'), button:has-text('Apply Now')").first
    slug = company.lower().replace(" ", "_")
    proof_path = f"data/generated/proof_ext_keka_{slug}.png"
    
    if sub_btn.count() > 0 and sub_btn.is_enabled():
        print(f"  Submit button is ENABLED for {company}! Clicking Submit/Apply Now...")
        sub_btn.click()
        page.wait_for_timeout(6000)
        page.screenshot(path=proof_path)
        print(f"  Saved post-submit screenshot: {proof_path}")
        text_low = page.locator("body").inner_text().lower()
        success = "thank you" in text_low or "successfully" in text_low or "applied" in text_low or "success" in page.url.lower()
        print(f"  Submission confirmed for {company}: {success}")
        return success, proof_path
    else:
        print(f"  Submit button not enabled for {company}. Capturing state...")
        page.screenshot(path=proof_path)
        return False, proof_path

def main():
    p_dir = get_chrome_profile_dir()
    free_chrome_profile_locks(p_dir)
    engine = get_engine()
    
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(p_dir),
            channel="chrome",
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1440, "height": 900},
        )
        page = ctx.new_page()
        page.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => undefined });")
        
        # Apply to Smartcoin
        ok, shot = apply_keka_url(
            page,
            url="https://smartcoin.keka.com/careers/applyjob/146578",
            company="Smartcoin",
            title="Product Manager"
        )
        ctx.close()
        
    with Session(engine) as session:
        j = session.exec(select(Job).where(Job.company.ilike("%Smartcoin%"))).first()
        if j:
            app = session.exec(select(Application).where(Application.job_id == j.id)).first()
            if not app:
                app = Application(
                    job_id=j.id,
                    status=ApplicationStatus.APPLIED,
                    method=ApplicationMethod.PORTAL,
                    notes=f"External Keka Apply (Smartcoin) | Email: your.email@example.com | Proof: {shot} | Submitted: {ok}"
                )
            else:
                app.status = ApplicationStatus.APPLIED if ok else app.status
                app.notes = f"External Keka Apply (Smartcoin) | Email: your.email@example.com | Proof: {shot} | Submitted: {ok}"
            session.add(app)
            session.commit()

if __name__ == "__main__":
    main()
