import json
from pathlib import Path
from typing import Optional

from playwright.sync_api import sync_playwright
from utils.console import ConsoleFormatter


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

    Parameters
    ----------
    login_url: str
        The platform login page URL.
    credentials_file: Path
        Destination path for the exported cookies JSON.
    viewport, locale, user_agent:
        Browser context overrides.
    headless: bool
        Run browser headless (default False for interactive login).
    channel: str | None
        Playwright browser channel, e.g. ``"chrome"``.
    slow_mo: int | None
        Slow-motion delay in milliseconds (useful for flaky sites).
    use_firefox_fallback: bool
        If Chromium fails to launch, try Firefox as a last resort.
    extra_launch_args: list | None
        Extra CLI arguments passed to the browser.
    """
    credentials_file.parent.mkdir(parents=True, exist_ok=True)
    ConsoleFormatter.print_colored(
        "Opening browser — log in, then press Enter here.",
        "YELLOW",
        bold=True,
    )

    args = extra_launch_args or ["--disable-blink-features=AutomationControlled"]

    with sync_playwright() as pw:
        browser = None
        # 1) Try Chromium with channel (e.g. real Chrome)
        try:
            launch_kwargs: dict = {"headless": headless, "args": args}
            if channel:
                launch_kwargs["channel"] = channel
            if slow_mo is not None:
                launch_kwargs["slow_mo"] = slow_mo
            browser = pw.chromium.launch(**launch_kwargs)
        except Exception:
            # 2) Fallback: Chromium without channel
            try:
                launch_kwargs = {"headless": headless, "args": args}
                if slow_mo is not None:
                    launch_kwargs["slow_mo"] = slow_mo
                browser = pw.chromium.launch(**launch_kwargs)
            except Exception:
                # 3) Optional Firefox fallback
                if use_firefox_fallback:
                    browser = pw.firefox.launch(headless=headless)
                else:
                    raise

        ctx = browser.new_context(
            viewport=viewport,
            locale=locale,
            user_agent=user_agent,
        )
        page = ctx.new_page()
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
