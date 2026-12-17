import asyncio
from playwright.async_api import async_playwright
import sqlite3
from datetime import datetime, timezone

async def submit_drivetrain():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        print("Clicking submit button on Lever...")
        submit_btn = await page.query_selector('#btn-submit, button[type="submit"]')
        if not submit_btn:
            print("Submit button not found!")
            return

        await submit_btn.click()
        print("Clicked submit! Waiting 8 seconds for response...")
        await asyncio.sleep(8)

        print("Current URL after click:", page.url)
        print("Current Title:", await page.title())

        # Check page text for confirmation
        body = await page.evaluate('() => document.body.innerText')
        for phrase in ["Application submitted", "Thank you", "received your application", "Submitted", "Thanks"]:
            if phrase.lower() in body.lower():
                print(f"CONFIRMATION FOUND: '{phrase}'")

        # Check if captcha frame appeared
        captcha_visible = await page.evaluate('''() => {
            const iframes = Array.from(document.querySelectorAll('iframe'));
            for (const f of iframes) {
                if (f.src.includes('hcaptcha') || f.src.includes('arkose')) {
                    const rect = f.getBoundingClientRect();
                    if (rect.width > 50 && rect.height > 50) return true;
                }
            }
            return false;
        }''')
        print("Captcha visible:", captcha_visible)

        # Update database if applied or confirmation found
        if "thanks" in page.url.lower() or "application submitted" in body.lower() or "received your application" in body.lower():
            conn = sqlite3.connect("data/jobpilot.db")
            cur = conn.cursor()
            cur.execute("SELECT id FROM jobs WHERE company LIKE '%Drivetrain%' AND title LIKE '%Program Manager%'")
            job = cur.fetchone()
            if job:
                job_id = job[0]
                now_iso = datetime.now(timezone.utc).isoformat()
                cur.execute("""
                    INSERT INTO applications (job_id, method, applied_at, status, notes)
                    VALUES (?, 'external_ats_lever_cdp', ?, 'applied', 'Applied on Lever via CDP. Tailored resume: data/generated/Your_Tailored_Resume.pdf')
                """, (job_id, now_iso))
                conn.commit()
                print("Database updated: Drivetrain application set to APPLIED!")
            conn.close()

if __name__ == '__main__':
    asyncio.run(submit_drivetrain())

