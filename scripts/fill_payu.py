import asyncio
import json
from playwright.async_api import async_playwright

async def fill_sap_dropdown(page, btn_id, target_text):
    print(f"Selecting '{target_text}' for {btn_id}...")
    btn = await page.query_selector(f'[id="{btn_id}"]')
    if not btn:
        print(f"  Button {btn_id} not found!")
        return False
    await btn.click()
    await asyncio.sleep(0.8)

    selected = await page.evaluate('''(target) => {
        const popups = Array.from(document.querySelectorAll('.globalMenu, .sf-combo-listselect, .sf-list-select, .juicMenu'));
        for (const popup of popups) {
            if (popup.offsetParent !== null) {
                const items = Array.from(popup.querySelectorAll('li, a, div, span')).filter(el => el.children.length === 0 && el.innerText.trim());
                // 1. Strict exact match
                let match = items.find(el => el.innerText.trim() === target);
                // 2. Case-insensitive exact match
                if (!match) {
                    match = items.find(el => el.innerText.trim().toLowerCase() === target.toLowerCase());
                }
                // 3. Fallback contains match ONLY if target is longer than 4 chars
                if (!match && target.length > 4) {
                    match = items.find(el => el.innerText.trim().toLowerCase().includes(target.toLowerCase()));
                }
                if (match) {
                    match.click();
                    return match.innerText.trim();
                }
            }
        }
        return null;
    }''', target_text)

    print(f"  Result: {selected}")
    await asyncio.sleep(0.6)
    return selected is not None

async def fill_and_verify():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]
        print("Attached to:", await page.title())

        # 1. Country/Region -> India
        await fill_sap_dropdown(page, "217:_selectButton", "India")
        await asyncio.sleep(1)

        # 2. State/Province -> Karnataka
        await fill_sap_dropdown(page, "228:_selectButton", "Karnataka")

        # 3. Address fields
        for field_id, val in [
            ("234:_txtFld", "560001"),
            ("238:_txtFld", "Bengaluru"),
            ("242:_txtFld", "Your Neighborhood"),
            ("246:_txtFld", "9876543210")
        ]:
            inp = await page.query_selector(f'[id="{field_id}"]')
            if inp:
                await inp.fill(val)
                print(f"Filled {field_id} with {val}")

        # 4. How did you hear -> Job Posting
        await fill_sap_dropdown(page, "259:_selectButton", "Job Posting")

        # 5. Details -> Job Board: Naukri.com
        await fill_sap_dropdown(page, "266:_selectButton", "Job Board: Naukri.com")

        # 6. Currency -> INR
        curr_sel = await page.query_selector('[id="272:"]')
        if curr_sel:
            await curr_sel.select_option(value="INR")
            print("Selected Currency INR")

        # 7. CTC fields
        for field_id, val in [
            ("276:_txtFld", "1950000"),
            ("280:_txtFld", "2500000")
        ]:
            inp = await page.query_selector(f'[id="{field_id}"]')
            if inp:
                await inp.fill(val)
                print(f"Filled {field_id} with {val}")

        # 8. Notice period -> 2 Weeks
        await fill_sap_dropdown(page, "285:_selectButton", "2 Weeks")

        # 9. Authorized -> Yes
        await fill_sap_dropdown(page, "292:_selectButton", "Yes")

        # 10. Sponsorship -> No
        await fill_sap_dropdown(page, "299:_selectButton", "No")

        # 11. Worked at PayU -> No
        await fill_sap_dropdown(page, "306:_selectButton", "No")

        # 12. Gender -> Male
        await fill_sap_dropdown(page, "313:_selectButton", "Male")

        await asyncio.sleep(1)

        # Verify all form fields
        status = await page.evaluate('''() => {
            const vals = {};
            document.querySelectorAll('input, select').forEach(el => {
                if (el.offsetParent !== null && (el.value || el.id)) {
                    const label = document.querySelector('label[for=\"' + el.id + '\"]') || el.closest('tr')?.querySelector('label') || el.closest('div')?.querySelector('label');
                    const labelText = label ? label.innerText.replace(/\\s+/g, ' ').trim() : el.id;
                    vals[labelText] = el.value;
                }
            });
            return vals;
        }''')
        print("FORM FIELDS SUMMARY:")
        print(json.dumps(status, indent=2))

if __name__ == '__main__':
    asyncio.run(fill_and_verify())
