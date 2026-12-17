import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'heaps' in pg.url]
        page = pages[0]
        
        info = await page.evaluate("""() => {
            const titles = Array.from(document.querySelectorAll('.pp-accordion-tab-title'));
            const pmTab = titles.find(t => t.innerText.toLowerCase().includes('program manager'));
            if (!pmTab) return 'no pm tab';
            const contentId = pmTab.getAttribute('aria-controls');
            const contentEl = document.getElementById(contentId);
            if (!contentEl) return 'no contentEl';
            const links = Array.from(contentEl.querySelectorAll('a, button, input[type="submit"]')).map(el => ({
                tag: el.tagName,
                href: el.href,
                text: el.innerText
            }));
            return {
                links: links,
                fullText: contentEl.innerText
            };
        }""")
        print("Links:\n", info.get('links'))
        print("\nFull Text:\n", info.get('fullText'))

if __name__ == '__main__':
    asyncio.run(main())

