import asyncio
from playwright.async_api import async_playwright
import sqlite3
from datetime import datetime, timezone

async def click_real_submit():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        print("Clicking button#btn-submit...")
        await page.click('button#btn-submit')

        print("Waiting 8 seconds for response/captcha...")
        await asyncio.sleep(8)

        print("Current URL:", page.url)
        print("Current Title:", await page.title())

        body = await page.evaluate('() => document.body.innerText')
        for phrase in ["Application submitted", "Thank you", "received your application", "Submitted", "Thanks"]:
            if phrase.lower() in body.lower():
                print(f"CONFIRMATION FOUND: '{phrase}'")

        # Check for captcha iframe
        captcha = await page.evaluate('''() => {
            const iframes = Array.from(document.querySelectorAll('iframe'));
            return iframes.map(f => ({ src: f.src, visible: f.offsetParent !== null }));
        }''')
        print("Captcha iframes:", captcha)

        # If confirmation is found, update database
        if "thanks" in page.url.lower() or any(p in body.lower() for p in ["application submitted", "received your application", "thank you"]):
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
    asyncio.run(click_real_submit())

