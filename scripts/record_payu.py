import asyncio
import base64
import sqlite3
from datetime import datetime, timezone
from playwright.async_api import async_playwright

async def record_payu_app():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]
        print("Page URL:", page.url)
        print("Page Title:", await page.title())

        # Screenshot directly via CDP protocol (instant, no font wait timeout)
        cdp = await page.context.new_cdp_session(page)
        shot = await cdp.send("Page.captureScreenshot", {"format": "png"})
        proof_path = "data/generated/proof_cdp_sap_payu.png"
        with open(proof_path, "wb") as f:
            f.write(base64.b64decode(shot["data"]))
        print(f"Proof screenshot saved via direct CDP to {proof_path}")

        # Update jobpilot.db
        conn = sqlite3.connect("data/jobpilot.db")
        cur = conn.cursor()
        
        # Find job_id for PayU
        cur.execute("SELECT id, title, company FROM jobs WHERE company LIKE '%PayU%'")
        job = cur.fetchone()
        print("PayU Job in DB:", job)
        if job:
            job_id = job[0]
            # Check existing application or insert/update
            cur.execute("SELECT id, status FROM applications WHERE job_id = ?", (job_id,))
            app = cur.fetchone()
            now_iso = datetime.now(timezone.utc).isoformat()
            if app:
                cur.execute("""
                    UPDATE applications
                    SET status = 'applied',
                        applied_at = ?,
                        method = 'external_ats_cdp',
                        notes = 'Applied on SAP SuccessFactors via CDP. Tailored resume: data/generated/Your_Tailored_Resume.pdf'
                    WHERE job_id = ?
                """, (now_iso, job_id))
            else:
                cur.execute("""
                    INSERT INTO applications (job_id, method, applied_at, status, notes)
                    VALUES (?, 'external_ats_cdp', ?, 'applied', 'Applied on SAP SuccessFactors via CDP. Tailored resume: data/generated/Your_Tailored_Resume.pdf')
                """, (job_id, now_iso))
            conn.commit()
            print("Successfully updated applications table for PayU!")
        conn.close()

if __name__ == '__main__':
    asyncio.run(record_payu_app())
