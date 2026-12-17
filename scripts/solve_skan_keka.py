import asyncio
import os
import sys
import base64
from pathlib import Path
from playwright.async_api import async_playwright
import httpx
from app.config import settings

def solve_captcha_with_gemini(img_path: str) -> str:
    img_bytes = Path(img_path).read_bytes()
    b64_img = base64.b64encode(img_bytes).decode("utf-8")
    
    prompt = "Read the exact characters shown in this distorted captcha image. Output ONLY the exact 5 alphanumeric characters without spaces, punctuation, or markdown formatting."
    for model in ("gemini-flash-lite-latest", "gemini-2.5-flash", "gemini-flash-latest"):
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
                    print(f"Gemini Vision Captcha Solution ({model}): '{code}'")
                    return code
        except Exception as e:
            print(f"Model {model} failed: {e}")
    return ""

async def main():
    resume_path = os.path.abspath("data/generated/Your_Tailored_Resume.pdf")
    print(f"Tailored Resume: {resume_path} (exists={os.path.exists(resume_path)})")

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'skanai.keka.com/careers/applyjob' in pg.url]
        if not pages:
            print("No Skan applyjob tab found!")
            return
        page = pages[0]
        print(f"Targeting Skan page: {page.url}")

        # 1. Attach Resume
        file_inp = await page.query_selector("input#resume-upload, input[type='file']")
        if file_inp:
            await file_inp.set_input_files(resume_path)
            print("Uploaded tailored resume PDF.")
            await asyncio.sleep(3)

        # 2. Fill Fields
        await page.fill("input#firstName", "FirstName")
        await page.fill("input#lastName", "LastName")
        await page.fill("input#email", "your.email@example.com")

        # Select Country code
        try:
            await page.select_option("select[name='mobilePhone.countryCode']", value="+91")
            print("Selected +91 country code")
        except Exception as e:
            print(f"Country code select error: {e}")

        await page.fill("input[name='mobilePhone.number']", "9876543210")
        await page.fill("input#workExperience", "3")
        try:
            await page.select_option("select[name='workExperience.months']", value="0")
        except Exception:
            pass

        await page.fill("input#availability", "15")
        await page.fill("input#currentLocation", "Bengaluru")

        # Check candidateConsent
        consent = await page.query_selector("input#candidateConsent")
        if consent:
            is_checked = await consent.is_checked()
            if not is_checked:
                await consent.check()
                print("Checked candidate consent.")

        # Solve Captcha
        captcha_el = await page.query_selector("canvas, img[src*='captcha'], [id*='captcha-canvas'], canvas.captcha-canvas")
        if not captcha_el:
            captcha_el = await page.query_selector("canvas")
        
        if captcha_el:
            shot_path = "data/master/skan_captcha.png"
            await captcha_el.screenshot(path=shot_path)
            print(f"Captured captcha screenshot to {shot_path}")
            solved = solve_captcha_with_gemini(shot_path)
            if solved:
                await page.fill("input#captcha", solved)
                print(f"Filled captcha with: '{solved}'")
        else:
            print("No captcha element found!")

        # Supervision Gate: Check for errors
        errors = await page.evaluate('''() => {
            const errs = [];
            document.querySelectorAll('.error, .text-danger, .invalid-feedback, .is-invalid').forEach(el => {
                if (el.offsetParent !== null && el.innerText.trim()) {
                    errs.push(el.innerText.trim());
                }
            });
            return errs;
        }''')
        print(f"Supervision Gate Errors: {errors}")

        # Check input values
        values = await page.evaluate('''() => {
            return {
                firstName: document.querySelector('#firstName')?.value,
                lastName: document.querySelector('#lastName')?.value,
                email: document.querySelector('#email')?.value,
                phone: document.querySelector("input[name='mobilePhone.number']")?.value,
                exp: document.querySelector('#workExperience')?.value,
                avail: document.querySelector('#availability')?.value,
                loc: document.querySelector('#currentLocation')?.value,
                captcha: document.querySelector('#captcha')?.value,
                consent: document.querySelector('#candidateConsent')?.checked
            };
        }''')
        print("Filled values check:", values)

        # Click submit
        submit_btn = await page.query_selector("button#jobApplicationSubmitButton")
        if submit_btn:
            print("Clicking Apply Now button...")
            await submit_btn.click()
            await asyncio.sleep(6)

        # Check result
        body = await page.evaluate('() => document.body.innerText')
        current_url = page.url
        print(f"Current URL: {current_url}")
        success = any(w in body.lower() for w in ["thank you", "application submitted", "received", "successfully", "job opening"])
        print(f"Submission Confirmed: {success}")
        if success:
            import sqlite3
            conn = sqlite3.connect("data/jobpilot.db")
            c = conn.cursor()
            c.execute("UPDATE applications SET status = 'applied', method = 'autonomous_keka_cdp', notes = ? WHERE job_id = 3083", 
                      (f"Applied via Autonomous Pilot. Resume: {resume_path}",))
            if c.rowcount == 0:
                from datetime import datetime, timezone
                c.execute("INSERT INTO applications (job_id, method, applied_at, status, notes) VALUES (3083, 'autonomous_keka_cdp', ?, 'applied', ?)",
                          (datetime.now(timezone.utc).isoformat(), f"Applied via Autonomous Pilot. Resume: {resume_path}"))
            conn.commit()
            conn.close()
            print("Job 3083 (Skan - Program Manager) marked APPLIED in database!")

if __name__ == '__main__':
    asyncio.run(main())

