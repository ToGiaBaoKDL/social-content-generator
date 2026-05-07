"""
utils/noron/screenshot.py — Playwright screenshot capture for Noron posts.

Takes element-level screenshots of specific DOM nodes (answer cards)
rather than navigating to individual URLs.

Naming convention:
    00_main.png
    01_{author}.png
    01_{author}_sub_00_{sub_author}.png
"""

import os
import re
import time
from typing import Dict, List, Optional, Tuple

from playwright.sync_api import sync_playwright
from utils.console import ConsoleFormatter
from utils.screenshot_base import sanitize, load_cookies

# ── Selectors ─────────────────────────────────────────────────────────────────

SEL_ANSWER_CARD = '[class*="styles_container_"][class*="nr-card"]'
SEL_SUB_REPLY = '[class*="styles_container_"][class*="styles_comment_"]'


def _build_jobs(
    thread_post: Dict,
    filtered_replies: List[Dict],
    out_dir: str,
) -> List[Tuple[str, str, Optional[int], Optional[int]]]:
    """Build (path, key, ans_idx, sub_idx) for each screenshot to take."""
    jobs = [(os.path.join(out_dir, "00_main.png"), "main", None, None)]
    for idx, reply in enumerate(filtered_replies):
        author = sanitize(reply.get("author", "unknown"))
        reply_key = f"reply_{idx}"
        ans_idx = reply.get("dom_idx", idx)
        jobs.append(
            (
                os.path.join(out_dir, f"{idx + 1:02d}_{author}.png"),
                reply_key,
                ans_idx,
                None,
            )
        )
        for jdx, sub in enumerate(reply.get("replies", [])):
            sub_author = sanitize(sub.get("author", "unknown"))
            sub_idx = sub.get("dom_idx", jdx)
            jobs.append(
                (
                    os.path.join(
                        out_dir,
                        f"{idx + 1:02d}_{author}_sub_{jdx:02d}_{sub_author}.png",
                    ),
                    f"{reply_key}_sub_{jdx}",
                    ans_idx,
                    sub_idx,
                )
            )
    return jobs


# ── Public API ────────────────────────────────────────────────────────────────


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
    """Screenshot main post + all filtered replies (element-level DOM capture)."""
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

        # ── Navigate & handle SPA redirect ──────────────────────────────────
        # Noron.vn has continuous background requests (analytics, keep-alive)
        # so "networkidle" never fires. Use "load" (HTML + scripts parsed)
        # which is sufficient for Next.js client-side routing to complete.
        page.goto(thread_url, wait_until="load", timeout=timeout_ms * 2)

        # Give Next.js router time to finish client-side navigation
        time.sleep(2)

        post_id = thread_url.rstrip("/").split("/")[-1]
        if post_id not in page.url:
            ConsoleFormatter.print_colored(
                f"  [ss] Redirected to {page.url} — retrying...", "YELLOW"
            )
            time.sleep(2)
            page.goto(thread_url, wait_until="load", timeout=timeout_ms * 2)
            time.sleep(2)
            if post_id not in page.url:
                ConsoleFormatter.print_colored(
                    f"  [ss] Still redirected to {page.url} — screenshots may be from wrong page.\n"
                    "  Tip: run `python -m platforms.noron login` to save a session first.",
                    "RED",
                )

        ConsoleFormatter.print_colored(f"  [ss] Final URL: {page.url}", "CYAN")

        try:
            page.wait_for_selector(SEL_ANSWER_CARD, timeout=timeout_ms)
        except Exception:
            ConsoleFormatter.print_colored("  [ss] No answer cards found.", "YELLOW")

        time.sleep(2)
        for _ in range(5):
            page.evaluate("window.scrollBy(0, 2000)")
            time.sleep(1)

        for btn in page.locator("button").all():
            try:
                if re.match(r"\d+\s*Bình luận", btn.inner_text().strip()):
                    btn.click()
                    time.sleep(0.8)
            except Exception:
                pass

        time.sleep(1)
        page.evaluate("window.scrollTo(0, 0)")
        time.sleep(0.5)

        # ── Hide Unwanted UI Elements (Sidebars, Reply Boxes, Action Bars) ──
        page.evaluate("""() => {
            const hideSels = [
                'header', 'footer', 'aside', '[id="right-sidebar"]',
                '[class*="right-sidebar"]', '[class*="right-part"]', '[class*="right-box"]',
                '[class*="styles_replyBox_"]',
                '[class*="styles_sticky_"]',
                '[class*="styles_footer_"]'
            ];
            hideSels.forEach(sel => {
                document.querySelectorAll(sel).forEach(e => {
                    if (e && e.style) e.style.display = 'none';
                });
            });
        }""")
        time.sleep(0.5)

        for path, key, ans_idx, sub_idx in _build_jobs(
            thread_post, filtered_replies, out_dir
        ):
            try:
                if ans_idx is None:
                    shot = False
                    for sel in [
                        '[class*="styles_question_"]',
                        '[class*="styles_post_"]',
                        "article",
                        '[class*="styles_container_"]',
                    ]:
                        el = page.locator(sel).first
                        try:
                            if el.count() > 0:
                                el.scroll_into_view_if_needed()
                                time.sleep(0.3)
                                el.screenshot(path=path)
                                shot = True
                                break
                        except Exception:
                            continue
                    if not shot:
                        page.evaluate("window.scrollTo(0, 0)")
                        time.sleep(0.3)
                        page.screenshot(
                            path=path,
                            clip={
                                "x": 0,
                                "y": 0,
                                "width": page.viewport_size["width"],
                                "height": 600,
                            },
                        )
                elif sub_idx is None:
                    cards = page.locator(SEL_ANSWER_CARD)
                    if ans_idx < cards.count():
                        card = cards.nth(ans_idx)
                        card.scroll_into_view_if_needed()
                        # Hide sub-replies
                        card.locator(SEL_SUB_REPLY).evaluate_all(
                            "els => els.forEach(e => e.style.display = 'none')"
                        )
                        time.sleep(0.2)
                        card.screenshot(path=path)
                        # Restore
                        card.locator(SEL_SUB_REPLY).evaluate_all(
                            "els => els.forEach(e => e.style.display = '')"
                        )
                    else:
                        ConsoleFormatter.print_colored(
                            f"  [ss] Card {ans_idx} out of range", "YELLOW"
                        )
                        continue
                else:
                    cards = page.locator(SEL_ANSWER_CARD)
                    if ans_idx < cards.count():
                        subs = cards.nth(ans_idx).locator(SEL_SUB_REPLY)
                        if sub_idx < subs.count():
                            subs.nth(sub_idx).screenshot(path=path)
                        else:
                            continue
                    else:
                        continue

                ConsoleFormatter.print_colored(
                    f"  [ss] {key} → {os.path.basename(path)}", "GREEN"
                )
                result[key] = path
            except Exception as exc:
                ConsoleFormatter.print_colored(f"  [ss] FAIL {key}: {exc}", "RED")

        browser.close()

    return result
