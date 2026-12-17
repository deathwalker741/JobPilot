import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]

        # Let's inspect event listeners or attributes on 217:_input
        attrs = await page.evaluate('''() => {
            const inp = document.getElementById("217:_input");
            return {
                onchange: inp.getAttribute('onchange'),
                oninput: inp.getAttribute('oninput'),
                onkeydown: inp.getAttribute('onkeydown'),
                onkeyup: inp.getAttribute('onkeyup'),
                readOnly: inp.readOnly
            };
        }''')
        print("217:_input attrs:", attrs)

        # Let's see what happens if we click 217:_selectButton and check ALL elements in document
        await page.click('[id="217:_selectButton"]')
        await asyncio.sleep(1)

        popups = await page.evaluate('''() => {
            const res = [];
            document.querySelectorAll('[id*="218"], [id*="219"], [id*="220"]').forEach(el => {
                if (el.innerText.trim()) {
                    res.push({
                        id: el.id,
                        tag: el.tagName,
                        cls: el.className,
                        text: el.innerText.substring(0, 100),
                        vis: el.offsetParent !== null
                    });
                }
            });
            return res;
        }''')
        print("Popup 218/219/220 elements:", popups)

if __name__ == '__main__':
    asyncio.run(inspect())
