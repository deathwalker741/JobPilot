import asyncio
import os
import json
from playwright.async_api import async_playwright

async def fill_greenhouse():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]
        print("Page URL:", page.url)

        # 1. Fill basic text fields
        await page.fill('#first_name', 'FirstName')
        await page.fill('#last_name', 'LastName')
        await page.fill('#email', 'your.email@example.com')

        # Country selection / Phone
        country_inp = await page.query_selector('#country')
        if country_inp:
            await country_inp.fill('India')
            await asyncio.sleep(0.5)

        phone_inp = await page.query_selector('#phone')
        if phone_inp:
            await phone_inp.fill('9876543210')

        # LinkedIn & Website
        li_inp = await page.query_selector('#question_35319595003')
        if li_inp:
            await li_inp.fill('https://www.linkedin.com/in/your-linkedin-handle/')

        web_inp = await page.query_selector('#question_35319596003')
        if web_inp:
            await web_inp.fill('https://www.linkedin.com/in/your-linkedin-handle/')

        # 2. Attach tailored resume
        pdf_path = os.path.abspath("data/generated/Your_Tailored_Resume.pdf")
        print(f"Uploading tailored resume: {pdf_path}")
        resume_input = await page.query_selector('input#resume[type="file"]')
        if resume_input:
            await resume_input.set_input_files(pdf_path)
            print("File set on resume input! Waiting 4 seconds...")
            await asyncio.sleep(4)

        # 3. Check values and uploaded filename on page
        status = await page.evaluate('''() => {
            const vals = {};
            document.querySelectorAll('input:not([type="hidden"])').forEach(el => {
                if (el.id || el.name) vals[el.id || el.name] = el.value;
            });
            // check uploaded filename text
            const uploadedText = [];
            document.querySelectorAll('.chosen, .filename, [class*="file"], [class*="upload"]').forEach(el => {
                if (el.innerText && el.innerText.toLowerCase().includes('pdf')) {
                    uploadedText.push(el.innerText.trim());
                }
            });
            vals['__uploaded_files'] = uploadedText;
            return vals;
        }''')
        print("GREENHOUSE FORM STATUS:")
        print(json.dumps(status, indent=2))

if __name__ == '__main__':
    asyncio.run(fill_greenhouse())

