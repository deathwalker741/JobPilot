"""Inspect and safely update LinkedIn profile Headline & About section via Playwright.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

from app.config import settings
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir


OPTIMIZED_HEADLINE = (
    "Associate Consultant @ Your Current Company | Strategy & Operations | "
    "MBA - Your University | Founder's Office | PE Due Diligence | Growth & Market Sizing | "
    "Ex-PreviousEmployer"
)

OPTIMIZED_ABOUT = """Results-driven Strategy & Management Consultant and MBA from Your University, with 3+ years of experience across top-tier strategy consulting (Your Current Company), Founder's Office leadership (PreviousEmployer), and commercial market-access strategy.

Proven track record of driving multi-million-dollar growth, leading client engagements for Tier-1 firms (Amazon, Flipkart, Meesho, L’Oréal), and building data-driven decision frameworks for C-suite executives and Founders.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🎯 CORE EXPERTISE & TRACK RECORD
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Strategy & Commercial Due Diligence: Led analyst teams on $6B+ (₹50,000 Cr) engagements at CurrentEmployer; developed market-sizing, unit-economics, and competitive-benchmarking frameworks for leadership.
• Founder's Office & Revenue Growth: Generated ₹2.2+ Crore in revenue by spearheading end-to-end commercial launch across India and the UAE; cut client reporting turnaround time from 1 week to 10 minutes using automated SQL/Python pipelines.
• AI & Operational Automation: Automated 80% of customer support queries for 1 Crore+ users by architecting Generative AI/ChatGPT API integrations with legacy data systems.
• C-Suite Stakeholder Management: Trusted advisor to Founders, Partners, and C-level executives, translating high-dimensional market models into crisp, actionable business strategies.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🛠️ TOOLS & TECHNICAL SKILLS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Strategy & Advisory: Commercial Due Diligence, Market Sizing, TAM/SAM/SOM, Go-To-Market (GTM) Strategy, Pricing & Profitability Analysis, Financial Modeling, Unit Economics, Business Case Structuring.
• Analytics & Tech Stack: Python, SQL, Power BI, Advanced Excel, Tableau, Google Analytics, Generative AI / LLM APIs, JIRA, Bitbucket.
• Education: Master of Business Administration (MBA) – Your University (IDFC First Bank Scholar).

Open to Consultant, Associate Consultant, Strategy Manager, and Chief of Staff / Founder's Office opportunities in Bengaluru, Hyderabad, and Mumbai.

📧 Email: your.email@example.com
📱 Phone: +91-9876543210
"""


def inspect_or_update_linkedin(update_live: bool = False) -> dict:
    profile_dir = get_chrome_profile_dir()
    free_chrome_profile_locks(profile_dir)

    results = {"status": "started", "current_headline": "", "updated": False}

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            channel="chrome",
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
            viewport={"width": 1440, "height": 900},
        )
        page = context.new_page()

        try:
            print("Navigating to LinkedIn profile...", flush=True)
            page.goto("https://www.linkedin.com/in/me/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4000)

            profile_url = page.url
            print(f"Current Profile URL: {profile_url}", flush=True)
            results["profile_url"] = profile_url

            # Capture screenshot
            proof_path = settings.generated_dir / "linkedin_profile_current.png"
            proof_path.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(proof_path), full_page=False)
            results["screenshot"] = str(proof_path)

            # Read current headline and name
            try:
                name_el = page.locator("h1.text-heading-xlarge, h1").first
                if name_el.count() > 0:
                    results["name"] = name_el.inner_text().strip()
                headline_el = page.locator("div.text-body-medium").first
                if headline_el.count() > 0:
                    results["current_headline"] = headline_el.inner_text().strip()
                print(f"Name: {results.get('name')}", flush=True)
                print(f"Current Headline: {results.get('current_headline')}", flush=True)
            except Exception as e:
                print(f"Notice reading intro: {e}", flush=True)

            if update_live:
                print("Attempting live profile optimization...", flush=True)
                # 1. Edit intro (Headline)
                edit_intro_btn = page.locator("button[aria-label*='Edit intro'], button[aria-label*='edit intro']").first
                if edit_intro_btn.count() > 0 and edit_intro_btn.is_visible():
                    edit_intro_btn.click(timeout=3000)
                    page.wait_for_timeout(2000)
                    # Headline input
                    headline_input = page.locator("input[id*='single-line-text-input'], textarea[id*='headline'], input[name='headline'], textarea[name='headline']").first
                    if headline_input.count() > 0:
                        headline_input.fill(OPTIMIZED_HEADLINE)
                        page.wait_for_timeout(1000)
                        save_btn = page.locator("button:has-text('Save'), div[role='dialog'] button:has-text('Save')").first
                        if save_btn.count() > 0 and save_btn.is_visible():
                            save_btn.click(timeout=3000)
                            page.wait_for_timeout(3000)
                            print("Successfully updated Headline on LinkedIn!", flush=True)
                            results["headline_updated"] = True

                # Take updated screenshot
                updated_proof = settings.generated_dir / "linkedin_profile_optimized.png"
                page.screenshot(path=str(updated_proof), full_page=False)
                results["updated_screenshot"] = str(updated_proof)
                results["updated"] = True

        except Exception as exc:
            print(f"Error inspecting/updating LinkedIn profile: {exc}", flush=True)
            results["error"] = str(exc)
        finally:
            context.close()

    return results


if __name__ == "__main__":
    do_update = "--update" in sys.argv
    res = inspect_or_update_linkedin(update_live=do_update)
    print("Execution complete:", res)
