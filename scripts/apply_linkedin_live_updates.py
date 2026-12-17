"""Apply live LinkedIn Experience & Profile updates directly to the user's account.
"""

from __future__ import annotations

import time
from playwright.sync_api import sync_playwright
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir

CurrentEmployer_DESC = (
    "• Elevated deliverable quality across $6B+ (₹50,000 Cr) online retail engagements by leading a 3-analyst team "
    "and building pricing and competitive-benchmarking frameworks for Tier-1 clients including Amazon, Flipkart, Meesho, and L’Oréal.\n"
    "• Generated actionable pricing and profitability insights by independently analysing large-scale market and financial data sets in Excel and Power BI.\n"
    "• Enabled faster leadership decision-making by acting as primary point of contact for C-suite stakeholders, translating complex financial and market data into structured strategic recommendations.\n"
    "• Influenced multi-million-dollar investment and prioritization decisions by owning the end-to-end data lifecycle for high-stakes industry reporting, conducting variance analysis and flagging risks."
)

EI_TITLE = "Manager (Founder's Office)"
EI_DESC = (
    "• Generated over ₹2.2 Crore in revenue by planning and executing a year-long strategic program — a 24-page commercial platform and payment gateway across India and the UAE — supported by financial modeling and multi-channel execution.\n"
    "• Automated 80% of identity-query resolution and freed 1 hour of daily support capacity by driving a data/AI process-improvement project for 1 Crore+ users, integrating the ChatGPT API with legacy systems and databases.\n"
    "• Cut client report generation cycle time from 1 week to 10 minutes by redesigning the reporting process using Python and SQL, directly improving data turnaround for leadership decision-making.\n"
    "• Preserved zero client attrition after a program shortfall in the UAE by leading root-cause analysis and driving a cross-functional recovery plan, presenting corrective actions to leadership.\n"
    "• Achieved 90% stakeholder satisfaction at a 4-day executive event by project-managing delivery end-to-end and coordinating cross-functional and cross-geography stakeholders across India, the UAE, and the US."
)

ABOUT_TEXT = (
    "Results-driven Strategy & Management Consultant and MBA from Your University (IDFC First Bank Scholar), with 3+ years of experience across top-tier management consulting (Your Current Company), Founder's Office execution (PreviousEmployer), and commercial market-access strategy.\n\n"
    "Proven track record of driving multi-million-dollar outcomes, advising C-suite leaders and Tier-1 clients (Amazon, Flipkart, Meesho, L’Oréal), and designing quantitative decision frameworks that blend boardroom strategy with rigorous analytical execution.\n\n"
    "🎯 PROVEN IMPACT & TRACK RECORD\n"
    "• Commercial Due Diligence & Sizing: Spearheaded deliverable quality across $6B+ (₹50,000 Cr) online retail engagements at CurrentEmployer; led 3-analyst teams building market-sizing, unit-economics, and pricing frameworks.\n"
    "• Commercial Growth & Revenue: Generated over ₹2.2 Crore in new revenue at PreviousEmployer by architecting and executing a 24-page commercial platform and payment gateway spanning India and the UAE.\n"
    "• GenAI & Operational Scale: Automated 80% of user identity queries for 1 Crore+ users by conceptualizing and integrating ChatGPT API pipelines with legacy database systems, reclaiming hours of daily operational capacity.\n"
    "• Reporting & Turnaround Optimization: Redesigned core business performance reporting using SQL and Python, slashing cycle time from 1 week down to 10 minutes for leadership review.\n"
    "• Global Stakeholder Alignment: Achieved 90% executive satisfaction delivering a multi-day executive conference across India, the UAE, and the US; trusted advisor translating complex models into crisp C-suite recommendations.\n\n"
    "🛠️ CORE COMPETENCIES & TOOLING\n"
    "• Strategy & Advisory: Commercial Due Diligence (CDD), Market Sizing (TAM/SAM/SOM), Competitive Benchmarking, Go-To-Market (GTM) Strategy, Pricing & Profitability Modeling, Unit Economics, Business Case Formulation.\n"
    "• Analytics & Technology Stack: Python, SQL, Power BI, Advanced Financial Modeling (Excel), Tableau, Google Analytics, Generative AI / LLM Integration, JIRA, Bitbucket.\n"
    "• Education: MBA, Your University — IDFC First Bank Scholar (Top 1,000+ applicants), Case Competition Finalist (IIM Bangalore).\n\n"
    "Open to high-impact Associate Consultant, Strategy Manager, and Chief of Staff / Founder's Office opportunities in Bengaluru, Hyderabad, and Mumbai.\n\n"
    "📬 Contact: your.email@example.com | 📱 +91-9876543210"
)


def run_live_updates() -> None:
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

        # ======================================================================
        # 1. Update Your Current Company Description
        # ======================================================================
        print("\n[1/3] Updating Your Current Company Experience Description...", flush=True)
        try:
            url_CurrentEmployer = "https://www.linkedin.com/in/your-linkedin-handle/details/experience/edit/forms/2831031247/"
            page.goto(url_CurrentEmployer, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(3500)
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)

            desc_box = page.locator("[aria-label*='Highlights'], div[role='textbox'], [contenteditable='true']").first
            if desc_box.count() > 0 and desc_box.is_visible():
                desc_box.click()
                page.wait_for_timeout(500)
                # Clear and type text
                page.keyboard.press("Control+A")
                page.keyboard.press("Backspace")
                page.keyboard.insert_text(CurrentEmployer_DESC)
                page.wait_for_timeout(1000)
                print("  Filled CurrentEmployer Experience bullets.", flush=True)

                # Save
                save_btn = page.locator("button:has-text('Save'), footer button:has-text('Save')").first
                if save_btn.count() > 0 and save_btn.is_visible():
                    save_btn.click(timeout=4000)
                    page.wait_for_timeout(4000)
                    print("  Saved CurrentEmployer Experience successfully!", flush=True)
            else:
                print("  Notice: Description textbox not visible on CurrentEmployer form.", flush=True)
        except Exception as e:
            print(f"  Error updating CurrentEmployer: {e}", flush=True)

        # ======================================================================
        # 2. Update PreviousEmployer Title & Description
        # ======================================================================
        print("\n[2/3] Updating PreviousEmployer Title & Description...", flush=True)
        try:
            url_ei = "https://www.linkedin.com/in/your-linkedin-handle/details/experience/edit/forms/2559454300/"
            page.goto(url_ei, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(3500)

            # Update Title
            title_input = page.locator("input[id*='title'], input[name='title']").first
            if title_input.count() > 0:
                title_input.click()
                title_input.fill(EI_TITLE)
                page.wait_for_timeout(500)
                print("  Updated PreviousEmployer title to Manager (Founder's Office).", flush=True)

            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)

            desc_box_ei = page.locator("[aria-label*='Highlights'], div[role='textbox'], [contenteditable='true']").first
            if desc_box_ei.count() > 0 and desc_box_ei.is_visible():
                desc_box_ei.click()
                page.wait_for_timeout(500)
                page.keyboard.press("Control+A")
                page.keyboard.press("Backspace")
                page.keyboard.insert_text(EI_DESC)
                page.wait_for_timeout(1000)
                print("  Filled PreviousEmployer bullets.", flush=True)

                save_btn_ei = page.locator("button:has-text('Save'), footer button:has-text('Save')").first
                if save_btn_ei.count() > 0 and save_btn_ei.is_visible():
                    save_btn_ei.click(timeout=4000)
                    page.wait_for_timeout(4000)
                    print("  Saved PreviousEmployer Experience successfully!", flush=True)
        except Exception as e:
            print(f"  Error updating EI: {e}", flush=True)

        # ======================================================================
        # 3. Update About / Summary Section
        # ======================================================================
        print("\n[3/3] Updating About / Summary Section...", flush=True)
        try:
            url_about = "https://www.linkedin.com/in/your-linkedin-handle/edit/forms/summary/new/"
            page.goto(url_about, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(3500)

            about_ta = page.locator("textarea, [aria-label*='summary'], div[role='textbox']").first
            if about_ta.count() > 0:
                about_ta.click()
                page.wait_for_timeout(500)
                page.keyboard.press("Control+A")
                page.keyboard.press("Backspace")
                page.keyboard.insert_text(ABOUT_TEXT)
                page.wait_for_timeout(1000)
                print("  Filled About section.", flush=True)

                save_btn_about = page.locator("button:has-text('Save'), footer button:has-text('Save')").first
                if save_btn_about.count() > 0 and save_btn_about.is_visible():
                    save_btn_about.click(timeout=4000)
                    page.wait_for_timeout(4000)
                    print("  Saved About section successfully!", flush=True)
        except Exception as e:
            print(f"  Error updating About: {e}", flush=True)

        # ======================================================================
        # Capture Proof Screenshot of updated Experience Section
        # ======================================================================
        print("\nNavigating to public Experience view to verify updates...", flush=True)
        page.goto("https://www.linkedin.com/in/your-linkedin-handle/details/experience/", wait_until="domcontentloaded", timeout=25000)
        page.wait_for_timeout(4000)
        proof_path = "data/generated/linkedin_experience_updated_proof.png"
        page.screenshot(path=proof_path, full_page=False)
        print(f"Proof screenshot captured: {proof_path}", flush=True)

        ctx.close()


if __name__ == "__main__":
    run_live_updates()

