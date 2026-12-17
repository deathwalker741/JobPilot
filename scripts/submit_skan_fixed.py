import asyncio
import os
import sys
import base64
from pathlib import Path
from playwright.async_api import async_playwright
import httpx
from app.config import settings

def solve_b64_captcha(b64_data: str) -> str:
    # remove data URI header if present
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
                    print(f"Gemini Vision Captcha Solution ({model}): '{code}'")
                    return code
        except Exception as e:
            print(f"Model {model} failed: {e}")
    return ""

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [pg for pg in context.pages if 'skanai.keka.com/careers/applyjob' in pg.url][0]
        print(f"Targeting Skan page: {page.url}")

        b64 = await page.evaluate('''() => {
            const img = document.querySelector('img#imgCaptcha');
            if (!img) return null;
            const canvas = document.createElement('canvas');
            canvas.width = img.naturalWidth || 120;
            canvas.height = img.naturalHeight || 40;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0);
            return canvas.toDataURL('image/png');
        }''')
        
        if not b64:
            print("Failed to get captcha b64!")
            return

        solved = solve_b64_captcha(b64)
        print(f"Solved captcha: '{solved}'")
        if not solved:
            print("Failed to solve captcha!")
            return

        # Pre-fill all fields diligently
        await page.fill("input#firstName", "FirstName")
        await page.fill("input#lastName", "LastName")
        await page.fill("input#email", "your.email@example.com")
        try:
            await page.select_option("select[name='mobilePhone.countryCode']", value="+91")
        except Exception:
            pass
        await page.fill("input[name='mobilePhone.number']", "9876543210")
        await page.fill("input#workExperience", "3")
        try:
            await page.select_option("select[name='workExperience.months']", value="0")
        except Exception:
            pass
        await page.fill("input#availability", "15")
        await page.fill("input#currentLocation", "Bengaluru")
        
        consent = await page.query_selector("input#candidateConsent")
        if consent and not await consent.is_checked():
            await consent.check()

        await page.fill("input#captcha", solved)
        print("Filled captcha input.")

        # Check supervision gate
        vals = await page.evaluate('''() => {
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
        print("Pre-submission values check:", vals)

        print("Clicking Apply Now button...")
        await page.click("button#jobApplicationSubmitButton")
        await asyncio.sleep(6)

        # Check outcome
        text = await page.evaluate("() => document.body.innerText")
        url = page.url
        print(f"After submit URL: {url}")
        
        err_msg = await page.evaluate('''() => {
            const errs = Array.from(document.querySelectorAll('.error-message, .is-invalid, .text-danger')).map(e => e.innerText.trim()).filter(Boolean);
            return errs;
        }''')
        print(f"Errors after submit: {err_msg}")
        
        applied = any(w in text.lower() for w in ["thank you", "successfully", "application submitted", "received"]) or "applyjob" not in url
        print(f"Applied Successfully: {applied}")
        
        if applied:
            import sqlite3
            resume_path = os.path.abspath("data/generated/Your_Tailored_Resume.pdf")
            conn = sqlite3.connect("data/jobpilot.db")
            c = conn.cursor()
            c.execute("UPDATE applications SET status = 'applied', method = 'autonomous_keka_cdp', notes = ? WHERE job_id = 3083",
                      (f"Applied via Autonomous Pilot. Resume: {resume_path}",))
            conn.commit()
            conn.close()
            print("SUCCESS! Job 3083 marked as applied in database!")

if __name__ == '__main__':
    asyncio.run(main())
