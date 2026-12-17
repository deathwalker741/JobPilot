import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'heaps' in pg.url]
        page = pages[0]
        
        # Click Program Manager accordion
        res = await page.evaluate("""() => {
            const titles = Array.from(document.querySelectorAll('.pp-accordion-tab-title'));
            const pmTab = titles.find(t => t.innerText.toLowerCase().includes('program manager'));
            if (pmTab) {
                pmTab.click();
                const contentId = pmTab.getAttribute('aria-controls');
                const contentEl = document.getElementById(contentId);
                return {
                    clicked: true,
                    title: pmTab.innerText,
                    contentHTML: contentEl ? contentEl.innerHTML : 'no content element'
                };
            }
            return { clicked: false };
        }""")
        print("Accordion click result:", res['clicked'], res.get('title'))
        print("Content HTML snippet:\n", res.get('contentHTML', '')[:1000])

if __name__ == '__main__':
    asyncio.run(main())

