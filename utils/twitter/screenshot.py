"""
utils/twitter/screenshot.py — Playwright screenshot for Twitter/X posts.

Navigates to each tweet's URL and captures the focal article block,
hiding sticky UI chrome (header, TopNavBar, BottomBar) before capture.
"""

import os
from typing import Dict, List, Optional
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright
from utils.console import ConsoleFormatter
from utils.screenshot_base import build_jobs, load_cookies

BASE_URL = "https://x.com"
BLOCK_SELECTOR = 'article[data-testid="tweet"]'

_HIDE_CHROME_JS = """() => {
    const hide = s => { const el = document.querySelector(s); if (el) el.style.display = "none"; };
    hide('header[role="banner"]');
    hide('[data-testid="BottomBar"]');
    hide('[data-testid="TopNavBar"]');
    document.querySelectorAll('div[aria-label="Home timeline"] > div').forEach(el => {
        const s = window.getComputedStyle(el);
        if (s.position === "sticky" || s.position === "fixed") el.style.display = "none";
    });
}"""

# ── Private capture ───────────────────────────────────────────────────────────


def _capture(page, url: str, path: str, timeout_ms: int) -> bool:
    """Navigate to *url* and screenshot the focal tweet block."""
    try:
        post_path = urlparse(url).path
        page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        page.wait_for_selector(BLOCK_SELECTOR, timeout=timeout_ms)
        page.wait_for_timeout(1500)  # let Twitter fully render
        blocks = page.locator(BLOCK_SELECTOR)
        target = None
        for i in range(blocks.count()):
            block = blocks.nth(i)
            if block.locator(f'a[href="{post_path}"]').count() > 0:
                target = block  # last match wins (focal tweet below context)
        page.evaluate(_HIDE_CHROME_JS)
        (target or blocks.first).screenshot(path=path)
        return True
    except Exception as exc:
        ConsoleFormatter.print_colored(f"  [ss] FAIL {url}: {exc}", "RED")
        return False


# ── Public API ────────────────────────────────────────────────────────────────


def screenshot_thread(
    *,
    thread_url: str,
    filtered_replies: List[Dict],
    out_dir: str,
    settings_screenshot,
    cookies_file: Optional[str] = None,
    headless: bool = True,
    timeout_ms: int = 15_000,
    slow_mo: int = 500,
    **_kwargs,
) -> Dict[str, str]:
    """Screenshot main post + all filtered replies (URL-per-tweet navigation)."""
    os.makedirs(out_dir, exist_ok=True)
    result: Dict[str, str] = {}

    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(
                headless=headless,
                slow_mo=slow_mo,
                channel="chrome",
                args=["--disable-blink-features=AutomationControlled"],
            )
        except Exception:
            browser = pw.chromium.launch(
                headless=headless,
                slow_mo=slow_mo,
                args=["--disable-blink-features=AutomationControlled"],
            )
        ctx = browser.new_context(
            viewport=settings_screenshot.viewport,
            device_scale_factor=settings_screenshot.device_scale_factor,
        )
        load_cookies(cookies_file, ctx)
        page = ctx.new_page()

        for url, path, key in build_jobs(
            thread_url, filtered_replies, out_dir, BASE_URL
        ):
            if _capture(page, url, path, timeout_ms):
                ConsoleFormatter.print_colored(
                    f"  [ss] {key} → {os.path.basename(path)}", "GREEN"
                )
                result[key] = path

        browser.close()
    return result
