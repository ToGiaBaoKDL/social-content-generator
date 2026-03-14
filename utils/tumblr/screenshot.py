"""
utils/tumblr/screenshot.py — Playwright screenshot for Tumblr posts.

Navigates to each post URL and captures the main article block.
"""
import os
import time
from typing import Dict, List, Optional

from playwright.sync_api import sync_playwright
from utils.console import ConsoleFormatter
from utils.screenshot_base import load_cookies

BASE_URL = "https://www.tumblr.com"


def _dismiss_overlay(page) -> None:
    """Try to dismiss Tumblr login/cookie overlays."""
    try:
        for sel in [
            '[data-js-target="LoginWall"]',
            'button[aria-label="Accept cookies"]',
            'button[data-js="close"]',
        ]:
            try:
                el = page.locator(sel).first
                if el.is_visible(timeout=1000):
                    el.click()
            except Exception:
                pass
        # Remove overlay via JS as fallback
        page.evaluate('''() => {
            const sel = ['[data-js-target="LoginWall"]', '.t-modal', '#tumblr-modal-shelf'];
            sel.forEach(s => { const el = document.querySelector(s); if (el) el.remove(); });
        }''')
    except Exception:
        pass


def _capture_main(page, url: str, path: str, timeout_ms: int) -> bool:
    """Navigate to the post URL and screenshot the main article."""
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        page.wait_for_selector("article", timeout=timeout_ms)
        time.sleep(2)
        _dismiss_overlay(page)
        article = page.locator("article").first
        article.screenshot(path=path)
        return True
    except Exception as exc:
        ConsoleFormatter.print_colored(f"  [ss] FAIL {url}: {exc}", "RED")
        return False


def screenshot_thread(
    *,
    thread_url: str,
    filtered_replies: List[Dict],
    thread_post: Dict,
    out_dir: str,
    settings_screenshot,
    cookies_file: Optional[str] = None,
    headless: bool = True,
    timeout_ms: int = 15_000,
    slow_mo: int = 500,
    **_kwargs,
) -> Dict[str, str]:
    """Screenshot the main Tumblr post.

    Tumblr replies don't have individual URLs (trail items are embedded),
    so we only screenshot the main post article.
    """
    os.makedirs(out_dir, exist_ok=True)
    result: Dict[str, str] = {}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless, slow_mo=slow_mo)
        ctx = browser.new_context(
            viewport=settings_screenshot.viewport,
            device_scale_factor=settings_screenshot.device_scale_factor,
        )
        load_cookies(cookies_file, ctx)
        page = ctx.new_page()

        # Screenshot main post
        main_path = os.path.join(out_dir, "00_main.png")
        if _capture_main(page, thread_url, main_path, timeout_ms):
            ConsoleFormatter.print_colored(f"  [ss] main → 00_main.png", "GREEN")
            result["main"] = main_path

        browser.close()
    return result
