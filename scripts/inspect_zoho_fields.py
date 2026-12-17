import asyncio
import json
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        page = pages[0]
        
        fields = await page.evaluate("""() => {
            const results = [];
            document.querySelectorAll('lyte-field, .form-group, .cx-form-group, tr, [class*="field"]').forEach(c => {
                const lbl = c.querySelector('label, [class*="label"], .cx-field-label');
                const inp = c.querySelector('input:not([type="hidden"]), select, textarea, lyte-input, lyte-dropdown');
                if (lbl && inp) {
                    results.push({
                        label: lbl.innerText.replace(/\\n/g, ' ').trim(),
                        tag: inp.tagName,
                        id: inp.id,
                        name: inp.getAttribute('name') || '',
                        type: inp.getAttribute('type') || '',
                        placeholder: inp.getAttribute('placeholder') || ''
                    });
                }
            });
            return results;
        }""")
        print(f"Detected {len(fields)} labeled fields:")
        for idx, f in enumerate(fields):
            print(f"[{idx}] Label: '{f['label']}' | Tag: {f['tag']} | Name: '{f['name']}' | Type: '{f['type']}' | ID: '{f['id']}' | Placeholder: '{f['placeholder']}'")

        # Check captcha image
        captcha_info = await page.evaluate("""() => {
            const cImg = document.querySelector('img[src*="captcha"], img[id*="captcha"], .captcha-img, [class*="captcha"] img');
            return {
                imgFound: !!cImg,
                src: cImg ? cImg.src : null,
                id: cImg ? cImg.id : null,
                cls: cImg ? cImg.className : null
            };
        }""")
        print("\nCaptcha Info:", captcha_info)

if __name__ == '__main__':
    asyncio.run(main())

