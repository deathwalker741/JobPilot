import asyncio
import json
from playwright.async_api import async_playwright

async def select_exact(page, btn_id, target_text):
    print(f"Selecting exact '{target_text}' for {btn_id}...")
    btn = await page.query_selector(f'[id="{btn_id}"]')
    if not btn:
        print(f"  Button {btn_id} not found!")
        return False
    await btn.click()
    await asyncio.sleep(1)

    selected = await page.evaluate('''(target) => {
        const popups = Array.from(document.querySelectorAll('.globalMenu, .sf-combo-listselect, .sf-list-select, .juicMenu'));
        for (const popup of popups) {
            if (popup.offsetParent !== null) {
                const items = Array.from(popup.querySelectorAll('li, a, div, span')).filter(el => el.children.length === 0 && el.innerText.trim());
                const match = items.find(el => el.innerText.trim() === target);
                if (match) {
                    match.click();
                    return match.innerText.trim();
                }
            }
        }
        return null;
    }''', target_text)

    print(f"  Result: {selected}")
    await asyncio.sleep(0.8)
    return selected is not None

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]

        # 1. Country -> exact "India"
        await select_exact(page, "217:_selectButton", "India")

        # 2. State -> exact "Karnataka"
        await select_exact(page, "228:_selectButton", "Karnataka")

        # 3. Field 299 -> exact "Indian"
        await select_exact(page, "299:_selectButton", "Indian")

        await asyncio.sleep(1)

        # Inspect all form values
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
        print("FINAL FORM SUMMARY:")
        print(json.dumps(status, indent=2))

if __name__ == '__main__':
    asyncio.run(main())

