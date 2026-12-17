import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]

        # Let's scroll 218: down until India appears
        found = await page.evaluate('''async () => {
            const menu = document.getElementById("218:");
            if (!menu) return "No menu 218:";
            for (let i = 0; i < 10; i++) {
                menu.scrollTop = i * 400;
                menu.dispatchEvent(new Event('scroll'));
                await new Promise(r => setTimeout(r, 400));
                const items = Array.from(menu.querySelectorAll('li, a, span')).filter(el => el.innerText.trim() === 'India');
                if (items.length > 0) {
                    items[0].click();
                    return "Found and clicked India on step " + i;
                }
            }
            return "India not found after scrolling";
        }''')
        print("Scroll result:", found)
        await asyncio.sleep(1)

        val = await page.evaluate('() => document.getElementById("217:_input")?.value')
        print("217:_input is now:", val)

if __name__ == '__main__':
    asyncio.run(inspect())

