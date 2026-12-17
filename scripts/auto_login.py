"""Automated LinkedIn & Gmail Web Sign-In (with automatic Gmail OTP extraction + Phone App Wait)."""

from __future__ import annotations

import re
import sys
from playwright.sync_api import sync_playwright

from app.config import settings
from app.sources.linkedin import get_chrome_profile_dir

EMAIL = "your.email@example.com"
PASSWORD = "YOUR_PASSWORD_IN_ENV"


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass

    settings.ensure_dirs()
    profile_dir = get_chrome_profile_dir()
    li_shot = settings.generated_dir / "login_linkedin_prompt.png"

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            channel="chrome",
            headless=False,
            viewport={"width": 1280, "height": 900},
            ignore_default_args=["--enable-automation"],
            args=["--disable-blink-features=AutomationControlled"],
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        )

        li_page = ctx.pages[0] if ctx.pages else ctx.new_page()
        print("Navigating to LinkedIn login...", flush=True)
        li_page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded", timeout=30000)
        li_page.wait_for_timeout(2500)

        if "/feed" not in li_page.url.lower():
            try:
                u_in = li_page.get_by_label("Email or phone").first
                p_in = li_page.get_by_label("Password").first
                u_in.click(timeout=8000)
                u_in.fill(EMAIL)
                p_in.click(timeout=5000)
                p_in.fill(PASSWORD)
                p_in.press("Enter")
                li_page.wait_for_timeout(6000)
            except Exception as exc:
                print(f"LinkedIn fill note: {exc}", flush=True)

        li_page.screenshot(path=str(li_shot), full_page=True)
        print(f"LinkedIn after submit URL: {li_page.url}", flush=True)

        # Check if LinkedIn asks for a 6-digit email verification PIN; if so, fetch it from Gmail tab!
        pin_input = li_page.locator("input[name='pin'], input[id*='verification'], input[id*='input__email_verification_pin']").first
        if pin_input.count() > 0 and pin_input.is_visible():
            print("LinkedIn requested email verification PIN! Reading PIN from Gmail inbox...", flush=True)
            gm_page = ctx.new_page()
            gm_page.goto("https://mail.google.com/mail/u/0/#inbox", wait_until="domcontentloaded", timeout=30000)
            gm_page.wait_for_timeout(5000)
            row = gm_page.locator("tr.zA:has-text('LinkedIn'), tr.zA:has-text('verify')").first
            if row.count() > 0:
                row.click(timeout=4000)
                gm_page.wait_for_timeout(3000)
                body_txt = gm_page.locator("div[role='main']").inner_text()
                m_pin = re.search(r"\b(\d{6})\b", body_txt)
                if m_pin:
                    pin_code = m_pin.group(1)
                    print(f"Extracted LinkedIn 6-digit PIN from Gmail: {pin_code}", flush=True)
                    li_page.bring_to_front()
                    pin_input.fill(pin_code)
                    pin_input.press("Enter")
                    li_page.wait_for_timeout(5000)
                    li_page.screenshot(path=str(li_shot), full_page=True)

        # Poll up to 120 seconds if LinkedIn is waiting for phone app tap
        for tick in range(60):
            if "/feed" in li_page.url.lower():
                print(f"[✓] LinkedIn authenticated! URL: {li_page.url}", flush=True)
                li_page.screenshot(path=str(li_shot), full_page=True)
                break
            li_page.wait_for_timeout(2000)
            if tick % 4 == 0:
                try:
                    li_page.screenshot(path=str(li_shot), full_page=True)
                except Exception:
                    pass

        print(f"Final LinkedIn URL: {li_page.url}", flush=True)
        ctx.close()


if __name__ == "__main__":
    main()
