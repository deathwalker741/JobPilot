import asyncio
import os
import json
from playwright.async_api import async_playwright

async def fill_drivetrain():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]
        print("Page Title:", await page.title())

        # 1. Attach tailored resume
        pdf_path = os.path.abspath("data/generated/Your_Tailored_Resume.pdf")
        print(f"Uploading tailored resume: {pdf_path}")
        file_input = await page.query_selector('#resume-upload-input')
        if file_input:
            await file_input.set_input_files(pdf_path)
            print("File set on input. Waiting 6 seconds for upload to finish...")
            await asyncio.sleep(6)

        # 2. Fill all candidate fields
        field_mapping = {
            'input[name="name"]': 'Your Name',
            'input[name="email"]': 'your.email@example.com',
            'input[name="phone"]': '+91-9876543210',
            'input[name="org"]': 'Your Current Company',
            'input[name="urls[LinkedIn]"]': 'https://www.linkedin.com/in/your-linkedin-handle/'
        }

        for sel, val in field_mapping.items():
            inp = await page.query_selector(sel)
            if inp:
                await inp.fill(val)
                print(f"Filled {sel} -> {val}")

        # Location field
        loc_inp = await page.query_selector('#location-input')
        if loc_inp:
            await loc_inp.fill("Bengaluru, Karnataka, India")
            await asyncio.sleep(0.5)
            # Check if dropdown suggestion appears
            suggestion = await page.query_selector('.location-suggestion, .tt-suggestion')
            if suggestion:
                await suggestion.click()
            print("Filled Location -> Bengaluru, Karnataka, India")

        await asyncio.sleep(2)

        # 3. Check resume storage ID and all values
        status = await page.evaluate('''() => {
            const vals = {};
            document.querySelectorAll('input:not([type="hidden"]), textarea').forEach(el => {
                if (el.name) vals[el.name] = el.value;
            });
            const storageId = document.querySelector('input[name="resumeStorageId"]')?.value;
            vals['resumeStorageId'] = storageId || 'NOT_POPULATED_YET';
            return vals;
        }''')
        print("FORM STATUS:")
        print(json.dumps(status, indent=2))

        # Check submit button
        submit_btn = await page.query_selector('#btn-submit, button[type="submit"]')
        if submit_btn:
            print("Submit button is present and ready!")

if __name__ == '__main__':
    asyncio.run(fill_drivetrain())

