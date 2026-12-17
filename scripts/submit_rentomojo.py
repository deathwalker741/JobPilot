import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright
from datetime import datetime, timezone
from sqlmodel import Session, select
from app.db import get_engine
from app.models import Application, ApplicationMethod, ApplicationStatus, Job

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = None
    for page in b.contexts[0].pages:
        if "pyjamahr" in page.url.lower() or "rentomojo" in page.url.lower():
            pg = page
            break
            
    if not pg:
        print("Tab not found")
        sys.exit(1)
        
    pg.bring_to_front()
    btn = pg.locator("button:has-text('Submit Application'), button[type='submit']").first
    if btn.count() > 0:
        btn.click()
        print("[✓] Clicked Submit Application on Rentomojo.")
        pg.wait_for_timeout(4000)
        
        body = pg.inner_text("body").lower()
        is_sub = any(w in body for w in ("thank you", "successfully", "submitted", "received", "application submitted"))
        print(f"Submission detected: {is_sub}")
        
        shot_path = "data/generated/proof_cdp_pyjamahr_rentomojo.png"
        pg.screenshot(path=shot_path)
        print(f"Captured proof: {shot_path}")
        
        # Sync to DB
        engine = get_engine()
        with Session(engine) as s:
            j = s.exec(select(Job).where(Job.company.ilike("%rentomojo%"))).first()
            if j:
                app = s.exec(select(Application).where(Application.job_id == j.id)).first()
                now_utc = datetime.now(timezone.utc)
                if not app:
                    app = Application(
                        job_id=j.id,
                        status=ApplicationStatus.APPLIED if is_sub else ApplicationStatus.PREPARED,
                        method=ApplicationMethod.PORTAL,
                        applied_at=now_utc if is_sub else None,
                        notes=f"Rentomojo PyjamaHR | Submitted: {is_sub} | Proof: {shot_path}"
                    )
                else:
                    app.status = ApplicationStatus.APPLIED if is_sub else ApplicationStatus.PREPARED
                    if is_sub:
                        app.applied_at = now_utc
                    app.notes = f"Rentomojo PyjamaHR | Submitted: {is_sub} | Proof: {shot_path}"
                s.add(app)
                s.commit()
                print("[✓] Synced Rentomojo to database.")

