import os
import re
from typing import Dict, Any, Optional
from playwright.sync_api import sync_playwright
from utils.console import ConsoleFormatter
from utils.screenshot_base import load_cookies
from utils.scrape_helpers import intercept_route
from utils.browser_stealth import (
    launch_browser,
    new_stealth_context,
    inject_stealth_scripts,
    random_delay,
)


SEL_ANSWER_CARD = '[class*="styles_container_"][class*="nr-card"]'


class NoronScraper:
    def __init__(
        self,
        headless: bool = False,
        timeout_ms: int = 15000,
        max_scrolls: int = 10,
        slow_mo: int = 50,
        scroll_step: int = 2000,
        fetch_media: bool = True,
        cookies_file: Optional[str] = None,
        user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        viewport: Dict[str, int] = {"width": 1280, "height": 800},
        locale: str = "vi-VN",
        min_upvotes: int = 0,
        min_sub_likes: int = 0,
        browser_channel: Optional[str] = "chrome",
    ):
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.max_scrolls = max_scrolls
        self.slow_mo = slow_mo
        self.browser_channel = browser_channel
        self.scroll_step = scroll_step
        self.fetch_media = fetch_media
        self.cookies_file = cookies_file
        self.user_agent = user_agent
        self.viewport = viewport
        self.locale = locale
        self.min_upvotes = min_upvotes
        self.min_sub_likes = min_sub_likes

    def _extract_js(self) -> str:
        return (
            """() => {
            const result = { answers: [], mainPost: {} };
            // ── Helper: parse "12 Cảm ơn" → 12 ──────────────────────────────
            function parseMetric(btnText, keyword) {
                const re = new RegExp("(\\\\d+)\\\\s*" + keyword);
                const m = btnText.match(re);
                return m ? parseInt(m[1], 10) : 0;
            }
            // ── Helper: extract author from a card ───────────────────────────
            function extractAuthor(card) {
                // Try .styles_user__XXX → .nr-title-16-medium or 14-medium
                const userDiv = card.querySelector('[class*="styles_user_"]');
                if (userDiv) {
                    const nameEl = userDiv.querySelector('[class*="nr-title-16"], [class*="nr-title-14"]');
                    if (nameEl && nameEl.innerText.trim()) {
                        const link = card.querySelector('a[href*="/profile"]');
                        return {
                            name: nameEl.innerText.trim(),
                            profile_url: link ? link.getAttribute("href") : null
                        };
                    }
                }
                // Fallback: .styles_username__XXX
                const usernameEl = card.querySelector('[class*="styles_username_"]');
                if (usernameEl && usernameEl.innerText.trim()) {
                    return {
                        name: usernameEl.innerText.trim(),
                        profile_url: usernameEl.getAttribute("href")
                    };
                }
                return { name: "Người dùng Noron", profile_url: null };
            }
            // ── Helper: extract content text ─────────────────────────────────
            function extractContent(card) {
                const contentWrap = card.querySelector('[class*="styles_content_"]');
                if (contentWrap) {
                    const editor = contentWrap.querySelector('.nr-editor.html-content');
                    if (editor) {
                        const ce = editor.querySelector('.content-editable');
                        return ce ? ce.innerText.trim() : editor.innerText.trim();
                    }
                    return contentWrap.innerText.trim();
                }
                return "";
            }
            // ── Helper: extract date from user info area ─────────────────────
            function extractDate(card) {
                const userDiv = card.querySelector('[class*="styles_user_"]');
                if (!userDiv) return "";
                const allEls = userDiv.querySelectorAll("*");
                for (const el of allEls) {
                    const t = el.innerText.trim();
                    if (/^Thg \d|^\d{1,2}\/\d|^\d+ (phút|giờ|ngày|tuần|tháng)/.test(t)) {
                        return t;
                    }
                }
                return "";
            }
            // ── Helper: extract button metrics ───────────────────────────────
            function extractButtons(card, excludeEls) {
                const excludeSet = new Set();
                if (excludeEls) {
                    excludeEls.forEach(sr => sr.querySelectorAll("button").forEach(b => excludeSet.add(b)));
                }
                const btns = card.querySelectorAll("button");
                const texts = [];
                btns.forEach(b => {
                    if (!excludeSet.has(b) && b.innerText.trim()) {
                        texts.push(b.innerText.trim());
                    }
                });
                return texts;
            }
            // ── Helper: extract media ────────────────────────────────────────
            function extractMedia(card) {
                const media = [];
                card.querySelectorAll("img.parse-image, img[class*='content-embed']").forEach(img => {
                    if ((img.width || 0) > 50) {
                        media.push({ type: "image", url: img.src || "" });
                    }
                });
                card.querySelectorAll("video").forEach(v => {
                    const src = v.src || "";
                    const sources = Array.from(v.querySelectorAll("source")).map(s => s.src);
                    media.push({ type: "video", url: src || sources[0] || "", poster: v.poster || "" });
                });
                return media;
            }
            // ── 1. Main Post ─────────────────────────────────────────────────
            const titleEl = document.querySelector(".post-title-header, .e-header h1, h1");
            result.mainPost.title = titleEl ? titleEl.innerText.trim() : "";
            const mainAuthor = document.querySelector('[class*="styles_username_"]');
            if (mainAuthor) {
                result.mainPost.author = mainAuthor.innerText.trim();
                result.mainPost.author_profile = mainAuthor.getAttribute("href");
            } else {
                result.mainPost.author = "";
                result.mainPost.author_profile = null;
            }
            const descDiv = document.querySelector('[class*="styles_description_"]');
            if (descDiv) {
                const editor = descDiv.querySelector(".nr-editor.html-content");
                if (editor) {
                    const ce = editor.querySelector(".content-editable");
                    result.mainPost.text = ce ? ce.innerText.trim() : editor.innerText.trim();
                } else {
                    result.mainPost.text = descDiv.innerText.trim();
                }
            } else {
                result.mainPost.text = "";
            }
            // Main post metrics — extract reply counts
            const tabs = document.querySelectorAll('button[role="tab"], [class*="nr-nav-link"], [class*="nr-tab"], [class*="styles_tab"]');
            tabs.forEach(tab => {
                const t = tab.innerText.trim();
                const replyMatch = t.match(/(\\d+)\\s*Trả lời/);
                if (replyMatch) result.mainPost.reply_count = parseInt(replyMatch[1], 10);
            });
            // ── 2. Answer Cards ──────────────────────────────────────────────
            const cards = document.querySelectorAll('[class*="styles_container_"][class*="nr-card"]');
            cards.forEach((card) => {
                const author = extractAuthor(card);
                const content = extractContent(card);
                const dateText = extractDate(card);
                // Sub-replies within this card
                const subReplyEls = card.querySelectorAll('[class*="styles_container_"][class*="styles_comment_"]');
                // Buttons excluding sub-reply buttons
                const btnTexts = extractButtons(card, subReplyEls);
                // Parse metrics from button texts
                let upvotes = 0, replyCount = 0;
                btnTexts.forEach(t => {
                    upvotes += parseMetric(t, "Cảm ơn");
                    replyCount += parseMetric(t, "Bình luận");
                });
                // Media
                const media = """
            + ('"true"' if self.fetch_media else '"false"')
            + """ === "true"
                    ? extractMedia(card) : [];
                // Sub-replies
                const subReplies = [];
                subReplyEls.forEach((sr, sIdx) => {
                    const srAuthor = extractAuthor(sr);
                    const srContent = extractContent(sr);
                    // Check for author badge ("Tác giả")
                    const badge = sr.querySelector('[class*="styles_author_"][class*="nr-caption"]');
                    const isAuthor = !!badge;
                    const srBtns = [];
                    sr.querySelectorAll("button").forEach(b => {
                        if (b.innerText.trim()) srBtns.push(b.innerText.trim());
                    });
                    let srLikes = 0;
                    srBtns.forEach(t => { srLikes += parseMetric(t, "Thích"); });
                    subReplies.push({
                        author: srAuthor.name,
                        author_profile: srAuthor.profile_url,
                        text: srContent,
                        likes: srLikes,
                        is_author: isAuthor,
                        date: extractDate(sr)
                    });
                });
                result.answers.push({
                    id: card.getAttribute("id") || "",
                    author: author.name,
                    author_profile: author.profile_url,
                    text: content,
                    date: dateText,
                    upvotes: upvotes,
                    reply_count: replyCount,
                    media: media,
                    replies: subReplies
                });
            });
            return result;
        }"""
        )

    def _scroll_for_answers(self, page, max_scrolls: int) -> None:
        last_count = page.locator(SEL_ANSWER_CARD).count()
        stale = 0
        for _ in range(max_scrolls):
            page.evaluate(f"window.scrollBy(0, {self.scroll_step})")
            random_delay(base=1.5, sigma=0.3)
            new_count = page.locator(SEL_ANSWER_CARD).count()
            if new_count == last_count:
                stale += 1
                if stale >= 3:
                    break
            else:
                stale = 0
                last_count = new_count

    def _expand_sub_replies(self, page) -> None:
        buttons = page.locator("button")
        count = buttons.count()
        clicked = 0
        for i in range(count):
            try:
                btn = buttons.nth(i)
                text = btn.inner_text().strip()
                if re.match(r"\d+\s*Bình luận", text):
                    btn.click()
                    clicked += 1
                    random_delay(base=1.0, sigma=0.2)
            except Exception:
                pass
        if clicked:
            ConsoleFormatter.print_colored(
                f"  Expanded {clicked} comment sections.", "CYAN"
            )
            random_delay(base=1.5, sigma=0.3)

    def scrape_post(self, url: str) -> Optional[Dict[str, Any]]:
        _redirected = False
        with sync_playwright() as p:
            browser = launch_browser(
                p, headless=self.headless, slow_mo=self.slow_mo, channel=self.browser_channel
            )
            context = new_stealth_context(
                browser,
                viewport=self.viewport,
                locale=self.locale,
                user_agent=self.user_agent,
            )
            page = context.new_page()
            inject_stealth_scripts(page, viewport=self.viewport, locale=self.locale)
            context.route(
                "**/*", lambda route: intercept_route(route, self.fetch_media)
            )
            if self.cookies_file and os.path.exists(self.cookies_file):
                load_cookies(self.cookies_file, context)
            ConsoleFormatter.print_colored(f"Accessing: {url}", "YELLOW")
            page.goto(url, wait_until="load", timeout=self.timeout_ms * 2)
            random_delay(base=2.0, sigma=0.4)
            post_id = url.rstrip("/").split("/")[-1]
            actual_url = page.url
            if post_id not in actual_url:
                ConsoleFormatter.print_colored(
                    f"Redirected to {actual_url} — retrying navigation to post...",
                    "YELLOW",
                )
                random_delay(base=2.0, sigma=0.4)
                page.goto(url, wait_until="load", timeout=self.timeout_ms * 2)
                random_delay(base=2.0, sigma=0.4)
                actual_url = page.url
                if post_id not in actual_url:
                    ConsoleFormatter.print_colored(
                        f"Still redirected to {actual_url} — post may require login or be unavailable.\n"
                        "Tip: run `python -m platforms.noron login` to save a session first.",
                        "RED",
                    )
                    _redirected = True
            ConsoleFormatter.print_colored(f"Final URL: {page.url}", "CYAN")
            ConsoleFormatter.print_colored("Waiting for content to load...", "YELLOW")
            try:
                page.wait_for_selector(
                    f"{SEL_ANSWER_CARD}, h1", timeout=self.timeout_ms
                )
            except Exception:
                ConsoleFormatter.print_colored(
                    "No answer cards found — trying to extract main post only.",
                    "YELLOW",
                )
            random_delay(base=2.0, sigma=0.4)
            ConsoleFormatter.print_colored(
                f"Scrolling (max {self.max_scrolls})...", "YELLOW"
            )
            self._scroll_for_answers(page, self.max_scrolls)
            self._expand_sub_replies(page)
            ConsoleFormatter.print_colored("Extracting data via JS...", "YELLOW")
            raw = page.evaluate(self._extract_js())
            browser.close()
        if _redirected:
            ConsoleFormatter.print_colored(
                "Aborting: could not reach post (persistent redirect).", "RED"
            )
            return None
        if not raw:
            ConsoleFormatter.print_colored("Could not extract data!", "RED")
            return None
        main = raw.get("mainPost", {})
        answers = raw.get("answers", [])
        filtered_answers = []
        for idx, ans in enumerate(answers):
            if ans.get("upvotes", 0) >= self.min_upvotes:
                ans["dom_idx"] = idx
                if "replies" in ans:
                    filtered_subs = []
                    for jdx, sr in enumerate(ans["replies"]):
                        if sr.get("likes", 0) >= self.min_sub_likes:
                            sr["dom_idx"] = jdx
                            filtered_subs.append(sr)
                    ans["replies"] = filtered_subs
                filtered_answers.append(ans)
        ConsoleFormatter.print_colored(
            f"Extracted {len(answers)} answers, {len(filtered_answers)} pass filters "
            f"(min_upvotes={self.min_upvotes}).",
            "CYAN",
        )
        title = main.get("title", "").strip()
        body = main.get("text", "").strip()
        if body:
            combined_text = f"{title}\n\n{body}".strip()
        else:
            combined_text = title
        thread_post = {
            "author": main.get("author", ""),
            "author_profile": main.get("author_profile"),
            "text": combined_text,
            "reply_count": main.get("reply_count", 0),
            "replies": filtered_answers,
        }
        return {"url": url, "thread_post": thread_post}
