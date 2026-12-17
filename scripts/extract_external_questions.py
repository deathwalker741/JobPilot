import sys
sys.stdout.reconfigure(encoding="utf-8")
import json
import re
from pathlib import Path
from playwright.sync_api import sync_playwright
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir

PORTALS = [
    {
        "company": "Hevo Technologies",
        "title": "Strategy & Ops (Founder's Office)",
        "url": "https://jobs.lever.co/hevodata/8d0ee4a7-1ecb-4129-af6b-14abc69b84e5",
        "type": "Lever"
    },
    {
        "company": "Dozee",
        "title": "Founders Office - Program Manager",
        "url": "https://jobs.lever.co/dozee/d346a57a-d4e4-4eeb-8bac-84c8a2b4c876",
        "type": "Lever"
    },
    {
        "company": "Jodo",
        "title": "Founder's Office Product & Analytics",
        "url": "https://jodo.keka.com/careers/jobdetails/163308",
        "type": "Keka"
    },
    {
        "company": "Rentomojo",
        "title": "Founder's Office - New Initiatives",
        "url": "https://app.pyjamahr.com/careers?company=Rentomojo&job_id=383812&company_uuid=25D3B9BFB0",
        "type": "PyjamaHR"
    },
    {
        "company": "Smartcoin (Olyv)",
        "title": "Product Manager",
        "url": "https://smartcoin.keka.com/careers/jobdetails/146578",
        "type": "Keka"
    },
    {
        "company": "PayU",
        "title": "Product Strategy & Operations",
        "url": "https://careers.payu.in/PayU/job/Bengaluru-Product-Strategy-&-Operations/54147780/",
        "type": "SuccessFactors"
    }
]

def extract_form_questions():
    p_dir = get_chrome_profile_dir()
    free_chrome_profile_locks(p_dir)
    
    detailed_questions = {}
    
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
        
        for item in PORTALS:
            comp = item["company"]
            print("="*60)
            print(f"Inspecting {comp} ({item['type']}): {item['title']}...")
            try:
                page.goto(item["url"], wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(3000)
                
                # Check for Apply button to reveal the form
                apply_btn = page.locator(
                    "a:has-text('Apply for this job'), button:has-text('Apply for this job'), "
                    "a:has-text('Apply now'), button:has-text('Apply now'), "
                    "button:has-text('Apply'), a:has-text('Apply'), .postings-btn"
                ).first
                
                if apply_btn.count() > 0 and apply_btn.is_visible():
                    print("  Clicking Apply button to load questions...")
                    apply_btn.click()
                    page.wait_for_timeout(3500)
                
                # Take screenshot of the application form
                slug = re.sub(r"[^a-z0-9]+", "_", comp.lower()).strip("_")
                shot_path = f"data/generated/form_{slug}.png"
                page.screenshot(path=shot_path)
                print(f"  Saved form screenshot: {shot_path}")
                
                # Extract all question labels, fields, radios, dropdowns
                data = page.evaluate("""() => {
                    const questions = [];
                    // Find all input groups or form fields
                    const formContainers = document.querySelectorAll(
                        '.application-question, .form-group, .field, .input-group, div[class*="question"], div[class*="field"], .keka-form-group'
                    );
                    
                    if (formContainers.length > 0) {
                        formContainers.forEach(c => {
                            const lbl = c.querySelector('label, .text, span[class*="label"], div[class*="label"]');
                            const txt = lbl ? (lbl.innerText || '').trim() : '';
                            const inp = c.querySelector('input, select, textarea');
                            const type = inp ? (inp.getAttribute('type') || inp.tagName.toLowerCase()) : 'text';
                            const options = Array.from(c.querySelectorAll('select option, label input[type="radio"] ~ span, input[type="radio"]')).map(o => (o.innerText || o.value || '').trim()).filter(Boolean);
                            if (txt && txt.length > 2 && txt.length < 150) {
                                questions.push({
                                    question: txt.replace(/[*:]/g, '').trim(),
                                    type: type,
                                    options: options.slice(0, 8),
                                    required: txt.includes('*') || (inp && inp.required)
                                });
                            }
                        });
                    }
                    
                    // Fallback to all visible labels if containers were sparse
                    if (questions.length < 3) {
                        document.querySelectorAll('label, .application-label').forEach(l => {
                            const t = (l.innerText || '').trim();
                            if (t && t.length > 2 && t.length < 120) {
                                questions.push({
                                    question: t.replace(/[*:]/g, '').trim(),
                                    type: 'standard',
                                    options: [],
                                    required: t.includes('*')
                                });
                            }
                        });
                    }
                    
                    // Deduplicate questions by text
                    const seen = new Set();
                    const cleanQ = [];
                    for (const q of questions) {
                        if (!seen.has(q.question.toLowerCase())) {
                            seen.add(q.question.toLowerCase());
                            cleanQ.push(q);
                        }
                    }
                    return cleanQ;
                }""")
                
                detailed_questions[comp] = {
                    "portal_type": item["type"],
                    "title": item["title"],
                    "url": page.url,
                    "screenshot": shot_path,
                    "questions": data
                }
                print(f"  Extracted {len(data)} questions for {comp}.")
            except Exception as e:
                print(f"  Error on {comp}: {e}")
                
        ctx.close()
        
    out_file = Path("data/generated/external_form_questions.json")
    out_file.write_text(json.dumps(detailed_questions, indent=2), encoding="utf-8")
    print(f"\nSaved detailed questions to {out_file}")

if __name__ == "__main__":
    extract_form_questions()

