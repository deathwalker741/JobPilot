import sys
sys.stdout.reconfigure(encoding="utf-8")
import json
import re
from pathlib import Path
from playwright.sync_api import sync_playwright
from sqlmodel import Session, select
from app.db import get_engine
from app.models import Job
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir

# List of target company names from the failed external list
TARGET_COMPANIES = [
    "Rentomojo",
    "Target",
    "PayU",
    "Smartcoin",
    "Jodo",
    "Hevo Technologies",
    "Dozee",
    "Digantara",
    "ION",
]

def inspect_jobs():
    engine = get_engine()
    selected_jobs = []
    with Session(engine) as session:
        for comp in TARGET_COMPANIES:
            j = session.exec(select(Job).where(Job.company.ilike(f"%{comp}%"), Job.source == "naukri")).first()
            if j:
                selected_jobs.append(j)

    print(f"Found {len(selected_jobs)} candidate external jobs to inspect.")
    
    p_dir = get_chrome_profile_dir()
    free_chrome_profile_locks(p_dir)
    
    results = []
    
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(p_dir),
            channel="chrome",
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1440, "height": 900},
        )
        page = ctx.new_page()
        page.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => undefined });")
        
        for job in selected_jobs:
            print("=" * 60)
            print(f"Opening Naukri Job: {job.company} — {job.title}")
            u = job.apply_url or job.url
            try:
                page.goto(u, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(2500)
                
                # Find apply on company site button
                apply_btn = page.locator("button:has-text('Apply on company site'), a:has-text('Apply on company site')").first
                if apply_btn.count() == 0:
                    apply_btn = page.locator("button:has-text('company site'), a:has-text('company site')").first
                
                if apply_btn.count() == 0:
                    print("  No 'Apply on company site' button found on Naukri page.")
                    continue
                
                print("  Found 'Apply on company site' button. Clicking to open external ATS...")
                ext_page = None
                try:
                    with ctx.expect_page(timeout=8000) as new_page_info:
                        apply_btn.click(force=True)
                    ext_page = new_page_info.value
                    ext_page.wait_for_load_state("domcontentloaded", timeout=20000)
                except Exception:
                    # Maybe it redirected in the same page
                    page.wait_for_timeout(3500)
                    if "naukri.com" not in page.url.lower():
                        ext_page = page
                    else:
                        # Check all open pages
                        if len(ctx.pages) > 1:
                            ext_page = ctx.pages[-1]

                if not ext_page:
                    print("  Could not capture external redirect page.")
                    continue
                
                ext_url = ext_page.url
                print(f"  External ATS URL: {ext_url}")
                ext_page.wait_for_timeout(3500)
                
                # Take screenshot
                slug = re.sub(r"[^a-z0-9]+", "_", job.company.lower()).strip("_")
                shot_path = f"data/generated/ext_portal_{job.id}_{slug}.png"
                try:
                    ext_page.screenshot(path=shot_path)
                    print(f"  Captured screenshot: {shot_path}")
                except Exception:
                    pass
                
                # Extract form elements, input labels, questions, and fields
                form_data = ext_page.evaluate("""() => {
                    const fields = [];
                    // Look for form questions, labels, fieldsets
                    const labels = Array.from(document.querySelectorAll('label, .field-label, .form-label, .question-text, h3, h4, legend, [data-qa*="label"]'));
                    labels.forEach(l => {
                        const txt = (l.innerText || '').trim();
                        if (txt && txt.length > 2 && txt.length < 150) {
                            // Find associated input if any
                            const forId = l.getAttribute('for');
                            let inp = forId ? document.getElementById(forId) : null;
                            if (!inp) {
                                inp = l.querySelector('input, select, textarea');
                            }
                            const inpType = inp ? (inp.getAttribute('type') || inp.tagName.toLowerCase()) : 'text/select';
                            fields.push({
                                label: txt.replace(/[*:]/g, '').trim(),
                                type: inpType,
                                isRequired: txt.includes('*') || (inp && inp.required)
                            });
                        }
                    });
                    
                    // Also find all input placeholders and names
                    const inputs = Array.from(document.querySelectorAll('input:not([type="hidden"]), select, textarea'));
                    const directInputs = [];
                    inputs.forEach(i => {
                        const name = i.getAttribute('name') || '';
                        const ph = i.getAttribute('placeholder') || '';
                        const aria = i.getAttribute('aria-label') || '';
                        const type = i.getAttribute('type') || i.tagName.toLowerCase();
                        if (name || ph || aria) {
                            directInputs.push({name, placeholder: ph, aria, type});
                        }
                    });

                    return {
                        title: document.title,
                        fields: fields.slice(0, 30),
                        inputs: directInputs.slice(0, 30)
                    };
                }""")
                
                job_result = {
                    "company": job.company,
                    "title": job.title,
                    "naukri_url": u,
                    "external_url": ext_url,
                    "page_title": form_data.get("title", ""),
                    "fields": form_data.get("fields", []),
                    "inputs": form_data.get("inputs", []),
                    "screenshot": shot_path
                }
                results.append(job_result)
                print(f"  Found {len(job_result['fields'])} labels and {len(job_result['inputs'])} inputs on external page.")
                
                # Close the extra tab if it was opened
                if ext_page != page:
                    try:
                        ext_page.close()
                    except Exception:
                        pass
            except Exception as e:
                print(f"  Error inspecting job {job.company}: {e}")
                
        ctx.close()
        
    out_file = Path("data/generated/external_jobs_survey.json")
    out_file.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved survey of {len(results)} external portals to {out_file}")

if __name__ == "__main__":
    inspect_jobs()

