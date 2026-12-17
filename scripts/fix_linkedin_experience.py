import sys
sys.stdout.reconfigure(encoding='utf-8')
from pathlib import Path
from playwright.sync_api import sync_playwright
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir

CurrentEmployer_DESC = (
    "• Elevated deliverable quality across $6B+ (₹50,000 Cr) online retail engagements by leading a 3-analyst team "
    "and building pricing and competitive-benchmarking frameworks for Tier-1 clients including Amazon, Flipkart, Meesho, and L’Oréal.\n"
    "• Generated actionable pricing and profitability insights by independently analysing large-scale market and financial data sets in Excel and Power BI.\n"
    "• Enabled faster leadership decision-making by acting as primary point of contact for C-suite stakeholders, translating complex financial and market data into structured strategic recommendations.\n"
    "• Influenced multi-million-dollar investment and prioritization decisions by owning the end-to-end data lifecycle for high-stakes industry reporting, conducting variance analysis and flagging risks."
)

def main():
    p_dir = get_chrome_profile_dir()
    free_chrome_profile_locks(p_dir)
    
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(p_dir),
            channel="chrome",
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            viewport={"width": 1440, "height": 900},
        )
        page = ctx.new_page()
        print("Navigating to Experience details page...")
        page.goto("https://www.linkedin.com/in/your-linkedin-handle/details/experience/", wait_until="domcontentloaded")
        page.wait_for_timeout(4000)
        
        # Take a screenshot to see current state
        page.screenshot(path="data/generated/before_fix_exp.png")
        print("Saved before_fix_exp.png")
        
        # Find all edit buttons
        # In LinkedIn, each experience entry has an edit button like 'Edit experience Associate Consultant at Your Current Company'
        edit_buttons = page.locator("a[href*='edit/forms'], button[aria-label*='Edit']").all()
        print(f"Found {len(edit_buttons)} potential edit buttons/links:")
        
        CurrentEmployer_edit_url = None
        for i, el in enumerate(edit_buttons):
            aria = el.get_attribute("aria-label") or ""
            href = el.get_attribute("href") or ""
            text = el.inner_text().strip()
            print(f"[{i}] aria='{aria}' | href='{href}' | text='{text}'")
            if "CurrentEmployer" in aria.lower() or "associate consultant" in aria.lower():
                CurrentEmployer_edit_url = href if href else None
                if not CurrentEmployer_edit_url and el.is_visible():
                    print("Clicking CurrentEmployer edit button directly...")
                    el.click()
                    page.wait_for_timeout(3000)
                    break

        if not CurrentEmployer_edit_url and "edit/forms" not in page.url:
            # Let's see all links on the page containing edit
            all_links = page.locator("a").all()
            for l in all_links:
                h = l.get_attribute("href") or ""
                a = l.get_attribute("aria-label") or ""
                if "edit/forms" in h and ("CurrentEmployer" in a.lower() or "consultant" in a.lower() or "edit" in a.lower()):
                    print(f"Matching edit link found: href={h}, aria={a}")
                    CurrentEmployer_edit_url = h
                    break

        if CurrentEmployer_edit_url:
            if not CurrentEmployer_edit_url.startswith("http"):
                CurrentEmployer_edit_url = "https://www.linkedin.com" + CurrentEmployer_edit_url
            print(f"Navigating to CurrentEmployer edit form: {CurrentEmployer_edit_url}")
            page.goto(CurrentEmployer_edit_url, wait_until="domcontentloaded")
            page.wait_for_timeout(4000)
        
        print("Current page URL:", page.url)
        page.screenshot(path="data/generated/in_edit_form.png")
        
        # Now find the Description field
        # Look for textarea, or div[role='textbox'], or [aria-label*='Description'], or [id*='description']
        print("Looking for description field...")
        desc_locator = page.locator(
            "textarea[id*='description'], textarea[name*='description'], "
            "div[role='textbox'][aria-label*='Description'], div[role='textbox'], "
            "div[contenteditable='true']"
        )
        count = desc_locator.count()
        print(f"Found {count} candidate description fields.")
        
        desc_box = None
        for idx in range(count):
            cand = desc_locator.nth(idx)
            aria = cand.get_attribute("aria-label") or ""
            c_id = cand.get_attribute("id") or ""
            tag = cand.evaluate("el => el.tagName")
            print(f"  Field [{idx}]: tag={tag}, id={c_id}, aria={aria}, visible={cand.is_visible()}")
            if "description" in aria.lower() or "description" in c_id.lower() or idx == 0:
                desc_box = cand
                if "description" in aria.lower() or "description" in c_id.lower():
                    break
        
        if desc_box and desc_box.is_visible():
            print("Focusing and typing CurrentEmployer description...")
            desc_box.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            desc_box.click()
            page.wait_for_timeout(500)
            page.keyboard.press("Control+A")
            page.keyboard.press("Backspace")
            page.wait_for_timeout(300)
            page.keyboard.insert_text(CurrentEmployer_DESC)
            page.wait_for_timeout(1000)
            print("Description inserted. Checking content:")
            current_val = desc_box.evaluate("el => el.innerText || el.value")
            print("First 100 chars:", repr(current_val[:100]))
            
            # Find Save button
            save_btn = page.locator("button:has-text('Save'), footer button:has-text('Save'), button.artdeco-button--primary").first
            if save_btn.count() > 0 and save_btn.is_visible():
                print("Clicking Save button...")
                save_btn.click()
                page.wait_for_timeout(5000)
                print("Save clicked! Current URL:", page.url)
            else:
                print("Save button not found or not visible!")
        else:
            print("Description box not found or not visible!")
            
        # Verify by returning to profile experience section
        print("Verifying live profile experience section...")
        page.goto("https://www.linkedin.com/in/your-linkedin-handle/", wait_until="domcontentloaded")
        page.wait_for_timeout(4000)
        page.evaluate("window.scrollTo(0, 1000)")
        page.wait_for_timeout(2000)
        page.screenshot(path="data/generated/linkedin_experience_verified_final.png")
        print("Saved data/generated/linkedin_experience_verified_final.png")
        
        ctx.close()

if __name__ == "__main__":
    main()
