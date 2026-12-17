"""Naukri.com Supervised Scraper (Zero-AI / Non-AI Mode):
Scrapes Naukri Recommended Jobs + 16 target role search queries across Bengaluru, Hyderabad,
Visakhapatnam (Vizag), Mumbai, Gurugram, Pune, and India, supervising every job in parallel via
`supervise_and_self_train_linkedin_job` with 0 AI credits consumed.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from app.config import logger
from app.models import JobPosting
from app.pipeline.supervisor import supervise_and_self_train_linkedin_job

NAUKRI_SEARCH_URLS = [
    "https://www.naukri.com/mnjuser/recommendedjobs",
    "https://www.naukri.com/program-manager-jobs?k=program%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/product-manager-jobs?k=product%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/founders-office-jobs?k=founder%27s%20office&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/chief-of-staff-jobs?k=chief%20of%20staff&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=4",
    "https://www.naukri.com/strategy-manager-jobs?k=strategy%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/business-analyst-jobs?k=business%20analyst&l=bengaluru%2C%20hyderabad%2C%20visakhapatnam&experience=3",
    "https://www.naukri.com/associate-consultant-jobs?k=associate%20consultant&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/management-consultant-jobs?k=management%20consultant&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/growth-manager-jobs?k=growth%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/business-operations-manager-jobs?k=business%20operations%20manager&l=bengaluru%2C%20hyderabad&experience=3",
    "https://www.naukri.com/category-manager-jobs?k=category%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai&experience=3",
    "https://www.naukri.com/pricing-strategy-jobs?k=pricing%20strategy&l=bengaluru%2C%20hyderabad%2C%20mumbai&experience=3",
    "https://www.naukri.com/corporate-strategy-jobs?k=corporate%20strategy&l=bengaluru%2C%20hyderabad%2C%20mumbai&experience=3",
    "https://www.naukri.com/analytics-manager-jobs?k=analytics%20manager&l=bengaluru%2C%20hyderabad&experience=3",
    "https://www.naukri.com/revenue-operations-jobs?k=revenue%20operations&l=bengaluru%2C%20hyderabad&experience=3",
    "https://www.naukri.com/project-manager-jobs?k=project%20manager&l=bengaluru%2C%20hyderabad%2C%20visakhapatnam&experience=3",
    "https://www.naukri.com/product-manager-jobs-2?k=product%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/product-manager-jobs-3?k=product%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/program-manager-jobs-2?k=program%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/strategy-manager-jobs-2?k=strategy%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/business-analyst-jobs-2?k=business%20analyst&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/associate-consultant-jobs-2?k=associate%20consultant&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/management-consultant-jobs-2?k=management%20consultant&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/product-owner-jobs?k=product%20owner&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/senior-product-manager-jobs?k=senior%20product%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/associate-product-manager-jobs?k=associate%20product%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=2",
    "https://www.naukri.com/business-strategy-jobs?k=business%20strategy&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/strategy-consultant-jobs?k=strategy%20consultant&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/pmo-jobs?k=pmo&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/product-operations-jobs?k=product%20operations&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/data-analytics-manager-jobs?k=data%20analytics%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/digital-transformation-jobs?k=digital%20transformation&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/mergers-and-acquisitions-jobs?k=mergers%20and%20acquisitions&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/general-manager-strategy-jobs?k=general%20manager%20strategy&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/ecommerce-manager-jobs?k=ecommerce%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
    "https://www.naukri.com/engagement-manager-jobs?k=engagement%20manager&l=bengaluru%2C%20hyderabad%2C%20mumbai%2C%20gurugram&experience=3",
]


def ensure_naukri_logged_in(context: Any, page: Any) -> bool:
    """Verify Naukri session is logged in; if on login screen, sign in automatically
    using NAUKRI_EMAIL and NAUKRI_PASSWORD from `.env` (or prompt manual login if blank).
    """
    try:
        page.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => undefined });")
        page.goto("https://www.naukri.com/mnjuser/homepage", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)
        if "mnjuser" in page.url.lower():
            return True

        naukri_email = settings.naukri_email.strip()
        naukri_pass = settings.naukri_password.strip()
        if not naukri_email or not naukri_pass:
            logger.warning(
                "Not logged into Naukri and NAUKRI_EMAIL/NAUKRI_PASSWORD are not set in .env. "
                "Please log into Naukri manually in the debug Chrome window."
            )
            return False

        page.goto("https://www.naukri.com/nlogin/login", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)

        email_inp = page.locator("input[placeholder*='Email ID'], input[placeholder*='Username'], #usernameField").first
        pass_inp = page.locator("input[placeholder*='Password'], #passwordField").first
        if email_inp.count() > 0 and email_inp.is_visible():
            email_inp.click()
            email_inp.fill(naukri_email)
            page.wait_for_timeout(400)
            pass_inp.click()
            pass_inp.fill(naukri_pass)
            page.wait_for_timeout(400)
            btn = page.locator("button:has-text('Login')").first
            if btn.count() > 0:
                btn.click()
                page.wait_for_timeout(6000)

        return "mnjuser" in page.url.lower()
    except Exception as exc:
        logger.warning("Naukri login check encountered error: %s", exc)
        return False


def scrape_naukri_jobs_with_page(
    page: Any,
    max_per_query: int = 35,
) -> List[JobPosting]:
    """Scrape Naukri Recommended Jobs and Search Result pages across target roles and cities,
    supervising and filtering every job in Non-AI mode.
    """
    results: List[JobPosting] = []
    seen_ids: set[str] = set()

    for url in NAUKRI_SEARCH_URLS:
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=32000)
            page.wait_for_timeout(3400)
            for _ in range(2):
                page.mouse.wheel(0, 1200)
                page.wait_for_timeout(700)

            cards: List[Dict[str, str]] = page.evaluate(
                """() => {
                    const out = [];
                    document.querySelectorAll('div.srp-jobtuple-wrapper, article.jobTuple, div.cust-job-tuple').forEach(c => {
                        const a = c.querySelector('a.title');
                        const comp = c.querySelector('a.comp-name, a.subTitle, span.comp-name');
                        const loc = c.querySelector('span.locWdth, li.location, span.loc');
                        const desc = c.querySelector('span.job-desc, div.job-description, ul.tags-gt');
                        const href = a ? (a.getAttribute('href') || '') : '';
                        const jid = c.getAttribute('data-job-id') || '';
                        if (a && href) {
                            out.push({
                                title: (a.innerText || '').trim(),
                                href: href,
                                company: comp ? (comp.innerText || '').trim() : 'Naukri Hiring Partner',
                                location: loc ? (loc.innerText || '').trim() : 'Bengaluru / Hyderabad, India',
                                desc: desc ? (desc.innerText || '').trim() : '',
                                jobId: jid
                            });
                        }
                    });
                    return out;
                }"""
            )

            added_for_url = 0
            for c in cards:
                if added_for_url >= max_per_query:
                    break
                href = c.get("href") or ""
                jid = c.get("jobId") or ""
                if not jid:
                    m = re.search(r"-(\d{10,14})(?:\?|$)", href)
                    jid = m.group(1) if m else re.sub(r"[^a-z0-9]+", "-", href.lower())[-36:].strip("-")
                if not jid or jid in seen_ids:
                    continue

                title = (c.get("title") or "").strip()
                company = (c.get("company") or "Naukri Hiring Partner").strip()
                loc = (c.get("location") or "India").strip()
                desc = (c.get("desc") or "").strip()

                keep_ok, _lessons = supervise_and_self_train_linkedin_job(
                    title=title,
                    company=company,
                    desc_text=f"{loc}\n{desc}",
                )
                if not keep_ok:
                    continue

                seen_ids.add(jid)
                added_for_url += 1
                clean_url = href.split("?")[0]
                results.append(
                    JobPosting(
                        source="naukri",
                        source_id=f"naukri-{jid}",
                        url=clean_url,
                        apply_url=clean_url,
                        title=title[:140],
                        company=company[:120],
                        location=loc[:120],
                        remote_type="remote" if "remote" in loc.lower() else "onsite",
                        description_text=(
                            f"Naukri.com Direct Apply Opening\n"
                            f"Role: {title} at {company} ({loc})\n\n{desc}"
                        ),
                    )
                )
        except Exception as exc:
            logger.warning("Failed scraping Naukri search URL %s: %s", url, exc)

    return results

