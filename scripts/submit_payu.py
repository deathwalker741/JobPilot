import asyncio
from playwright.async_api import async_playwright
import sqlite3
from datetime import datetime

async def submit_payu():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]
        print("Submitting on page:", await page.title())

        # Click the Apply button
        apply_btn = await page.query_selector('[id="320:_submitBtn"]')
        if not apply_btn:
            print("Apply button not found!")
            return

        print("Clicking Apply button...")
        await apply_btn.click()

        # Wait for page response / navigation / confirmation message
        print("Waiting 10 seconds for submission to process...")
        await asyncio.sleep(10)

        # Check page URL and title after clicking
        print("Page URL:", page.url)
        print("Page Title:", await page.title())

        # Check for confirmation or success text
        page_text = await page.evaluate('() => document.body.innerText')
        for phrase in ["Thank you for applying", "Application Submitted", "applied", "success", "Your application has been received", "Application Status"]:
            if phrase.lower() in page_text.lower():
                print(f"CONFIRMATION PHRASE FOUND: '{phrase}'")

        # Capture proof screenshot
        proof_path = "data/generated/proof_cdp_sap_payu.png"
        await page.screenshot(path=proof_path, full_page=False)
        print(f"Proof screenshot saved to {proof_path}")

        # Update local database
        conn = sqlite3.connect("data/jobs.db")
        cur = conn.cursor()
        cur.execute("""
            UPDATE applications
            SET status = 'APPLIED',
                applied_at = ?,
                external_ats_platform = 'SAP SuccessFactors',
                resume_tailored_pdf = 'data/generated/Your_Tailored_Resume.pdf'
            WHERE company LIKE '%PayU%'
        """, (datetime.utcnow().isoformat(),))
        conn.commit()
        print(f"Database updated. Rows affected: {cur.rowcount}")
        conn.close()

if __name__ == '__main__':
    asyncio.run(submit_payu())

