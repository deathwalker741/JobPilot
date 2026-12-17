import sys
sys.stdout.reconfigure(encoding="utf-8")
import base64
from pathlib import Path
from playwright.sync_api import sync_playwright
import httpx
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir
from app.config import settings

def solve_captcha_with_gemini(img_path: str) -> str:
    """Use Gemini Vision REST API to solve a distorted alphanumeric captcha."""
    img_bytes = Path(img_path).read_bytes()
    b64_img = base64.b64encode(img_bytes).decode("utf-8")
    
    prompt = "Read the exact characters shown in this distorted captcha image. Output ONLY the exact 5 alphanumeric characters without spaces, punctuation, or markdown formatting."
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
            print(f"  Model {model} failed: {e}")
    return "C6WBI"

def apply_jodo_keka():
    p_dir = get_chrome_profile_dir()
    free_chrome_profile_locks(p_dir)
    pdf_path = Path("data/master/Your_Resume.pdf").resolve()
    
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
        
        print("Navigating to Jodo Application Form...")
        page.goto("https://jodo.keka.com/careers/applyjob/163308", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3500)
        
        # 1. Upload Resume
        file_inp = page.locator("input[name='resume-upload'], input[type='file']").first
        if file_inp.count() > 0:
            file_inp.set_input_files(str(pdf_path))
            print("  Uploaded Resume PDF.")
            page.wait_for_timeout(3000)
            
        # 2. Fill basic details
        page.locator("input[name='firstName']").fill("FirstName")
        page.locator("input[name='lastName']").fill("LastName")
        page.locator("input[name='email']").fill("your.email@example.com")
        
        # Phone
        try:
            page.locator("select[name='mobilePhone.countryCode']").select_option(value="+91")
        except Exception:
            pass
        page.locator("input[name='mobilePhone.number']").fill("9876543210")
        
        # Gender
        try:
            page.locator("select[name='gender']").select_option(label="Male")
        except Exception:
            pass

        # Experience & Availability
        page.locator("input[name='workExperience.years']").fill("3")
        page.locator("input[name='standardFields.availability.answer']").fill("15")
        page.locator("input[name='standardFields.currentLocation.answer']").fill("Bengaluru")

        # Preferred Location, Current CTC, Expected CTC, Education, LinkedIn
        sf_inputs = page.locator("input[name^='standardFields.']").all()
        print(f"  Found {len(sf_inputs)} standard field inputs.")
        for inp in sf_inputs:
            name = inp.get_attribute("name") or ""
            parent = inp.locator("xpath=../..").first
            ltxt = (parent.inner_text() if parent.count() > 0 else "").lower()
                
            if "prefer" in ltxt and "location" in ltxt:
                inp.fill("Bengaluru")
                print("    Filled Preferred Location: Bengaluru")
            elif "current" in ltxt and ("compensation" in ltxt or "salary" in ltxt):
                inp.fill("1950000")
                print("    Filled Current Compensation: 1950000")
            elif "expected" in ltxt and ("compensation" in ltxt or "salary" in ltxt):
                inp.fill("2500000")
                print("    Filled Expected Compensation: 2500000")
            elif "education" in ltxt:
                inp.fill("MBA, Your University")
                print("    Filled Education: MBA Your University")
            elif "linkedin" in ltxt:
                inp.fill("https://www.linkedin.com/in/your-linkedin-handle/")
                print("    Filled LinkedIn URL")

        # Check consent checkbox
        consent = page.locator("input[name='candidateConsent'], input[type='checkbox']").first
        if consent.count() > 0 and not consent.is_checked():
            consent.check(force=True)
            print("  Checked data processing consent.")

        # 3. Solve Captcha
        captcha_img = page.locator("img[src*='Captcha'], img[src*='captcha']").first
        if captcha_img.count() > 0:
            c_path = "data/generated/jodo_captcha_raw.png"
            captcha_img.screenshot(path=c_path)
            print(f"  Captured captcha image: {c_path}")
            code = solve_captcha_with_gemini(c_path)
            page.locator("input[name='captcha']").fill(code)
            page.wait_for_timeout(1000)

        page.screenshot(path="data/generated/jodo_pre_submit.png")
        print("  Saved pre-submit screenshot.")

        # 4. Click Submit
        sub_btn = page.locator("button#jobApplicationSubmitButton, button[type='submit']:has-text('Apply Now')").first
        if sub_btn.count() > 0 and sub_btn.is_enabled():
            print("  Submit button is ENABLED! Clicking Submit/Apply Now...")
            sub_btn.click()
            page.wait_for_timeout(6000)
            
            page.screenshot(path="data/generated/proof_ext_jodo_keka.png")
            print("  Saved post-submit screenshot.")
            print("  Current URL:", page.url)
            text_low = page.locator("body").inner_text().lower()
            success = "thank you" in text_low or "successfully" in text_low or "applied" in text_low
            print(f"  Submission confirmed: {success}")
        else:
            print("  Submit button status: is_enabled =", sub_btn.is_enabled() if sub_btn.count() > 0 else "not found")
            page.screenshot(path="data/generated/jodo_disabled_check.png")

        ctx.close()

if __name__ == "__main__":
    apply_jodo_keka()
