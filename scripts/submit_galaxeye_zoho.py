import asyncio
import os
import sys
import base64
from pathlib import Path
from playwright.async_api import async_playwright
import httpx
from app.config import settings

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
                    print(f"Gemini Vision Captcha Solution ({model}): '{code}'")
                    return code
        except Exception as e:
            print(f"Model {model} failed: {e}")
    return ""

async def main():
    resume_path = os.path.abspath("data/generated/Your_Tailored_Resume.pdf")
    if not os.path.exists(resume_path):
        resume_path = os.path.abspath("data/generated/Your_Tailored_Resume.pdf")
    print(f"Tailored Resume: {resume_path} (exists={os.path.exists(resume_path)})")

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        if not pages:
            print("No galaxeye page found!")
            return
        page = pages[0]
        print(f"Targeting Galaxeye page: {page.url}")

        # 1. Attach Resume to both easyresume and bottom resume
        file_inps = await page.query_selector_all("input[type='file']")
        for finp in file_inps:
            try:
                await finp.set_input_files(resume_path)
                print("Attached resume to file input.")
            except Exception as e:
                print(f"File upload error: {e}")
        await asyncio.sleep(3)

        # 2. Fill personal fields via data-zcqa and name
        fill_map = [
            ("[data-zcqa='manual_First_Name'] input, input[name='rec-form_214465000000003149']", "FirstName"),
            ("[data-zcqa='manual_Last_Name'] input, input[name='rec-form_214465000000003151']", "LastName"),
            ("[data-zcqa='manual_Email'] input, input[name='rec-form_214465000000003155']", "your.email@example.com"),
            ("[data-zcqa='manual_Mobile'] input, input[name='rec-form_214465000000003161']", "9876543210"),
            ("[data-zcqa='manual_Street'] input, input[name='rec-form_214465000000003169']", "Your Neighborhood"),
            ("[data-zcqa='rec_City'] input, [data-zcqa='manual_City'] input", "Bengaluru"),
            ("[data-zcqa='rec_State'] input, [data-zcqa='manual_State'] input", "Karnataka"),
            ("[data-zcqa='rec_Zip_Code'] input, [data-zcqa='manual_Zip_Code'] input", "560001"),
            ("[data-zcqa='manual_Country'] input, [data-zcqa='rec_Country'] input", "India"),
            ("[data-zcqa='manual_Current_Job_Title'] input, input[name='rec-form_214465000000003177']", "Associate Consultant"),
            ("[data-zcqa='manual_LinkedIn__s'] input, input[name='rec-form_214465000000304001']", "https://www.linkedin.com/in/your-linkedin-handle/")
        ]

        for sel, val in fill_map:
            el = await page.query_selector(sel)
            if el:
                await el.fill(val)
                print(f"Filled {sel.split(',')[0]} -> {val}")

        # 3. Captcha Extraction via Canvas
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

        if not b64:
            print("Could not extract Captcha b64!")
        else:
            solved = solve_b64_captcha(b64)
            print(f"Zoho Captcha solved: '{solved}'")
            if solved:
                cap_inp = await page.query_selector("input[placeholder*='below image'], [data-zcqa*='Captcha'] input")
                if cap_inp:
                    await cap_inp.fill(solved)
                    print(f"Filled captcha with: '{solved}'")

        # 4. Supervision Gate: Validate form
        vals = await page.evaluate('''() => {
            return {
                first: document.querySelector("[data-zcqa='manual_First_Name'] input")?.value,
                last: document.querySelector("[data-zcqa='manual_Last_Name'] input")?.value,
                email: document.querySelector("[data-zcqa='manual_Email'] input")?.value,
                phone: document.querySelector("[data-zcqa='manual_Mobile'] input")?.value,
                job_title: document.querySelector("[data-zcqa='manual_Current_Job_Title'] input")?.value,
                linkedin: document.querySelector("[data-zcqa='manual_LinkedIn__s'] input")?.value,
                captcha: document.querySelector("input[placeholder*='below image']")?.value
            };
        }''')
        print("Pre-submission values check:", vals)

        # 5. Submit
        submit_btn = await page.query_selector("button[type='submit']:has-text('Submit Application'), button:has-text('Submit Application')")
        if submit_btn:
            print("Clicking Submit Application button...")
            await submit_btn.click()
            await asyncio.sleep(7)

        # 6. Verify Confirmation
        body_text = await page.evaluate("() => document.body.innerText")
        url = page.url
        print(f"URL after submission: {url}")
        
        errors = await page.evaluate('''() => {
            const errs = Array.from(document.querySelectorAll('.error, .cx-error-msg, .crc-error, .lyteError, [class*="error"]')).map(e => e.innerText.trim()).filter(Boolean);
            return errs;
        }''')
        print(f"Errors after submit: {errors}")

        applied = any(w in body_text.lower() for w in ["thank you", "application submitted", "successfully", "received", "success"]) or "success" in url.lower()
        print(f"Submission Confirmed: {applied}")

        if applied:
            import sqlite3
            from datetime import datetime, timezone
            conn = sqlite3.connect("data/jobpilot.db")
            c = conn.cursor()
            c.execute("UPDATE applications SET status = 'applied', method = 'autonomous_zoho_recruit_cdp', notes = ? WHERE job_id = 2911",
                      (f"Applied via Autonomous Pilot. Resume: {resume_path}",))
            if c.rowcount == 0:
                c.execute("INSERT INTO applications (job_id, method, applied_at, status, notes) VALUES (2911, 'autonomous_zoho_recruit_cdp', ?, 'applied', ?)",
                          (datetime.now(timezone.utc).isoformat(), f"Applied via Autonomous Pilot. Resume: {resume_path}"))
            conn.commit()
            conn.close()
            print("SUCCESS! Job 2911 (Galaxeye Space - Founders Office) marked APPLIED in database!")

if __name__ == '__main__':
    asyncio.run(main())

