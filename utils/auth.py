import json
from pathlib import Path
from typing import Optional

from playwright.sync_api import sync_playwright
from utils.console import ConsoleFormatter
from utils.browser_stealth import (
    launch_browser,
    new_stealth_context,
    inject_stealth_scripts,
)


def interactive_login(
    login_url: str,
    credentials_file: Path,
    viewport: dict,
    locale: str,
    user_agent: str,
    headless: bool = False,
    channel: Optional[str] = "chrome",
    slow_mo: Optional[int] = None,
    use_firefox_fallback: bool = False,
    extra_launch_args: Optional[list] = None,
) -> None:
    """Open a browser, navigate to *login_url*, wait for the user to log in,
    then save session cookies to *credentials_file*.

    Uses stealth launch args & context to reduce automation fingerprint.
    """
    credentials_file.parent.mkdir(parents=True, exist_ok=True)
    ConsoleFormatter.print_colored(
        "Opening browser — log in, then press Enter here.",
        "YELLOW",
        bold=True,
    )

    with sync_playwright() as pw:
        browser = launch_browser(
            pw,
            headless=headless,
            slow_mo=slow_mo,
            channel=channel,
        )
        ctx = new_stealth_context(
            browser,
            viewport=viewport,
            locale=locale,
            user_agent=user_agent,
        )
        page = ctx.new_page()
        inject_stealth_scripts(page, viewport=viewport, locale=locale)
        page.goto(login_url)
        input(
            "  → After logging in successfully, press Enter here to save cookies and exit…"
        )
        cookies = ctx.cookies()
        browser.close()

    with open(credentials_file, "w", encoding="utf-8") as f:
        json.dump(cookies, f, ensure_ascii=False, indent=2)

    ConsoleFormatter.print_colored(
        f"Saved {len(cookies)} cookies → {credentials_file}",
        "GREEN",
        bold=True,
    )
