import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright
from datetime import datetime, timezone
from sqlmodel import Session, select
from app.db import get_engine
from app.models import Application, ApplicationMethod, ApplicationStatus, Job

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    sub_btn = pg.locator("button:has-text('Submit'), [data-automation-id='pageFooterNextButton']").first
    print("Clicking Submit button on Target Workday...")
    pg.eval_on_selector("[data-automation-id='pageFooterNextButton']", "el => el.click()")
    pg.wait_for_timeout(6000)
    
    print("New URL after submit:", pg.url)
    print("New Title:", pg.title())
    body = pg.inner_text("body")
    is_sub = any(w in body.lower() for w in ("congratulations", "thank you", "submitted", "application received", "successfully submitted"))
    print("Submission detected:", is_sub)
    lines = [l.strip() for l in body.split("\n") if l.strip()]
    print("Confirmation snippet:\n", lines[:15])
    
    shot_path = "data/generated/proof_cdp_workday_target.png"
    pg.screenshot(path=shot_path)
    print(f"Captured proof: {shot_path}")
    
    # Sync to DB
    engine = get_engine()
    with Session(engine) as s:
        j = s.exec(select(Job).where(Job.company.ilike("%target%"))).first()
        if j:
            app = s.exec(select(Application).where(Application.job_id == j.id)).first()
            now_utc = datetime.now(timezone.utc)
            if not app:
                app = Application(
                    job_id=j.id,
                    status=ApplicationStatus.APPLIED if is_sub else ApplicationStatus.PREPARED,
                    method=ApplicationMethod.PORTAL,
                    applied_at=now_utc if is_sub else None,
                    notes=f"Target Workday | Status: {'Submitted' if is_sub else 'Review'} | Proof: {shot_path}"
                )
            else:
                app.status = ApplicationStatus.APPLIED if is_sub else ApplicationStatus.PREPARED
                if is_sub:
                    app.applied_at = now_utc
                app.notes = f"Target Workday | Status: {'Submitted' if is_sub else 'Review'} | Proof: {shot_path}"
            s.add(app)
            s.commit()
            print("[✓] Application recorded in database.")

