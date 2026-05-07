"""
utils/threads/screenshot.py — Playwright screenshot for Threads posts.

Navigates to each reply's individual URL and captures the focal post block.
"""

import os
from typing import Dict, List, Optional
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright
from utils.console import ConsoleFormatter
from utils.screenshot_base import build_jobs, load_cookies

BASE_URL = "https://www.threads.com"
BLOCK_SELECTOR = '[data-pressable-container="true"]'

# ── Private capture ───────────────────────────────────────────────────────────


def _capture(page, url: str, path: str, timeout_ms: int) -> bool:
    """Navigate to *url* and screenshot the focal post block."""
    try:
        post_path = urlparse(url).path
        page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        page.wait_for_selector(BLOCK_SELECTOR, timeout=timeout_ms)
        blocks = page.locator(BLOCK_SELECTOR)
        target = None
        for i in range(blocks.count()):
            block = blocks.nth(i)
            if block.locator(f'a[href="{post_path}"]').count() > 0:
                target = block
                break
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
    """Screenshot main post + all filtered replies (URL-per-post navigation)."""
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
