import asyncio
from playwright.async_api import async_playwright

async def select_sap_dropdown(page, btn_id, target_text):
    await page.click(f'[id="{btn_id}"]')
    await asyncio.sleep(0.5)
    clicked = await page.evaluate('''(target) => {
        const items = Array.from(document.querySelectorAll('.juicMenu li, .sf-list-select li, .juicPopup li, [role="option"]'));
        const match = items.find(el => el.offsetParent !== null && el.innerText.trim().toLowerCase().includes(target.toLowerCase()));
        if (match) {
            match.click();
            return match.innerText.trim();
        }
        return null;
    }''', target_text)
    await asyncio.sleep(0.5)
    return clicked

async def test_dropdowns():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]

        # 1. Select Naukri.com for Details
        res = await select_sap_dropdown(page, "266:_selectButton", "Naukri")
        print("Details selected:", res)

        # 2. Country/Region -> India
        res = await select_sap_dropdown(page, "217:_selectButton", "India")
        print("Country selected:", res)

        # 3. State/Province -> Karnataka
        res = await select_sap_dropdown(page, "228:_selectButton", "Karnataka")
        print("State selected:", res)

        # 4. Notice Period
        # Let's inspect what options notice period has
        await page.click('[id="285:_selectButton"]')
        await asyncio.sleep(0.5)
        np_opts = await page.evaluate('''() => {
            const items = Array.from(document.querySelectorAll('.juicMenu li, .sf-list-select li, .juicPopup li, [role="option"]'));
            return items.filter(el => el.offsetParent !== null).map(el => el.innerText.trim());
        }''')
        print("Notice Period options:", np_opts)
        # Click first option that matches 15 or 30 or immediate or month
        match_np = next((o for o in np_opts if "15" in o or "immediate" in o.lower() or "1 month" in o.lower() or "30" in o), np_opts[1] if len(np_opts) > 1 else None)
        if match_np:
            await page.evaluate('''(m) => {
                const items = Array.from(document.querySelectorAll('.juicMenu li, .sf-list-select li, .juicPopup li, [role="option"]'));
                const target = items.find(el => el.offsetParent !== null && el.innerText.trim() === m);
                if (target) target.click();
            }''', match_np)
            print("Selected notice period:", match_np)

        # 5. Legally authorized to work -> Yes
        res = await select_sap_dropdown(page, "292:_selectButton", "Yes")
        print("Authorized selected:", res)

        # 6. Require sponsorship -> No
        res = await select_sap_dropdown(page, "299:_selectButton", "No")
        print("Sponsorship selected:", res)

        # 7. Worked at PayU in past -> No
        res = await select_sap_dropdown(page, "306:_selectButton", "No")
        print("Worked at PayU selected:", res)

        # 8. Gender -> Male
        res = await select_sap_dropdown(page, "313:_selectButton", "Male")
        print("Gender selected:", res)

if __name__ == '__main__':
    asyncio.run(test_dropdowns())

