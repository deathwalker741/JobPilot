import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # Locate the container for 'How Did You Hear About Us?'
    container = pg.locator("label:has-text('How Did You Hear About Us?')").locator("xpath=..")
    print("Container found:", container.count())
    
    # Find the prompt icon or list button inside container
    prompt_icon = container.locator("button, [data-automation-id='promptIcon'], svg, [role='button']").last
    print("Prompt icon found:", prompt_icon.count())
    if prompt_icon.count() > 0:
        print("Clicking prompt icon...")
        prompt_icon.click(force=True)
        pg.wait_for_timeout(1500)
    else:
        # Click the input itself
        container.locator("input").click(force=True)
        pg.wait_for_timeout(1000)
        
    # Check what appeared
    popups = pg.locator("[data-automation-id='promptPopup'], [data-automation-id='menuItem'], [role='listbox'] li, [role='option']").all()
    print("Popup options count:", len(popups))
    for i, pop in enumerate(popups[:15]):
        print(f"  [{i}] {pop.inner_text()}")
        
    # If options appeared, let's click one
    if popups:
        # Prefer Job Boards, LinkedIn, or Corporate Website
        target_pop = None
        for pop in popups:
            txt = pop.inner_text().lower()
            if any(k in txt for k in ["job board", "corporate", "linkedin", "social media", "website"]):
                target_pop = pop
                break
        if not target_pop:
            target_pop = popups[0]
            
        print(f"Clicking option: {target_pop.inner_text()}")
        target_pop.click(force=True)
        pg.wait_for_timeout(1000)
        
        # If it has child options (nested list), click child
        child_popups = pg.locator("[data-automation-id='promptPopup'] [data-automation-id='menuItem'], [role='listbox'] li, [role='option']").all()
        if child_popups and len(child_popups) > 0:
            print("Child options found:", len(child_popups))
            for cp in child_popups[:5]:
                print(f"    Child: {cp.inner_text()}")
            child_popups[0].click(force=True)
            pg.wait_for_timeout(1000)
            
    # Check value
    inp_val = container.locator("input").input_value()
    print(f"Input value after selection: '{inp_val}'")
    
    # Check error
    err = pg.locator("text='The field How Did You Hear About Us? is required'").count()
    print(f"Error still visible: {err > 0}")

