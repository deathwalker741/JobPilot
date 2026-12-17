import asyncio
import os
import json
from playwright.async_api import async_playwright

async def fix_lever():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]
        print("Page URL:", page.url)
        print("Page Title:", await page.title())

        # 1. Attach Resume
        pdf_path = os.path.abspath("data/generated/Your_Tailored_Resume.pdf")
        print(f"Setting resume file: {pdf_path}")
        await page.set_input_files('#resume-upload-input', pdf_path)

        # Wait for Lever's async upload to complete and set resumeStorageId
        print("Waiting for resume upload to complete...")
        for attempt in range(15):
            await asyncio.sleep(1)
            storage_id = await page.evaluate('() => document.querySelector("input[name=\'resumeStorageId\']")?.value')
            btn_text = await page.evaluate('() => document.querySelector(".visible-resume-upload")?.innerText.trim()')
            print(f"  [{attempt+1}s] Storage ID: {storage_id} | Button text: {btn_text}")
            if storage_id and len(storage_id) > 10:
                print("  RESUME SUCCESSFULLY UPLOADED AND VERIFIED!")
                break

        # 2. Fill City / Location
        loc_input = await page.query_selector('#location-input')
        if loc_input:
            print("Focusing and typing city 'Bengaluru'...")
            await loc_input.click()
            await loc_input.fill("")
            await page.keyboard.type("Bengaluru", delay=100)
            await asyncio.sleep(1.5)

            # Check suggestions
            suggestions = await page.evaluate('''() => {
                const items = Array.from(document.querySelectorAll('.tt-suggestion, .pac-item, [class*="suggestion"], [class*="dropdown-item"]'));
                return items.map(el => ({ text: el.innerText.trim(), visible: el.offsetParent !== null }));
            }''')
            print("Location suggestions:", suggestions)

            # Click first visible suggestion or press ArrowDown + Enter
            if any(s['visible'] for s in suggestions):
                await page.evaluate('''() => {
                    const items = Array.from(document.querySelectorAll('.tt-suggestion, .pac-item, [class*="suggestion"], [class*="dropdown-item"]'));
                    const first = items.find(el => el.offsetParent !== null);
                    if (first) first.click();
                }''')
                print("Clicked location suggestion!")
            else:
                # Press Enter or ArrowDown
                await page.keyboard.press("ArrowDown")
                await asyncio.sleep(0.5)
                await page.keyboard.press("Enter")
                print("Pressed ArrowDown + Enter for location")

        # 3. Ensure other fields are filled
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
                cur_val = await inp.input_value()
                if cur_val != val:
                    await inp.fill(val)
                    print(f"Updated {sel} -> {val}")

        await asyncio.sleep(1)

        # Inspect final state
        state = await page.evaluate('''() => {
            return {
                resumeBtn: document.querySelector('.visible-resume-upload')?.innerText.trim(),
                resumeStorageId: document.querySelector("input[name='resumeStorageId']")?.value,
                name: document.querySelector('input[name="name"]')?.value,
                email: document.querySelector('input[name="email"]')?.value,
                phone: document.querySelector('input[name="phone"]')?.value,
                location: document.querySelector('#location-input')?.value,
                selectedLocation: document.querySelector('#selected-location')?.value,
                org: document.querySelector('input[name="org"]')?.value,
                linkedin: document.querySelector('input[name="urls[LinkedIn]"]')?.value
            };
        }''')
        print("FINAL LEVER FORM STATE:")
        print(json.dumps(state, indent=2))

if __name__ == '__main__':
    asyncio.run(fix_lever())

