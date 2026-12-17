from playwright.sync_api import sync_playwright
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir

p_dir = get_chrome_profile_dir()
free_chrome_profile_locks(p_dir)

OPTIMIZED_HEADLINE = (
    "Associate Consultant @ Your Current Company | Strategy & Operations | "
    "MBA - Your University | Founder's Office | PE Commercial Due Diligence | GTM & Market Sizing"
)

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(p_dir), channel="chrome", headless=True)
    page = ctx.new_page()
    page.goto("https://www.linkedin.com/in/your-linkedin-handle/edit/intro", wait_until="domcontentloaded", timeout=25000)
    page.wait_for_timeout(3500)

    # Let's inspect all inputs and their values
    inputs = page.locator("input, textarea").all()
    print(f"Total inputs on intro page: {len(inputs)}")
    for idx, inp in enumerate(inputs):
        val = inp.input_value() or ""
        lbl = ""
        try:
            inp_id = inp.get_attribute("id")
            if inp_id:
                lb_el = page.locator(f"label[for='{inp_id}']").first
                if lb_el.count() > 0:
                    lbl = lb_el.inner_text().strip()
        except Exception:
            pass
        print(f"  [{idx}] id={inp.get_attribute('id')} | label='{lbl}' | val='{val[:60]}'")
        if "associate consultant" in val.lower() or "CurrentEmployer" in val.lower() or "headline" in lbl.lower():
            print(f"    --> FOUND HEADLINE INPUT at index {idx}!")
            inp.click()
            inp.fill(OPTIMIZED_HEADLINE)
            page.wait_for_timeout(1000)
            save_btn = page.locator("button:has-text('Save'), footer button:has-text('Save')").first
            if save_btn.count() > 0 and save_btn.is_visible():
                save_btn.click(timeout=4000)
                page.wait_for_timeout(3000)
                print("    --> SUCCESSFULLY SAVED OPTIMIZED HEADLINE ON LINKEDIN!", flush=True)

    ctx.close()

