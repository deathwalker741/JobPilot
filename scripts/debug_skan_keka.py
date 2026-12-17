import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [pg for pg in context.pages if 'skanai.keka.com/careers/applyjob' in pg.url][0]
        
        info = await page.evaluate("""() => {
            const captchaInput = document.querySelector('#captcha');
            let captchaHTML = '';
            if (captchaInput) {
                let p = captchaInput.parentElement;
                while (p && !p.classList.contains('form-group') && !p.classList.contains('row')) {
                    p = p.parentElement;
                }
                captchaHTML = p ? p.outerHTML : captchaInput.parentElement.outerHTML;
            }
            const invalidList = Array.from(document.querySelectorAll('.is-invalid, .text-danger, .error, [class*="error"], span.text-danger')).map(e => ({
                tag: e.tagName,
                cls: e.className,
                txt: e.innerText
            }));
            return {
                captchaHTML,
                invalidList,
                formValues: {
                    firstName: document.querySelector('#firstName')?.value,
                    lastName: document.querySelector('#lastName')?.value,
                    email: document.querySelector('#email')?.value,
                    phone: document.querySelector("input[name='mobilePhone.number']")?.value,
                    exp: document.querySelector('#workExperience')?.value,
                    avail: document.querySelector('#availability')?.value,
                    loc: document.querySelector('#currentLocation')?.value,
                    captcha: document.querySelector('#captcha')?.value,
                    resume: document.querySelector('#resume')?.value
                }
            };
        }""")
        print("Captcha HTML:\n", info["captchaHTML"])
        print("\nInvalid Elements:\n", info["invalidList"])
        print("\nForm Values:\n", info["formValues"])
        
        await page.screenshot(path="data/master/skan_debug.png", full_page=True)
        print("Saved debug screenshot to data/master/skan_debug.png")

if __name__ == '__main__':
    asyncio.run(main())

