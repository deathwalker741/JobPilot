import sys
sys.stdout.reconfigure(encoding="utf-8")
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = await context.new_page()
        
        url = 'https://www.naukri.com/job-listings-program-manager-kids-gymnastic-center-north-whitefield-bengaluru-talent-corner-hr-services-bengaluru-1-to-6-years-021126007908'
        print(f"Navigating to {url}...")
        await page.goto(url, wait_until="domcontentloaded")
        await asyncio.sleep(3)
        
        btn = await page.query_selector("#apply-button")
        if btn:
            print("Clicking #apply-button...")
            await btn.click()
            print("Waiting for chatbot drawer...")
            await asyncio.sleep(6)
            
            # Loop answering chatbot questions
            for round_idx in range(6):
                send_btn = await page.query_selector("div.sendMsg, .sendMsg")
                if not send_btn or not await send_btn.is_visible():
                    print("No more sendMsg button. Checking if done.")
                    break
                    
                print(f"Chatbot Question Round {round_idx + 1}...")
                
                # Check options and select
                selection = await page.evaluate('''() => {
                    const checkboxes = Array.from(document.querySelectorAll('input.mcc__checkbox, input[type="checkbox"], input[type="radio"]'));
                    let selected = [];
                    // Look for Others, Yes, or Skip
                    const others = document.querySelector('input#Others');
                    const skip = document.querySelector('input#Skip');
                    if (others) {
                        others.click();
                        selected.push('Others');
                    } else if (skip) {
                        skip.click();
                        selected.push('Skip');
                    } else if (checkboxes.length > 0) {
                        checkboxes[0].click();
                        selected.push(checkboxes[0].id || 'first_option');
                    }
                    return selected;
                }''')
                print(f"Selected: {selection}")
                await asyncio.sleep(1)
                
                # Click Save
                print("Clicking .sendMsg (Save)...")
                await page.click("div.sendMsg, .sendMsg")
                await asyncio.sleep(5)
                
            # Check final page text
            body = await page.evaluate("() => document.body.innerText")
            print("Final text snippet (last 500 chars):\n", body[-500:])
            
            applied = any(w in body.lower() for w in ["successfully applied", "application sent", "applied", "already applied"])
            print(f"Submission Confirmed: {applied}")
            
            if applied:
                import sqlite3
                conn = sqlite3.connect("data/jobpilot.db")
                c = conn.cursor()
                c.execute("UPDATE applications SET status = 'applied', method = 'naukri_chatbot_direct' WHERE job_id = 3084")
                if c.rowcount == 0:
                    from datetime import datetime, timezone
                    c.execute("INSERT INTO applications (job_id, method, applied_at, status, notes) VALUES (3084, 'naukri_chatbot_direct', ?, 'applied', 'Applied via Naukri Chatbot')", (datetime.now(timezone.utc).isoformat(),))
                conn.commit()
                conn.close()
                print("Job 3084 marked APPLIED in database!")
                
        await page.close()

if __name__ == '__main__':
    asyncio.run(main())

